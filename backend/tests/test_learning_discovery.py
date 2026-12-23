import unittest
from datetime import datetime, timezone

from fastapi import HTTPException

from app import learning_discovery as learning
from app import main
from app import web_search_discovery

NOW = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)


class FakeProvider:
    def __init__(self, results_by_track):
        self.results_by_track = results_by_track
        self.calls = []

    def search(self, query, *, include_domains, start_date, end_date, country):
        self.calls.append({"query": query, "domains": include_domains, "start": start_date, "end": end_date, "country": country})
        for key, results in self.results_by_track.items():
            if key in query:
                return results
        return []

    def fetch_resource_metadata(self, urls):
        return {url: {"text": f"Page text for {url}", "image": "https://img.example/cover.png"} for url in urls}, 0.0


def page(url, title="Item"):
    return {"url": url, "title": title, "snippet": "snippet", "published_date": "2026-12-01"}


class EventDiscoveryTests(unittest.TestCase):
    def run_events(self, decisions_by_track, results_by_track=None):
        provider = FakeProvider(results_by_track if results_by_track is not None else {
            "meetup workshop": [page("https://lu.ma/kl-ai", "KL AI meetup"), page("https://lu.ma/old", "Old meetup"), page("https://lu.ma/penang", "Penang meetup")],
            "webinar": [page("https://events.microsoft.com/live", "Azure student webinar")],
            "online course": [page("https://www.coursera.org/learn/ml", "Machine Learning")],
        })

        def gemini(prompt, schema):
            for track, items in decisions_by_track.items():
                if f"search track={track}" in prompt:
                    return {"items": items}
            return {"items": []}

        return provider, learning.discover_events(provider, gemini, programme="Artificial Intelligence", location="Kuala Lumpur", now=NOW)

    def test_keeps_upcoming_city_event_and_filters_past_and_wrong_city(self):
        _, found = self.run_events({
            "city_events": [
                {"index": 0, "relevant": True, "reason": "AI meetup", "sentence": "Meet AI engineers in KL. More text.", "eventType": "city_in_person", "cityMatch": True, "eventDate": "2027-01-10", "startTime": "7:00", "endTime": "21:30", "venueName": "Common Ground", "address": "Bukit Bintang", "organizer": "AI KL", "skills": ["Python", "python", "LLMs"]},
                {"index": 1, "relevant": True, "reason": "AI meetup", "sentence": "Old.", "eventType": "city_in_person", "cityMatch": True, "eventDate": "2026-11-01"},
                {"index": 2, "relevant": True, "reason": "AI meetup", "sentence": "Penang.", "eventType": "city_in_person", "cityMatch": False, "eventDate": "2027-01-05"},
            ],
            "online_live": [{"index": 0, "relevant": True, "reason": "Webinar", "sentence": "Learn Azure AI live", "eventType": "online_live", "cityMatch": False, "eventDate": "2027-01-03", "startTime": "25:00"}],
            "courses": [{"index": 0, "relevant": True, "reason": "Course", "sentence": "Learn ML basics.", "eventType": "online_self_paced", "cityMatch": False, "eventDate": "2020-01-01"}],
        })
        titles = [item["title"] for item in found["results"]]
        self.assertEqual(titles, ["Azure student webinar", "KL AI meetup", "Machine Learning"])
        city = found["results"][1]
        self.assertEqual(city["eventType"], "city_in_person")
        self.assertEqual(city["eventCity"], "Kuala Lumpur")
        self.assertEqual(city["startTime"], "07:00")
        self.assertEqual(city["description"], "Meet AI engineers in KL.")
        self.assertEqual(city["skills"], ["Python", "LLMs"])
        self.assertEqual(city["registrationUrl"], "https://lu.ma/kl-ai")
        self.assertEqual(city["onlineUrl"], "")
        webinar = found["results"][0]
        self.assertEqual(webinar["startTime"], "")
        self.assertEqual(webinar["onlineUrl"], "https://events.microsoft.com/live")
        self.assertEqual(webinar["eventCity"], "")
        course = found["results"][2]
        self.assertEqual(course["eventDate"], "")
        self.assertTrue(course["evergreen"])
        reasons = {item["title"]: item["reason"] for item in found["filteredOut"]}
        self.assertIn("already taken place", reasons["Old meetup"])
        self.assertIn("not in the selected city", reasons["Penang meetup"])
        for item in found["results"]:
            main._clean_learning_resource(item)

    def test_event_without_date_or_too_far_ahead_is_filtered(self):
        today = learning.city_today("Kuala Lumpur", NOW)
        no_date = learning.EventDecision(index=0, relevant=True, reason="x", eventType="online_live", eventDate="")
        far = learning.EventDecision(index=0, relevant=True, reason="x", eventType="online_live", eventDate="2027-12-01")
        self.assertIn("clear event date", learning.event_rejection(no_date, "online_live", today))
        self.assertIn("more than", learning.event_rejection(far, "online_live", today))

    def test_open_search_fallback_runs_when_domain_search_is_empty(self):
        provider, found = self.run_events({}, results_by_track={})
        city_calls = [call for call in provider.calls if "meetup workshop" in call["query"]]
        self.assertEqual(len(city_calls), 2)
        self.assertIsNotNone(city_calls[0]["domains"])
        self.assertIsNone(city_calls[1]["domains"])
        self.assertEqual(found["results"], [])

    def test_configuration_error_stops_and_is_reported(self):
        class Unconfigured(FakeProvider):
            def search(self, *args, **kwargs):
                raise web_search_discovery.DiscoveryConfigurationError("Set EXA_API_KEY")

        found = learning.discover_events(Unconfigured({}), lambda prompt, schema: {"items": []}, programme="Software Engineering", location="Dubai", now=NOW)
        self.assertEqual(found["errors"], ["Set EXA_API_KEY"])
        self.assertEqual(len(found["queries"]), 1)


