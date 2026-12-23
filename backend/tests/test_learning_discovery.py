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
            if key in query and (include_domains is not None or key != "restricted-empty"):
                return results
        return []

    def fetch_resource_metadata(self, urls):
        return {url: {"text": f"Page text for {url}", "image": "https://img.example/cover.png"} for url in urls}, 0.0


def page(url, title="Item"):
    return {"url": url, "title": title, "snippet": "snippet", "published_date": "2026-12-01"}


class EventDiscoveryTests(unittest.TestCase):
    def run_events(self, decisions_by_track, results_by_track=None):
        provider = FakeProvider(results_by_track or {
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
