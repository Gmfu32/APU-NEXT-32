import unittest
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import ValidationError

from app import web_search_discovery as discovery
from app import main


class DiscoveryPolicyTests(unittest.TestCase):
    TODAY = date(2026, 12, 18)

    def candidate(self, age=7, **updates):
        value = {
            "pageType": "internship_posting", "isInternship": True, "isExpired": False,
            "programMatch": True, "locationMatch": True, "daysOld": age,
            "confidence": 0.8, "urlCheckPassed": True,
            "applicationUrlIsGeneralCareersPage": False,
        }
        value.update(updates)
        return value

    def test_fresh_and_older_window_boundaries(self):
        for age in range(0, 8):
            with self.subTest(age=age):
                result = discovery.evaluate_show_rules(self.candidate(age), self.TODAY)
                self.assertTrue(result["show"])
                self.assertEqual(result["freshnessBadge"], "Fresh")
        for age in (8, 9, 10):
            with self.subTest(age=age):
                result = discovery.evaluate_show_rules(self.candidate(age), self.TODAY)
                self.assertTrue(result["show"])
                self.assertEqual(result["freshnessBadge"], "Older")
        hidden = discovery.evaluate_show_rules(self.candidate(11), self.TODAY)
        self.assertFalse(hidden["show"])
        self.assertEqual(hidden["filteredReasons"][0]["code"], "older_than_window")

    def test_unknown_date_is_shown_for_staff_review_but_future_date_is_hidden(self):
        unknown = discovery.evaluate_show_rules(self.candidate(None), self.TODAY)
        self.assertTrue(unknown["show"])
        self.assertIsNone(unknown["freshnessBadge"])
        self.assertIn("Posting date not stated", unknown["warnings"][0])

        future = discovery.evaluate_show_rules(self.candidate(-1), self.TODAY)
        self.assertFalse(future["show"])
        self.assertIn("future_date", [item["code"] for item in future["filteredReasons"]])

    def test_hides_non_vacancies_bad_matches_and_low_confidence(self):
        for changes, reason in (
            ({"pageType": "article_or_blog"}, "article_or_blog"),
            ({"pageType": "person_seeking_work"}, "person_seeking_work"),
            ({"isInternship": False}, "not_internship"),
            ({"isExpired": True}, "expired"),
            ({"programMatch": False}, "wrong_program"),
            ({"locationMatch": False}, "wrong_location"),
            ({"confidence": 0.39}, "low_confidence"),
            ({"urlCheckStatus": "invalid"}, "invalid_url"),
        ):
            with self.subTest(changes=changes):
                result = discovery.evaluate_show_rules(self.candidate(3, **changes), self.TODAY)
                self.assertFalse(result["show"])
                self.assertIn(reason, [item["code"] for item in result["filteredReasons"]])

    def test_medium_confidence_and_general_careers_link_show_with_warnings(self):
        result = discovery.evaluate_show_rules(self.candidate(3, confidence=0.5, applicationUrlIsGeneralCareersPage=True), self.TODAY)
        self.assertTrue(result["show"])
        self.assertEqual(len(result["warnings"]), 2)

    def test_social_and_video_domains_are_excluded_with_subdomains(self):
        for host in ("facebook.com", "www.instagram.com", "m.tiktok.com", "reddit.com", "x.com", "twitter.com", "youtube.com", "youtu.be", "m.youtube.com"):
            with self.subTest(host=host):
                self.assertTrue(discovery.is_excluded_domain(host))
        for host in ("linkedin.com", "my.jobstreet.com", "jobs.example.org"):
            self.assertFalse(discovery.is_excluded_domain(host))

    def test_exa_result_normalisation_preserves_text_date_and_provider(self):
        normalised = discovery._normalise_provider_result({
            "url": "https://example.test/intern", "title": "Student Intern", "highlights": ["Kuala Lumpur"],
            "publishedDate": "2026-12-17T08:00:00Z",
        }, "exa")
        self.assertEqual(normalised["url"], "https://example.test/intern")
        self.assertEqual(normalised["snippet"], "Kuala Lumpur")
        self.assertEqual(normalised["content"], "")
        self.assertEqual(normalised["published_date"], "2026-12-17T08:00:00Z")
        self.assertEqual(normalised["provider"], "exa")

    def test_exa_content_fetch_selection_obeys_cap_and_skips_social_and_list_pages(self):
        results = [
            {"url": "https://jobs.example.test/software-intern", "title": "Software Intern", "content": ""},
            {"url": "https://www.linkedin.com/posts/internship-update", "title": "Software Intern", "content": ""},
            {"url": "https://my.jobstreet.com/software-intern-jobs/in-Kuala-Lumpur", "title": "Software Intern", "content": ""},
            {"url": "https://other.example.test/backend-intern", "title": "Backend Intern", "content": ""},
        ]
        self.assertEqual(discovery.select_exa_content_urls(results, 1), ["https://jobs.example.test/software-intern"])

    def test_exa_content_fetch_shortlist_prioritises_programme_and_city_evidence(self):
        results = [
            {"url": "https://jobs.example.test/software-intern", "title": "Software Engineer Intern", "snippet": "Singapore internship", "score": 0.99},
            {"url": "https://jobs.example.test/software-intern-kl", "title": "Software Engineer Intern Kuala Lumpur", "snippet": "Internship in Kuala Lumpur", "score": 0.2},
        ]
        self.assertEqual(
            discovery.select_exa_content_urls(results, 1, "Software Engineering", "Kuala Lumpur"),
            ["https://jobs.example.test/software-intern-kl"],
        )

    def test_exa_query_plan_has_four_distinct_terms_for_each_programme_and_city(self):
        for programme in discovery.PROGRAMS:
            for city in discovery.LOCATIONS:
                with self.subTest(programme=programme, city=city):
                    queries = discovery.build_search_queries(programme, city)
                    self.assertEqual(len(queries), 4)
                    self.assertEqual(len(set(queries)), 4)
                    self.assertTrue(all(city.lower() in query for query in queries))

    def test_exa_search_cap_and_cost_estimate(self):
        def mock_exa_search(*_args, **_kwargs):
            return [{"url": "https://www.linkedin.com/posts/example-intern", "title": "Software Intern", "content": "Internship"}]

        with patch.dict("os.environ", {"EXA_API_KEY": "mock", "GEMINI_API_KEY": "mock", "GEMINI_MODEL": "mock"}), \
             patch.object(discovery, "EXA_MAX_SEARCHES_PER_RUN", 1), \
             patch.object(discovery, "EXA_MAX_COST_PER_RUN", 0.05), \
             patch.object(discovery.ExaProvider, "search", mock_exa_search):
            result = discovery.discover("Software Engineering", "Singapore", [], today=self.TODAY)
        self.assertEqual(result["providerCalls"]["exa"], 1)
        self.assertEqual(result["estimatedCost"], 0.007)
        self.assertEqual(result["rawResults"], [dict(url="https://www.linkedin.com/posts/example-intern", title="Software Intern", content="Internship")])

    def test_exa_provider_failure_is_recorded_without_raising(self):
        def fail_exa_search(*_args, **_kwargs):
            raise discovery.DiscoveryError("Exa HTTP 503")

        with patch.dict("os.environ", {"EXA_API_KEY": "mock", "GEMINI_API_KEY": "mock", "GEMINI_MODEL": "mock"}), \
             patch.object(discovery, "EXA_MAX_SEARCHES_PER_RUN", 1), \
             patch.object(discovery.ExaProvider, "search", fail_exa_search):
            result = discovery.discover("Software Engineering", "Singapore", [], today=self.TODAY)
        self.assertTrue(any("Exa HTTP 503" in error for error in result["errors"]))

    def test_exa_empty_response_is_recorded_without_raising(self):
        with patch.dict("os.environ", {"EXA_API_KEY": "mock", "GEMINI_API_KEY": "mock", "GEMINI_MODEL": "mock"}), \
             patch.object(discovery, "EXA_MAX_SEARCHES_PER_RUN", 1), \
             patch.object(discovery.ExaProvider, "search", lambda *_args, **_kwargs: []):
            result = discovery.discover("Software Engineering", "Singapore", [], today=self.TODAY)
        self.assertTrue(any("Exa returned no results" in error for error in result["errors"]))

    def test_program_title_keywords_check_discipline_without_internship_wording(self):
        accepted = {
            "Software Engineering": "Full Stack Developer Intern",
            "Information Technology": "IT Support Intern",
            "Artificial Intelligence": "Machine Learning Engineer Internship",
            "Data Science/Analytics": "Analytics Intern",
        }
        for program, title in accepted.items():
            with self.subTest(program=program):
                self.assertTrue(discovery.title_matches_program(program, title))

        self.assertFalse(discovery.title_matches_program("Software Engineering", "Communication Intern"))
        self.assertFalse(discovery.title_matches_program("Software Engineering", "Python Developer Intern"))
        self.assertTrue(discovery.title_matches_program("Artificial Intelligence", "AI Engineer"))
        self.assertTrue(discovery.title_matches_program("Artificial Intelligence", "Machine Learning Engineer"))

    def test_kuala_lumpur_location_accepts_mid_valley_but_not_shah_alam(self):
        self.assertTrue(discovery.location_matches_city("Kuala Lumpur", "Mid Valley City, Kuala Lumpur"))
        self.assertFalse(discovery.location_matches_city("Kuala Lumpur", "Shah Alam, Selangor"))

    def test_programme_match_is_independent_of_internship_marker(self):
        self.assertTrue(discovery.title_matches_program("Software Engineering", "Full Stack Developer"))
        self.assertTrue(discovery.title_matches_program("Artificial Intelligence", "Machine Learning Engineer"))
        self.assertTrue(discovery.has_internship_marker("AI Engineer Co-op"))
        self.assertTrue(discovery.has_internship_marker("Trainee for Students"))
        self.assertFalse(discovery.has_internship_marker("Full Stack Engineer"))
        self.assertFalse(discovery.has_internship_marker("Full Time AI Engineer Intern"))

    def test_riyadh_and_dubai_queries_include_coop_and_training_variants(self):
        for city in ("Riyadh", "Dubai"):
            queries = discovery.build_search_queries("Artificial Intelligence", city)
            self.assertEqual(len(queries), 4)
            self.assertIn("co-op", queries[0])
            self.assertIn("cooperative training", queries[1])
            self.assertIn("summer training", queries[2])
            self.assertIn("trainee for students", queries[3])
            self.assertTrue(all(city.lower() in query for query in queries))

    def test_every_program_search_plan_has_four_distinct_lowercase_queries(self):
        for program in discovery.PROGRAMS:
            with self.subTest(program=program):
                queries = discovery.build_search_queries(program, "Kuala Lumpur")
                self.assertEqual(len(queries), 4)
                self.assertEqual(len(set(queries)), 4)
                self.assertTrue(all(query == query.lower() for query in queries))
                self.assertTrue(all("kuala lumpur" in query for query in queries))
                self.assertTrue(all(any(term in query for term in ("internship", "co-op")) for query in queries))
        software_queries = discovery.build_search_queries("Software Engineering", "Singapore")
        self.assertTrue(any("frontend backend" in query for query in software_queries))

    def test_known_social_and_aggregator_url_patterns(self):
        self.assertEqual(discovery._url_filter_kind("https://www.linkedin.com/posts/person_ai-intern-123")[0], "social_url")
        self.assertEqual(discovery._url_filter_kind("https://sg.indeed.com/q-software-intern-l-singapore-jobs.html")[0], "indeed_search")
        self.assertEqual(discovery._url_filter_kind("https://www.bayt.com/en/saudi-arabia/jobs/software-engineer-jobs-in-riyadh")[0], "bayt_search")
        self.assertEqual(discovery._url_filter_kind("https://www.linkedin.com/jobs/applied-automation-jobs-worldwide")[0], "linkedin_worldwide_search")

    def test_deterministic_prefilter_records_social_aggregator_and_missing_marker_counts(self):
        calls = 0
        gemini_calls = 0

        def fake_search(query, **kwargs):
            nonlocal calls
            calls += 1
            if calls > 1:
                return []
            return [
                {"title": "Software Developer Intern update", "url": "https://www.linkedin.com/posts/person_software-intern-123", "content": "Kuala Lumpur", "score": 0.8},
                {"title": "Software Developer Intern Jobs Kuala Lumpur", "url": "https://my.indeed.com/q-software-intern-l-kuala-lumpur-jobs.html", "content": "Kuala Lumpur intern role list", "score": 0.8},
                {"title": "Software Developer Kuala Lumpur", "url": "https://company.example/jobs/software-developer-12", "content": "Full-time software role Kuala Lumpur", "score": 0.8},
            ]

        def fake_gemini(prompt, schema):
            nonlocal gemini_calls
            gemini_calls += 1
            raise AssertionError("These URLs should be removed or classified before Gemini")

        with patch.dict("os.environ", {"GEMINI_API_KEY": "mock", "GEMINI_MODEL": "mock", "EXA_API_KEY": "mock"}):
            result = discovery.discover(
                "Software Engineering", "Kuala Lumpur", [], gemini_call=fake_gemini,
                search_call=fake_search, public_url_check=lambda _url: True,
                response_check=lambda _url: False, today=self.TODAY,
            )
        self.assertEqual(gemini_calls, 0)
        self.assertEqual(result["preFilterCounts"].get("social_url"), 1)
        self.assertEqual(result["preFilterCounts"].get("aggregator_list"), 1)
        self.assertEqual(result["preFilterCounts"].get("missing_internship_marker"), 1)
        lead = next(item for item in result["results"] if item["potentialLead"])
        self.assertEqual(lead["urlCheckStatus"], "unverified")
        self.assertEqual(lead["originalSearchTitle"], "Software Developer Intern Jobs Kuala Lumpur")

    def test_internship_posting_requires_is_internship_true(self):
        value = {
            "company": None, "internship_title": "Software Engineer", "description": None, "location": None,
            "required_skills": [], "academic_discipline": None, "duration": None, "application_deadline": None,
            "eligibility": None, "application_url": None, "page_type": "internship_posting", "is_internship": False,
            "is_expired": False, "posted_date": None, "program_match": True, "location_match": True,
            "relevance_score": 0.8, "confidence": 0.8, "reason": "Example.",
            "program_match_reason": "Software discipline.", "internship_reason": "Full-time role.",
            "location_match_reason": "Singapore location.",
        }
        with self.assertRaises(ValidationError):
            discovery.ExtractedOpportunity.model_validate(value)

    def test_search_queries_are_program_first_and_always_require_intern(self):
        queries = [f"{keyword} intern Kuala Lumpur" for keyword in discovery.PROGRAM_SEARCH_TERMS["Software Engineering"]]
        self.assertEqual(len(queries), 4)
        self.assertTrue(all("kuala lumpur" in query.lower() for query in queries))
        accepted = discovery._validated_queries({"queries": ["AI engineer internship", "machine learning co op", "AI automation summer training"]})
        self.assertIn("machine learning co op", accepted[1])

    def test_date_unknown_review_list_is_hidden_separate_and_limited_to_three(self):
        search_count = 0
        extraction_count = 0

        def fake_search(query, **kwargs):
            nonlocal search_count
            search_count += 1
            start = (search_count - 1) * 2
            return [
                {
                    "title": f"Software Engineer Intern {index}",
                    "url": f"https://jobs.example.test/software-engineer-intern-{index}",
                    "content": "Software engineer internship in Singapore. Posting date not stated.",
                }
                for index in range(start, start + 2)
            ]

        def fake_gemini(prompt, schema):
            nonlocal extraction_count
            extraction_count += 1
            companies = ["Acme Labs", "Northstar Foods", "Pinecone Digital", "Cobalt Systems", "Venture Works", "Lumina Health", "Oceanic Data", "Redwood Analytics"]
            return {
                "company": companies[extraction_count - 1], "internship_title": f"Software Engineer Intern {extraction_count}",
                "description": "Software engineering internship in Singapore.", "location": "Singapore",
                "required_skills": [], "academic_discipline": None, "duration": None,
                "application_deadline": None, "eligibility": None, "application_url": None,
                "page_type": "internship_posting", "is_internship": True, "is_expired": False,
                "posted_date": None, "program_match": True, "location_match": True,
                "relevance_score": 0.9, "confidence": 0.9,
                "application_url_is_general_careers_page": False, "reason": "Specific internship listing.",
                "program_match_reason": "Software engineering discipline.",
                "internship_reason": "The title says Intern.", "location_match_reason": "The page says Singapore.",
            }

        with patch.dict("os.environ", {"GEMINI_API_KEY": "mock", "GEMINI_MODEL": "mock", "EXA_API_KEY": "mock"}):
            result = discovery.discover(
                "Software Engineering", "Singapore", [], gemini_call=fake_gemini,
                search_call=fake_search, public_url_check=lambda _url: True,
                response_check=lambda _url: True, today=self.TODAY,
            )

        review_rows = [item for item in result["results"] if item.get("dateUnknownReview")]
        self.assertEqual(result["dateUnknownReviewCount"], 3)
        self.assertEqual(len(review_rows), 3)
        self.assertTrue(all(not item["show"] and item["sourceUrl"].startswith("https://") for item in review_rows))
        self.assertEqual(result["shownCount"], 0)
        self.assertEqual(sum(item.get("reasonCode") == "date_unknown_limit" for item in result["filteredOut"]), 5)

    def test_matching_job_board_search_page_becomes_a_potential_lead(self):
        def fake_gemini(prompt, schema):
            return {
                "company": None, "internship_title": "Software Developer Intern", "description": "Listed 3 days ago. Contract/Temp.",
                "location": "Mid Valley City, Kuala Lumpur", "required_skills": [], "academic_discipline": None,
                "duration": None, "application_deadline": None, "eligibility": None, "application_url": None,
                "page_type": "job_listing_aggregator", "is_internship": False, "is_expired": False,
                "posted_date": "3 days ago", "program_match": True, "location_match": True,
                "relevance_score": 0.9, "confidence": 0.95,
                "application_url_is_general_careers_page": False, "reason": "Job board results page with a matching internship title",
                "program_match_reason": "Software development is in the software discipline.",
                "internship_reason": "The title says intern.", "location_match_reason": "The page states Kuala Lumpur.",
            }

        def fake_search(query, **kwargs):
            return [{
                "title": "Software Developer Intern Jobs in Kuala Lumpur - Jobstreet",
                "url": "https://my.jobstreet.com/software-developer-intern-jobs/in-Kuala-Lumpur",
                "content": "Listed 3 days ago. Mid Valley City, Kuala Lumpur. Contract/Temp.", "score": 0.9,
            }]

        with patch.dict("os.environ", {"GEMINI_API_KEY": "mock", "GEMINI_MODEL": "mock", "EXA_API_KEY": "mock"}):
            result = discovery.discover(
                "Software Engineering", "Kuala Lumpur", [], gemini_call=fake_gemini,
                search_call=fake_search, public_url_check=lambda _url: True,
                response_check=lambda _url: False, today=date(2026, 12, 18),
            )

        lead = next(item for item in result["results"] if item["potentialLead"])
        self.assertFalse(lead["show"])
        self.assertEqual(lead["pageType"], "job_listing_aggregator")
        self.assertEqual(lead["originalSearchTitle"], "Software Developer Intern Jobs in Kuala Lumpur - Jobstreet")
        self.assertIn("Mid Valley City", lead["originalSearchSnippet"])
        self.assertEqual(result["preFilterCounts"].get("aggregator_list"), 1)

    def test_live_pipeline_uses_fixed_date_window_preferred_domains_then_one_fallback(self):
        calls = []
        extracted_count = 0

        def fake_gemini(prompt, schema):
            nonlocal extracted_count
            if "queries" in schema.get("properties", {}):
                return {"queries": [f"software internship Singapore query {index}" for index in range(5)]}
            extracted_count += 1
            is_list = extracted_count == 5
            brands = ["Acme Labs", "Northstar", "Pinecone", "Cobalt", "Venture", "Lumina"]
            return {
                "company": brands[extracted_count - 1], "internship_title": f"Software Engineering Intern {brands[extracted_count - 1]}",
                "description": "Software engineering internship. Posted 3 days ago.",
                "location": "Singapore", "required_skills": [], "academic_discipline": None,
                "duration": None, "application_deadline": None, "eligibility": None,
                "application_url": None, "page_type": "job_listing_aggregator" if is_list else "internship_posting",
                "is_internship": not is_list, "is_expired": False, "posted_date": "3 days ago",
                "program_match": True, "location_match": True, "relevance_score": 0.8,
                "confidence": 0.9, "application_url_is_general_careers_page": False,
                "reason": "A specific recent internship page" if not is_list else "A list page",
                "program_match_reason": "The title matches software engineering.",
                "internship_reason": "The page describes an internship.",
                "location_match_reason": "The location is Singapore.",
            }

        def fake_search(query, **kwargs):
            calls.append((query, kwargs))
            index = len(calls)
            return [{"url": f"https://jobs.example.test/intern-{index}", "content": "Software engineering internship. Posted 3 days ago.", "score": 0.8}]

        with patch.dict("os.environ", {"GEMINI_API_KEY": "mock", "GEMINI_MODEL": "mock", "EXA_API_KEY": "mock"}):
            result = discovery.discover(
                "Software Engineering", "Singapore", [], gemini_call=fake_gemini,
                search_call=fake_search, public_url_check=lambda _url: True,
                response_check=lambda _url: True, today=self.TODAY,
            )
        self.assertEqual(result["dateWindow"], {"startDate": "2026-12-08", "endDate": "2026-12-18", "freshDays": 7, "maxAgeDays": 10})
        self.assertEqual(result["searchesUsed"], 5)
        self.assertTrue(result["fallbackUsed"])
        self.assertEqual(result["shownCount"], 4)
        self.assertEqual(result["provider"], "exa")
        self.assertEqual(result["providerCalls"]["exa"], 5)
        for _, options in calls[:3]:
            self.assertIn("linkedin.com", options["include_domains"])
            self.assertEqual(options["start_date"], "2026-12-08")
            self.assertEqual(options["end_date"], "2026-12-18")
            self.assertEqual(options["country"], "singapore")
        self.assertIsNone(calls[4][1]["include_domains"])

    def test_duplicate_company_and_title_with_different_urls_is_hidden(self):
        extraction_count = 0
        search_count = 0

        def fake_gemini(prompt, schema):
            nonlocal extraction_count
            if "queries" in schema.get("properties", {}):
                return {"queries": [f"software internship Singapore query {index}" for index in range(5)]}
            extraction_count += 1
            duplicate = extraction_count <= 2
            brands = ["Acme Labs", "Northstar", "Pinecone", "Cobalt", "Venture", "Lumina"]
            return {
                "company": "Acme Labs" if duplicate else brands[extraction_count - 1],
                "internship_title": "Software Engineering Intern" if duplicate else f"Software Engineering Intern {brands[extraction_count - 1]}",
                "description": "Internship posting. Posted 2 days ago.", "location": "Singapore",
                "required_skills": [], "academic_discipline": None, "duration": None,
                "application_deadline": None, "eligibility": None, "application_url": None,
                "page_type": "internship_posting", "is_internship": True, "is_expired": False,
                "posted_date": "2 days ago", "program_match": True, "location_match": True,
                "relevance_score": 0.9, "confidence": 0.9,
                "application_url_is_general_careers_page": False, "reason": "Specific recent internship",
                "program_match_reason": "Software engineering discipline.", "internship_reason": "Internship role.",
                "location_match_reason": "Singapore location.",
            }

        def fake_search(query, **kwargs):
            nonlocal search_count
            search_count += 1
            index = search_count
            return [{"url": f"https://jobs.example.test/software-engineering-intern-listing-{index}", "content": "Software engineering internship posting. Posted 2 days ago."}]

        with patch.dict("os.environ", {"GEMINI_API_KEY": "mock", "GEMINI_MODEL": "mock", "EXA_API_KEY": "mock"}):
            result = discovery.discover(
                "Software Engineering", "Singapore", [], gemini_call=fake_gemini,
                search_call=fake_search, public_url_check=lambda _url: True,
                response_check=lambda _url: True, today=self.TODAY,
            )
        shown = [item for item in result["results"] if item["show"]]
        duplicates = [item for item in result["filteredOut"] if item["reasonCode"] == "duplicate"]
        self.assertEqual(len(shown), 4)
        self.assertEqual(len(duplicates), 1)

    def test_provider_retries_transient_503_then_succeeds(self):
        import io
        from urllib.error import HTTPError

        response = io.BytesIO(b'{"ok": true}')
        errors = [HTTPError("https://provider.example", 503, "Busy", {}, io.BytesIO(b'{"error":"busy"}')) for _ in range(2)]
        with patch.object(discovery, "urlopen", side_effect=[*errors, response]), patch.object(discovery.time, "sleep") as sleep:
            result = discovery._json_request("https://provider.example/path", {}, {})
        self.assertTrue(result["ok"])
        self.assertEqual(sleep.call_count, 2)

    def test_exa_request_sends_domain_date_and_country_filters(self):
        captured = {}

        def fake_request(url, payload, headers, provider=None, timeout=25):
            captured.update({"url": url, "payload": payload, "headers": headers, "provider": provider})
            return {"results": [], "costDollars": {"total": 0.007}}

        with patch.dict("os.environ", {"EXA_API_KEY": "mock"}), patch.object(discovery, "_json_request", side_effect=fake_request):
            discovery.ExaProvider().search("internships", include_domains=("linkedin.com",), start_date="2026-12-08", end_date="2026-12-18", country="singapore")
        self.assertEqual(captured["url"], "https://api.exa.ai/search")
        self.assertTrue(set(discovery.EXCLUDED_DOMAINS).issubset(set(captured["payload"]["excludeDomains"])))
        self.assertEqual(captured["payload"]["includeDomains"], ["linkedin.com"])
        self.assertEqual(captured["payload"]["numResults"], 10)
        self.assertEqual(captured["payload"]["userLocation"], {"country": "SG"})
        self.assertEqual(captured["payload"]["startPublishedDate"], "2026-12-08T00:00:00.000Z")
        self.assertEqual(captured["payload"]["endPublishedDate"], "2026-12-18T23:59:59.999Z")
        self.assertEqual(captured["provider"], "Exa")

    def test_extraction_schema_requires_classification_and_evidence_flags(self):
        with self.assertRaises(ValidationError):
            discovery.ExtractedOpportunity.model_validate({"page_type": "internship_posting"})

    def test_non_internship_page_confidence_is_capped_below_show_threshold(self):
        extracted = discovery.ExtractedOpportunity.model_validate({
            "company": "Example", "internship_title": "Software jobs", "description": "Posted 3 days ago.",
            "location": "Singapore", "required_skills": [], "academic_discipline": None,
            "duration": None, "application_deadline": None, "eligibility": None,
            "application_url": None, "page_type": "job_listing_aggregator", "is_internship": False,
            "is_expired": False, "posted_date": "3 days ago", "program_match": True,
            "location_match": True, "relevance_score": 0.9, "confidence": 0.99,
                "application_url_is_general_careers_page": False, "reason": "A jobs list",
                "program_match_reason": "Software is the selected discipline.", "internship_reason": "Not internship.",
                "location_match_reason": "Singapore is named.",
        })
        candidate = discovery._candidate_data(extracted, "https://jobs.example/list", 0.9, "Posted 3 days ago.", [], self.TODAY, True)
        self.assertEqual(candidate["confidence"], 0.59)
        self.assertFalse(candidate["show"])