class ApuAndCityTests(unittest.TestCase):
    def test_apu_campus_event_is_mapped_and_listed_first(self):
        provider = FakeProvider({
            "Asia Pacific University": [page("https://gdg.community.dev/events/details/google-gdg-on-campus-asia-pacific-university-presents-build-with-ai/", "Build with AI at APU")],
            "meetup workshop": [page("https://www.meetup.com/javascript-malaysia/events/310491351", "JavaScript Malaysia meetup")],
        })

        def gemini(prompt, schema):
            if "search track=apu_events" in prompt:
                return {"items": [{"index": 0, "relevant": True, "reason": "APU GDG", "sentence": "Build an AI app with GDG on Campus APU.", "eventType": "city_in_person", "cityMatch": True, "atApuCampus": True, "eventDate": "2027-01-20", "venueName": "Auditorium 3", "organizer": "GDG on Campus APU"}]}
            if "search track=city_events" in prompt:
                return {"items": [{"index": 0, "relevant": True, "reason": "JS meetup", "sentence": "Meet JavaScript developers.", "eventType": "city_in_person", "cityMatch": True, "eventDate": "2027-01-08", "venueName": "Common Ground", "address": "Bukit Bintang"}]}
            return {"items": []}

        found = learning.discover_events(provider, gemini, programme="Software Engineering", location="Kuala Lumpur", now=NOW)
        first, second = found["results"]
        self.assertEqual(first["title"], "Build with AI at APU")
        self.assertTrue(first["apuEvent"])
        self.assertEqual(first["eventType"], "apu_in_person")
        self.assertEqual(first["room"], "Auditorium 3")
        self.assertEqual(first["eventCity"], "Kuala Lumpur")
        self.assertFalse(second["apuEvent"])

    def test_apu_campus_flag_is_ignored_outside_kuala_lumpur(self):
        provider = FakeProvider({"Asia Pacific University": [page("https://lu.ma/apu-talk", "APU AI talk")]})

        def gemini(prompt, schema):
            if "search track=apu_events" in prompt:
                return {"items": [{"index": 0, "relevant": True, "reason": "APU", "sentence": "Talk.", "eventType": "city_in_person", "cityMatch": False, "atApuCampus": True, "eventDate": "2027-01-20"}]}
            return {"items": []}

        found = learning.discover_events(provider, gemini, programme="Artificial Intelligence", location="Singapore", now=NOW)
        self.assertEqual(found["results"], [])
        self.assertIn("not in the selected city", found["filteredOut"][0]["reason"])

    def test_every_city_and_programme_searches_its_own_country(self):
        cases = (
            ("Kuala Lumpur", "Software Engineering", "malaysia", "mdec.my"),
            ("Singapore", "Artificial Intelligence", "singapore", "sginnovate.com"),
            ("Dubai", "Data Science/Analytics", "united arab emirates", "in5.ae"),
            ("Riyadh", "Information Technology", "saudi arabia", "tuwaiq.edu.sa"),
        )
        for location, programme, country, local_domain in cases:
            with self.subTest(location=location):
                events = FakeProvider({})
                learning.discover_events(events, lambda prompt, schema: {"items": []}, programme=programme, location=location, now=NOW)
                city = [call for call in events.calls if f"in {location}" in call["query"]]
                self.assertEqual(city[0]["country"], country)
                self.assertIn(local_domain, city[0]["domains"])
                self.assertIn(programme, city[0]["query"])
                guides = FakeProvider({})
                learning.discover_guides(guides, lambda prompt, schema: {"items": []}, programme=programme, location=location, now=NOW)
                self.assertEqual(len(guides.calls), 3)
                for call in guides.calls:
                    self.assertEqual(call["country"], country)
                    self.assertIn(programme, call["query"])
                    self.assertEqual(call["start"], "")


