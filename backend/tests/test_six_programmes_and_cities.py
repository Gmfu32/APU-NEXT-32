"""Internship Discovery and Learning Resources cover six programmes and six cities,
and the browser's dropdowns list the same ones the server accepts."""
import re
import unittest
from pathlib import Path

from app import demo_world, learning_discovery, main, web_search_discovery as wsd

ROOT = Path(__file__).resolve().parents[2]
SIX_CITIES = {"Kuala Lumpur", "Riyadh", "Singapore", "Dubai", "Doha", "Jakarta"}
SIX_PROGRAMMES = {"Software Engineering", "Information Technology", "Artificial Intelligence", "Data Science/Analytics", "Cyber Security", "Accounting & Finance (FinTech)"}


def ts_list(path: str, name: str) -> set[str]:
    text = (ROOT / path).read_text(encoding="utf-8")
    body = re.search(rf"{name}\s*=\s*\[(.*?)\]", text, re.S).group(1)
    return set(re.findall(r"'([^']+)'", body))


class InternshipDiscoveryTests(unittest.TestCase):
    def test_server_accepts_six_programmes_and_cities(self) -> None:
        self.assertEqual(set(wsd.PROGRAMS), SIX_PROGRAMMES)
        self.assertEqual(set(wsd.LOCATIONS), SIX_CITIES)
        for city in wsd.LOCATIONS:
            self.assertIn(city, wsd.PREFERRED_DOMAINS_BY_CITY)
            self.assertIn(city, wsd.COUNTRY_BY_CITY)
            self.assertIn(city, wsd.LOCATION_ALIASES)
        for programme in wsd.PROGRAMS:
            self.assertEqual(len(wsd.PROGRAM_SEARCH_TERMS[programme]), 4)
            self.assertTrue(wsd.PROGRAM_TITLE_KEYWORDS[programme])

    def test_the_original_four_cities_search_exactly_as_before(self) -> None:
        self.assertEqual(wsd.build_search_queries("Software Engineering", "Kuala Lumpur")[0], "software engineer internship kuala lumpur")
        self.assertEqual(wsd.build_search_queries("Data Science/Analytics", "Riyadh")[1], "data analytics internship cooperative training riyadh")
        self.assertEqual(wsd.PREFERRED_DOMAINS_BY_CITY["Dubai"][0], "ae.linkedin.com")

    def test_new_cities_and_programmes_build_queries(self) -> None:
        self.assertEqual(wsd.build_search_queries("Cyber Security", "Doha")[0], "cyber security internship co-op doha")
        self.assertEqual(wsd.build_search_queries("Accounting & Finance (FinTech)", "Jakarta")[0], "fintech internship jakarta")
        self.assertTrue(wsd.location_matches_city("Jakarta", "South Jakarta, Indonesia"))
        self.assertTrue(wsd.location_matches_city("Doha", "Doha, Qatar"))

    def test_browser_dropdowns_list_the_same_choices(self) -> None:
        self.assertEqual(ts_list("src/constants/opportunitiesDiscovery.ts", "DISCOVERY_LOCATIONS"), SIX_CITIES)
        text = (ROOT / "src/constants/opportunitiesDiscovery.ts").read_text(encoding="utf-8")
        labels = set(re.findall(r"label: '([^']+)'", text))
        ids = re.findall(r"careerjetProgrammeId: '([^']+)'", text)
        self.assertEqual(labels, SIX_PROGRAMMES)
        self.assertTrue(all(main.get_programme(value) for value in ids))


class LearningResourcesTests(unittest.TestCase):
    def test_server_accepts_six_programmes_and_cities(self) -> None:
        self.assertEqual(set(main.LEARNING_PROGRAMMES), SIX_PROGRAMMES)
        self.assertEqual(set(main.LEARNING_LOCATIONS), SIX_CITIES)
        self.assertEqual(set(learning_discovery.CITY_CONFIG), SIX_CITIES)
        self.assertEqual(set(learning_discovery.CITY_EVENT_DOMAINS), SIX_CITIES)
        self.assertEqual(learning_discovery.CITY_CONFIG["Jakarta"][1], "Asia/Jakarta")
        self.assertEqual(learning_discovery.CITY_CONFIG["Doha"][1], "Asia/Qatar")

    def test_staff_and_student_pages_list_the_same_choices(self) -> None:
        for path in ("src/pages/admin/LearningResourcesPage.tsx", "src/pages/student/CareerGuidancePage.tsx"):
            self.assertEqual(ts_list(path, "const PROGRAMMES"), SIX_PROGRAMMES, path)
            self.assertEqual(ts_list(path, "const LOCATIONS"), SIX_CITIES, path)

    def test_a_doha_event_for_cyber_security_is_accepted(self) -> None:
        cleaned = main._clean_learning_resource({
            "title": "CTF night", "category": "events", "programmes": ["Cyber Security"], "locations": ["Doha"],
            "eventType": "city_in_person", "eventCity": "Doha", "venueName": "Hub", "eventDate": "2027-01-20", "timezone": "Asia/Qatar",
        })
        self.assertEqual(cleaned["locations"], ["Doha"])

    def test_every_seeded_resource_passes_the_staff_form_rules(self) -> None:
        for title, category, programmes, cities, status, extra in demo_world.RESOURCES:
            data = {"title": title, "category": category, "programmes": list(dict.fromkeys(demo_world.LEARNING_PROGRAMME[pid] for pid in programmes)), "locations": cities,
                    **{key: value for key, value in extra.items() if key not in ("days", "sourceName")}, "eventDate": "2027-02-01" if "days" in extra else ""}
            main._clean_learning_resource(data)
        seeded_cities = {city for item in demo_world.RESOURCES for city in item[3]}
        seeded_programmes = {demo_world.LEARNING_PROGRAMME[pid] for item in demo_world.RESOURCES for pid in item[2]}
        self.assertEqual(seeded_cities, SIX_CITIES)
        self.assertEqual(seeded_programmes, SIX_PROGRAMMES)


if __name__ == "__main__":
    unittest.main()