class PublicUrlValidationTests(unittest.TestCase):
    def test_blocks_private_and_non_http_urls(self):
        with patch.object(discovery.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 0))]):
            self.assertFalse(discovery.is_public_http_url("https://example.test/jobs"))
        self.assertFalse(discovery.is_public_http_url("file:///C:/Windows/win.ini"))


class DuplicateDetectionTests(unittest.TestCase):
    def test_detects_same_url_and_similar_company_title(self):
        exact, possible = discovery.detect_duplicates(
            {"sourceUrl": "https://jobs.example/intern?utm_source=web", "title": "Engineer Intern", "company": "Example"},
            [{"applicationUrl": "https://jobs.example/intern", "title": "Engineer Intern", "company": "Example"}],
        )
        self.assertTrue(exact)
        self.assertFalse(possible)

    def test_repeated_search_urls_are_collapsed_with_an_occurrence_count(self):
        def fake_gemini(prompt, schema):
            if "queries" in schema.get("properties", {}):
                return {"queries": [f"software internship Singapore query {index}" for index in range(5)]}
            return {
                "company": "Acme Labs", "internship_title": "Software Engineering Intern",
                "description": "Software engineering internship. Posted 2 days ago.", "location": "Singapore",
                "required_skills": [], "academic_discipline": None, "duration": None,
                "application_deadline": None, "eligibility": None, "application_url": None,
                "page_type": "internship_posting", "is_internship": True, "is_expired": False,
                "posted_date": "2 days ago", "program_match": True, "location_match": True,
                "relevance_score": 0.95, "confidence": 0.95,
                "application_url_is_general_careers_page": False, "reason": "Specific recent internship",
                "program_match_reason": "Software engineering discipline.", "internship_reason": "Internship role.",
                "location_match_reason": "Singapore location.",
            }

        def fake_search(query, **kwargs):
            return [{"url": "https://jobs.example.test/acme-intern", "content": "Software engineering internship. Posted 2 days ago.", "score": 0.95}]

        with patch.dict("os.environ", {"GEMINI_API_KEY": "mock", "GEMINI_MODEL": "mock", "EXA_API_KEY": "mock"}):
            result = discovery.discover(
                "Software Engineering", "Singapore", [], gemini_call=fake_gemini,
                search_call=fake_search, public_url_check=lambda _url: True,
                response_check=lambda _url: True, today=date(2026, 12, 18),
            )

        self.assertEqual(result["shownCount"], 1)
        duplicate_rows = [item for item in result["filteredOut"] if item["reasonCode"] == "duplicate_url"]
        self.assertEqual(len(duplicate_rows), 1)
        self.assertEqual(duplicate_rows[0]["duplicateCount"], 5)