class PrefilterTests(unittest.TestCase):
    """URL shapes taken from real search results for KL software engineering and Singapore AI."""

    def test_rejects_listing_group_social_and_personal_cv_pages(self):
        rejected = (
            ("https://dev.events/meetups/AS/MY/Kuala_Lumpur/tech", "dev.events", "events"),
            ("https://www.meetup.com/junior-developers-malaysia/join", "Junior Developers Malaysia", "events"),
            ("https://www.meetup.com/Junior-Developers-Malaysia", "Junior Developers Malaysia", "events"),
            ("https://www.eventbrite.sg/d/singapore--singapore/ai/", "AI events in Singapore", "events"),
            ("https://sg.linkedin.com/in/someone", "Last week, I supported", "events"),
            ("https://t.me/s/hackathonsinsg/262", "t.me", "events"),
            ("https://lu.ma/discover", "Discover events", "events"),
            ("https://example.com/blog", "Top 10 tech events in Kuala Lumpur 2027", "events"),
            ("https://www.edx.org/learn/artificial-intelligence", "Artificial intelligence courses", "courses"),
            ("https://www.coursera.org/courses?query=machine%20learning", "ML courses", "courses"),
            ("https://imy1l.github.io/YousSite/Resume.pdf", "imy1l.github.io", "guides"),
            ("https://example.com/files/john-cv.pdf", "John CV", "guides"),
            ("https://my.jobstreet.com/job/12345678", "Software Engineer Intern", "guides"),
        )
        for url, title, kind in rejected:
            with self.subTest(url=url):
                self.assertIsNotNone(learning.prefilter_reason(url, title, kind))

    def test_keeps_specific_event_course_and_guide_pages(self):
        kept = (
            ("https://www.meetup.com/javascript-malaysia/events/310491351", "JavaScript Malaysia meetup", "events"),
            ("https://luma.com/mwk111mg", "The Polkadot APAC Hackathon Meetup Tour: Kuala Lumpur", "events"),
            ("https://gdg.community.dev/events/details/google-gdg-on-campus-asia-pacific-university-presents-intro-to-web-development/", "Introduction to Web Development & APIs", "events"),
            ("https://www.sginnovate.com/event/aaai26-build-good-student-hackathon", "AAAI26 Build Good student hackathon", "events"),
            ("https://www.coursera.org/learn/machine-learning", "Machine Learning", "courses"),
            ("https://www.edx.org/learn/computer-science/harvard-university-cs50s-introduction-to-computer-science", "CS50", "courses"),
            ("https://my.jobstreet.com/career-advice/article/ats-format-resume-template-tips", "ATS format resume: Template and tips", "guides"),
            ("https://www.coursera.org/in/articles/software-engineer-resume", "Software Engineer Resume: Examples, Tips, and More", "guides"),
            ("https://medium.com/theumhack/intern-resume-guide-db405b7452ea", "Intern resume guide", "guides"),
        )
        for url, title, kind in kept:
            with self.subTest(url=url):
                self.assertIsNone(learning.prefilter_reason(url, title, kind))

    def test_listing_pages_never_reach_gemini(self):
        provider = FakeProvider({"meetup workshop": [
            page("https://dev.events/meetups/AS/MY/Kuala_Lumpur/tech", "dev.events"),
            page("https://www.meetup.com/javascript-malaysia/events/310491351", "JavaScript Malaysia meetup"),
        ]})
        prompts = []

        def gemini(prompt, schema):
            prompts.append(prompt)
            return {"items": []}

        found = learning.discover_events(provider, gemini, programme="Software Engineering", location="Kuala Lumpur", now=NOW)
        city_prompt = next(prompt for prompt in prompts if "search track=city_events" in prompt)
        self.assertIn("javascript-malaysia", city_prompt)
        self.assertNotIn("dev.events", city_prompt)
        self.assertTrue(all(call["start"] == "" for call in provider.calls))
        self.assertIn("directory", next(item["reason"] for item in found["filteredOut"] if "dev.events" in item["url"]))


