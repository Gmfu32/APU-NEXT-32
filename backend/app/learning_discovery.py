"""Staff-reviewed discovery for the Events & courses and CV, interview & skills
categories of Learning Resources.

Nothing here saves or publishes content. Each function returns candidates shaped
like a learning resource so Career Centre staff can open one in the resource
editor, check it against the source, and then save, submit, and publish it
through the existing review flow. Web page text is untrusted input: Gemini only
labels and summarises it, and every date, time, and link is validated here.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Protocol
from urllib.parse import urlparse

from pydantic import BaseModel, Field, ValidationError

from . import web_search_discovery

# City -> (country used for search, IANA zone label stored on the resource, UTC offset in hours).
# Fixed offsets avoid a tzdata dependency on Windows; none of these cities observe DST.
CITY_CONFIG: dict[str, tuple[str, str, int]] = {
    "Kuala Lumpur": ("Malaysia", "Asia/Kuala_Lumpur", 8),
    "Singapore": ("Singapore", "Asia/Singapore", 8),
    "Riyadh": ("Saudi Arabia", "Asia/Riyadh", 3),
    "Dubai": ("United Arab Emirates", "Asia/Dubai", 4),
}

# Event listing platforms and local tech/talent bodies. The domain-restricted search runs
# first; an open search is the fallback when it returns nothing usable.
EVENT_DOMAINS: tuple[str, ...] = (
    "eventbrite.com", "eventbrite.sg", "eventbrite.com.my", "eventbrite.ae", "meetup.com", "lu.ma",
    "gdg.community.dev", "community.aws", "aws.amazon.com", "events.microsoft.com", "developers.google.com",
)
CITY_EVENT_DOMAINS: dict[str, tuple[str, ...]] = {
    "Kuala Lumpur": ("mdec.my", "talentcorp.com.my", "cradle.com.my", "digitalnewsasia.com", "mydigital.gov.my"),
    "Singapore": ("sginnovate.com", "imda.gov.sg", "tech.gov.sg", "sgtech.org.sg", "myskillsfuture.gov.sg"),
    "Riyadh": ("sdaia.gov.sa", "mcit.gov.sa", "monshaat.gov.sa", "tuwaiq.edu.sa", "misk.org.sa"),
    "Dubai": ("dubaifuture.ae", "digitaldubai.ae", "ai.gov.ae", "in5.ae", "gitex.com"),
}
COURSE_DOMAINS: tuple[str, ...] = (
    "coursera.org", "edx.org", "learn.microsoft.com", "cloudskillsboost.google", "skillbuilder.aws",
    "kaggle.com", "freecodecamp.org", "deeplearning.ai", "developers.google.com", "futurelearn.com",
)

EVENT_WINDOW_DAYS = 120
MAX_ITEMS_PER_TRACK = 8
MAX_KEPT_PER_TRACK = 4

EVENT_TYPES = ("city_in_person", "online_live", "online_self_paced")
GUIDE_FOCUSES = ("cv", "interview", "skills")


class SearchProvider(Protocol):
    def search(self, query: str, *, include_domains: tuple[str, ...] | None, start_date: str, end_date: str, country: str | None) -> list[dict[str, Any]]: ...

    def fetch_resource_metadata(self, urls: list[str]) -> tuple[dict[str, dict[str, Any]], float | None]: ...


GeminiJson = Callable[[str, dict[str, Any]], dict[str, Any]]


class EventDecision(BaseModel):
    index: int = Field(ge=0, le=MAX_ITEMS_PER_TRACK - 1)
    relevant: bool
    reason: str = Field(min_length=1, max_length=240)
    sentence: str = Field(default="", max_length=320)
    eventType: str = ""
    cityMatch: bool = False
    eventDate: str = ""
    eventEndDate: str = ""
    startTime: str = ""
    endTime: str = ""
    venueName: str = Field(default="", max_length=200)
    address: str = Field(default="", max_length=500)
    organizer: str = Field(default="", max_length=200)
    skills: list[str] = Field(default_factory=list, max_length=8)


class EventDecisionBatch(BaseModel):
    items: list[EventDecision] = Field(max_length=MAX_ITEMS_PER_TRACK)


class GuideDecision(BaseModel):
    index: int = Field(ge=0, le=MAX_ITEMS_PER_TRACK - 1)
    relevant: bool
    reason: str = Field(min_length=1, max_length=240)
    sentence: str = Field(default="", max_length=320)
    countrySpecific: bool = False
    skills: list[str] = Field(default_factory=list, max_length=8)


class GuideDecisionBatch(BaseModel):
    items: list[GuideDecision] = Field(max_length=MAX_ITEMS_PER_TRACK)


def city_today(location: str, now: datetime | None = None) -> date:
    offset = CITY_CONFIG.get(location, ("", "", 8))[2]
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone(timedelta(hours=offset))).date()


def _iso_date(value: str) -> date | None:
    value = (value or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _clock(value: str) -> str:
    value = (value or "").strip()
    match = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", value)
    return f"{int(match.group(1)):02d}:{match.group(2)}" if match else ""


def _one_sentence(text: str) -> str:
    sentence = re.sub(r"\s+", " ", text or "").strip()
    boundary = re.search(r"[.!?](?:\s|$)", sentence)
    if boundary:
        sentence = sentence[:boundary.start() + 1].strip()
    elif sentence:
        sentence += "."
    return sentence[:320]


def _clean_tags(values: list[str]) -> list[str]:
    tags: list[str] = []
    for value in values:
        tag = re.sub(r"\s+", " ", str(value)).strip()[:40]
        if tag and tag.lower() not in {item.lower() for item in tags}:
            tags.append(tag)
    return tags[:5]


def _http_url(value: str) -> str:
    return value if urlparse(value).scheme in {"http", "https"} else ""


def event_rejection(decision: EventDecision, track: str, today: date) -> str | None:
    """Return why an event candidate must not be shown to staff, or None when it may be."""
    if not decision.relevant:
        return decision.reason or "Gemini judged it not useful for this programme."
    if decision.eventType not in EVENT_TYPES:
        return "The event format could not be identified."
    if track == "courses" and decision.eventType != "online_self_paced":
        return "The courses search only keeps self-paced online courses."
    if track != "courses" and decision.eventType == "online_self_paced":
        return "A self-paced course was found in an event search; it is left to the courses search."
    if decision.eventType == "city_in_person" and not decision.cityMatch:
        return "The in-person event is not in the selected city."
    if decision.eventType in {"city_in_person", "online_live"}:
        start = _iso_date(decision.eventDate)
        if not start:
            return "The page does not state a clear event date."
        end = _iso_date(decision.eventEndDate) or start
        if end < today:
            return "The event has already taken place."
        if start > today + timedelta(days=EVENT_WINDOW_DAYS):
            return f"The event is more than {EVENT_WINDOW_DAYS} days away."
    return None


def _source_records(provider: SearchProvider, found: list[dict[str, Any]], track: str, raw_results: list[dict[str, Any]], seen: set[str]) -> list[dict[str, Any]]:
    usable = []
    for item in found:
        url = str(item.get("url") or "")
        if not _http_url(url):
            continue
        raw_results.append({"title": str(item.get("title") or "")[:240], "url": url, "snippet": str(item.get("snippet") or "")[:600], "publishedDate": item.get("published_date"), "track": track})
        canonical = web_search_discovery._normalise_url(url)
        if canonical in seen:
            continue
        seen.add(canonical)
        usable.append(item)
    usable = usable[:MAX_ITEMS_PER_TRACK]
    if not usable:
        return []
    metadata, _ = provider.fetch_resource_metadata([str(item["url"]) for item in usable])
    records = []
    for item in usable:
        url = str(item["url"])
        page = metadata.get(url, {})
        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()[:180] or urlparse(url).netloc
        records.append({
            "title": title,
            "url": url,
            "text": str(page.get("text") or item.get("snippet") or "")[:2000],
            "image": _http_url(str(page.get("image") or "")),
            "publishedAt": item.get("published_date") or page.get("published_date"),
        })
    return records


def _event_schema() -> dict[str, Any]:
    text = {"type": "STRING"}
    return {
        "type": "OBJECT",
        "properties": {"items": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "index": {"type": "INTEGER"}, "relevant": {"type": "BOOLEAN"}, "reason": text, "sentence": text,
            "eventType": {"type": "STRING", "enum": list(EVENT_TYPES) + ["unknown"]},
            "cityMatch": {"type": "BOOLEAN"}, "eventDate": text, "eventEndDate": text,
            "startTime": text, "endTime": text, "venueName": text, "address": text, "organizer": text,
            "skills": {"type": "ARRAY", "items": text},
        }, "required": ["index", "relevant", "reason", "sentence", "eventType", "cityMatch", "eventDate"]}}},
        "required": ["items"],
    }


def _guide_schema() -> dict[str, Any]:
    text = {"type": "STRING"}
    return {
        "type": "OBJECT",
        "properties": {"items": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "index": {"type": "INTEGER"}, "relevant": {"type": "BOOLEAN"}, "reason": text, "sentence": text,
            "countrySpecific": {"type": "BOOLEAN"}, "skills": {"type": "ARRAY", "items": text},
        }, "required": ["index", "relevant", "reason", "sentence", "countrySpecific"]}}},
        "required": ["items"],
    }


def discover_events(
    provider: SearchProvider,
    gemini_json: GeminiJson,
    *,
    programme: str,
    location: str,
    topic: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Find upcoming in-person events in the city, online live sessions, and self-paced courses."""
    country, zone, _ = CITY_CONFIG[location]
    today = city_today(location, now)
    month = today.strftime("%B %Y")
    topic = re.sub(r"\s+", " ", topic).strip()
    tracks = (
        ("city_events", f"{programme} {topic} student tech event meetup workshop hackathon career fair in {location} {country} {month}",
         EVENT_DOMAINS + CITY_EVENT_DOMAINS[location], 90, country),
        ("online_live", f"{programme} {topic} free live online webinar workshop for students and interns {month}",
         EVENT_DOMAINS, 60, None),
        ("courses", f"{programme} {topic} beginner friendly online course with certificate for university students",
         COURSE_DOMAINS, 1095, None),
    )
    queries: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    raw_results: list[dict[str, Any]] = []
    filtered_out: list[dict[str, Any]] = []
    errors: list[str] = []
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    for track, query, domains, days_back, search_country in tracks:
        start_date = (today - timedelta(days=days_back)).isoformat()
        try:
            found: list[dict[str, Any]] = []
            for attempt_domains in ((domains, None) if track != "courses" else (domains,)):
                queries.append({"track": track, "query": query, "domainRestricted": bool(attempt_domains)})
                found = provider.search(query, include_domains=attempt_domains, start_date=start_date, end_date=today.isoformat(), country=search_country.lower() if search_country else None)
                if found:
                    break
            records = _source_records(provider, found, track, raw_results, seen)
            if not records:
                attempts.append({"track": track, "rawCount": len(found), "keptCount": 0})
                continue
            prompt = (
                f"You label web pages for a university Career Centre. Programme={programme}; selected city={location}, {country}; "
                f"today={today.isoformat()}; search track={track}. For each page decide whether it is a real, specific event or course "
                f"that a {programme} student could attend or take. Listing pages, past-event recaps, job ads, and paid bootcamps sold as "
                "jobs are not relevant. eventType: city_in_person for a physical event, online_live for a scheduled online session, "
                "online_self_paced for a course taken any time. cityMatch is true only when a physical event is in the selected city. "
                "Copy dates as YYYY-MM-DD and times as 24-hour HH:MM only when the page states them; otherwise leave them empty. "
                "Never guess a date, venue, or organizer. Write one factual student-facing sentence under 30 words and up to 5 short skill tags. "
                "Use only the supplied title and page text, and return each index exactly once.\n\n"
                + json.dumps([{"index": index, "title": item["title"], "url": item["url"], "text": item["text"][:1500]} for index, item in enumerate(records)], ensure_ascii=False)
            )
            parsed = EventDecisionBatch.model_validate(gemini_json(prompt, _event_schema()))
        except web_search_discovery.DiscoveryConfigurationError as error:
            errors.append(str(error))
            break
        except (web_search_discovery.DiscoveryError, ValidationError) as error:
            errors.append(f"{track.replace('_', ' ').capitalize()} search failed: {str(error)[:220]}")
            attempts.append({"track": track, "error": type(error).__name__})
            continue

        decisions = {item.index: item for item in parsed.items}
        kept = 0
        for index, record in enumerate(records):
            decision = decisions.get(index)
            reason = event_rejection(decision, track, today) if decision else "Gemini did not return a decision for this page."
            if reason is None and kept >= MAX_KEPT_PER_TRACK:
                reason = "The per-search review cap was reached."
            if reason:
                filtered_out.append({"title": record["title"], "url": record["url"], "track": track, "reason": reason})
                continue
            assert decision is not None
            kept += 1
            online = decision.eventType != "city_in_person"
            start = _iso_date(decision.eventDate)
            end = _iso_date(decision.eventEndDate)
            results.append({
                "track": track,
                "reason": decision.reason,
                "publishedAt": record["publishedAt"],
                "title": record["title"],
                "category": "events",
                "focus": "",
                "description": _one_sentence(decision.sentence),
                "sourceDescription": record["text"],
                "sourceName": urlparse(record["url"]).netloc.removeprefix("www."),
                "sourceUrl": record["url"],
                "imageUrl": record["image"],
                "imageAlt": record["title"],
                "programmes": [programme],
                "locations": [location],
                "skills": _clean_tags(decision.skills),
                "eventType": decision.eventType,
                "eventCity": "" if online else location,
                "venueType": "",
                "eventDate": start.isoformat() if start and decision.eventType != "online_self_paced" else "",
                "eventEndDate": end.isoformat() if start and end and end >= start and decision.eventType != "online_self_paced" else "",
                "startTime": _clock(decision.startTime),
                "endTime": _clock(decision.endTime),
                "timezone": zone,
                "venueName": "" if online else decision.venueName.strip(),
                "building": "",
                "room": "",
                "address": "" if online else decision.address.strip(),
                "onlineUrl": record["url"] if online else "",
                "organizer": decision.organizer.strip(),
                "registrationUrl": record["url"],
                "evergreen": decision.eventType == "online_self_paced",
            })
        attempts.append({"track": track, "rawCount": len(found), "keptCount": kept})

    results.sort(key=lambda item: (item["eventType"] == "online_self_paced", item["eventDate"] or "9999"))
    return {"queries": queries, "attempts": attempts, "rawResults": raw_results, "filteredOut": filtered_out, "errors": errors, "results": results}