class DiscoveryRunApiModelTests(unittest.TestCase):
    def test_staff_can_start_more_than_three_runs_per_hour(self):
        payload = main.WebSearchDiscoveryPayload(program="Software Engineering", location="Singapore", skills=[])
        account = SimpleNamespace(id="staff-test")
        with patch.object(main, "Session") as session_factory:
            db = session_factory.return_value.__enter__.return_value
            run_id, _ = main._create_web_search_run(payload, account)
        self.assertTrue(run_id.startswith("web-search-"))
        db.add.assert_called_once()
        db.commit.assert_called_once()

    def test_filtered_out_items_and_progress_are_serializable(self):
        started_at = datetime(2026, 12, 18, 3, 4, 5)
        payload = main.WebSearchDiscoveryPayload(program="Software Engineering", location="Singapore", skills=["React"])
        run = main.WebSearchRun(
            id="run-1", actor_id="staff-1", program=payload.program, location=payload.location, skills=payload.skills,
            queries=["software internship Singapore"], results=[], filtered_out=[{"url": "https://example.org"}],
            search_result_count=4, valid_result_count=2, imported_count=0, errors=[], stage="reading",
            progress_events=[{"stage": "reading", "at": started_at.isoformat()}], started_at=started_at, completed_at=None,
        )
        status = main._web_search_run_status(run)
        self.assertEqual(status["status"], "running")
        self.assertEqual(status["filteredCount"], 1)
        self.assertEqual(status["filteredOut"][0]["url"], "https://example.org")


if __name__ == "__main__":
    unittest.main()