class GuideDiscoveryTests(unittest.TestCase):
    def test_maps_tracks_to_categories_and_ranks_country_specific_first(self):
        provider = FakeProvider({
            "CV resume": [page("https://example.com/general-cv", "General CV tips"), page("https://example.sa/saudi-cv", "Saudi CV guide")],
            "interview preparation": [page("https://example.com/interview", "Interview prep")],
            "in-demand": [page("https://example.com/skills", "Skills report")],
        })

        def gemini(prompt, schema):
            if "CV or resume" in prompt:
                return {"items": [
                    {"index": 0, "relevant": True, "reason": "General", "sentence": "General CV advice.", "countrySpecific": False},
                    {"index": 1, "relevant": True, "reason": "Local", "sentence": "How Saudi employers read CVs.", "countrySpecific": True},
                ]}
            if "interviews" in prompt:
                return {"items": [{"index": 0, "relevant": False, "reason": "Course sales page", "sentence": "", "countrySpecific": False}]}
            return {"items": [{"index": 0, "relevant": True, "reason": "Skills", "sentence": "Skills employers want.", "countrySpecific": True, "skills": ["SQL", "Cloud"]}]}

        found = learning.discover_guides(provider, gemini, programme="Software Engineering", location="Riyadh", now=NOW)
        self.assertEqual([item["title"] for item in found["results"]], ["Saudi CV guide", "General CV tips", "Skills report"])
        self.assertEqual(found["results"][0]["category"], "guides")
        self.assertEqual(found["results"][0]["focus"], "cv")
        self.assertEqual(found["results"][2]["category"], "skills")
        self.assertEqual(found["results"][2]["skills"], ["SQL", "Cloud"])
        self.assertTrue(all(call["country"] == "saudi arabia" for call in provider.calls))
        self.assertEqual(found["filteredOut"][0]["reason"], "Course sales page")
        for item in found["results"]:
            main._clean_learning_resource(item)


class ResourceRulesTests(unittest.TestCase):
    def base(self, **updates):
        value = {"title": "CV checklist", "category": "guides", "programmes": ["Software Engineering"], "locations": ["Dubai"], "skills": []}
        value.update(updates)
        return value

    def test_focus_is_validated_and_normalised(self):
        self.assertEqual(main._clean_learning_resource(self.base(focus="interview"))["focus"], "interview")
        self.assertEqual(main._clean_learning_resource(self.base(category="skills", focus=""))["focus"], "skills")
        self.assertEqual(main._clean_learning_resource(self.base(category="news", focus="cv"))["focus"], "")
        with self.assertRaises(HTTPException):
            main._clean_learning_resource(self.base(focus="salary"))

    def test_ended_events_leave_the_student_feed(self):
        def event(**updates):
            value = {"category": "events", "eventType": "city_in_person", "eventDate": "2026-12-22", "timezone": "Asia/Dubai"}
            value.update(updates)
            return value

        self.assertTrue(learning.event_has_ended(event(), NOW))
        self.assertFalse(learning.event_has_ended(event(eventEndDate="2026-12-23"), NOW))
        self.assertFalse(learning.event_has_ended(event(eventType="online_self_paced"), NOW))
        self.assertFalse(learning.event_has_ended({"category": "guides", "eventDate": "2020-01-01"}, NOW))


if __name__ == "__main__":
    unittest.main()