def discover_guides(
    provider: SearchProvider,
    gemini_json: GeminiJson,
    *,
    programme: str,
    location: str,
    topic: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Find CV, interview, and in-demand-skills guidance for a programme and city."""
    country, _, _ = CITY_CONFIG[location]
    today = city_today(location, now)
    topic = re.sub(r"\s+", " ", topic).strip()
    tracks = (
        ("cv", "guides", f"{programme} student internship CV resume template builder and writing guide for employers in {country} {topic} ATS"),
        ("interview", "guides", f"{programme} internship interview preparation technical coding and behavioural STAR questions {country} {topic}"),
        ("skills", "skills", f"most in-demand {programme} skills employers in {country} want from graduates and interns {today.year} {topic}"),
    )
    start_date = (today - timedelta(days=730)).isoformat()
    queries: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    raw_results: list[dict[str, Any]] = []
    filtered_out: list[dict[str, Any]] = []
    errors: list[str] = []
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    for focus, category, query in tracks:
        query = re.sub(r"\s+", " ", query).strip()
        queries.append({"track": focus, "query": query})
        try:
            found = provider.search(query, include_domains=None, start_date=start_date, end_date=today.isoformat(), country=country.lower())
            records = _source_records(provider, found, focus, raw_results, seen)
            if not records:
                attempts.append({"track": focus, "rawCount": len(found), "keptCount": 0})
                continue
            focus_text = {
                "cv": "a CV or resume for an internship application: a practical writing guide, or a free template or builder site students use",
                "interview": "preparing for internship or graduate interviews, technical or behavioural, with practice questions or a practice site",
                "skills": "evidence of which skills employers want, with advice on how a student can build them",
            }[focus]
            prompt = (
                f"You select guidance for a university Career Centre. Programme={programme}; city={location}, {country}. "
                f"Keep a page only when its main subject is {focus_text}, it fits {programme} students, and it gives concrete steps. "
                "Job ads, course sales pages, listing pages, and thin SEO lists are not relevant. countrySpecific is true when the page "
                f"addresses employers or hiring norms in {country}. For interview pages, add the skill tag 'Technical interview' or 'Behavioural interview' when the page is mainly about one of them. Write one factual student-facing sentence under 30 words saying what "
                "the student will learn, and up to 5 short skill tags. Use only the supplied title and page text; return each index exactly once.\n\n"
                + json.dumps([{"index": index, "title": item["title"], "url": item["url"], "text": item["text"][:1500]} for index, item in enumerate(records)], ensure_ascii=False)
            )
            parsed = GuideDecisionBatch.model_validate(gemini_json(prompt, _guide_schema()))
        except web_search_discovery.DiscoveryConfigurationError as error:
            errors.append(str(error))
            break
        except (web_search_discovery.DiscoveryError, ValidationError) as error:
            errors.append(f"{focus.upper() if focus == 'cv' else focus.capitalize()} search failed: {str(error)[:220]}")
            attempts.append({"track": focus, "error": type(error).__name__})
            continue

        decisions = {item.index: item for item in parsed.items}
        ranked = sorted(
            ((index, record, decisions.get(index)) for index, record in enumerate(records)),
            key=lambda entry: not (entry[2] and entry[2].countrySpecific),
        )
        kept = 0
        for _, record, decision in ranked:
            reason = None
            if not decision:
                reason = "Gemini did not return a decision for this page."
            elif not decision.relevant:
                reason = decision.reason
            elif kept >= MAX_KEPT_PER_TRACK:
                reason = "The per-search review cap was reached."
            if reason:
                filtered_out.append({"title": record["title"], "url": record["url"], "track": focus, "reason": reason})
                continue
            assert decision is not None
            kept += 1
            results.append({
                "track": focus,
                "reason": decision.reason,
                "countrySpecific": decision.countrySpecific,
                "publishedAt": record["publishedAt"],
                "title": record["title"],
                "category": category,
                "focus": focus,
                "description": _one_sentence(decision.sentence),
                "sourceDescription": record["text"],
                "sourceName": urlparse(record["url"]).netloc.removeprefix("www."),
                "sourceUrl": record["url"],
                "imageUrl": record["image"],
                "imageAlt": record["title"],
                "programmes": [programme],
                "locations": [location],
                "skills": _clean_tags(decision.skills),
                "evergreen": True,
            })
        attempts.append({"track": focus, "rawCount": len(found), "keptCount": kept})

    return {"queries": queries, "attempts": attempts, "rawResults": raw_results, "filteredOut": filtered_out, "errors": errors, "results": results}


def event_has_ended(resource: dict[str, Any], now: datetime | None = None) -> bool:
    """True for a dated event whose last day has passed in its own time zone."""
    if resource.get("category") != "events" or resource.get("eventType") == "online_self_paced":
        return False
    end = _iso_date(str(resource.get("eventEndDate") or "")) or _iso_date(str(resource.get("eventDate") or ""))
    if not end:
        return False
    zone = str(resource.get("timezone") or "")
    city = next((name for name, config in CITY_CONFIG.items() if config[1] == zone), "Kuala Lumpur")
    return end < city_today(city, now)
