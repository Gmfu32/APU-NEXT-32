import unittest

from app.main import parse_resume_profile


class ResumeProfileExtractionTests(unittest.TestCase):
    def parse(self, text: str) -> dict:
        return parse_resume_profile(text, "student-1", "Student Name", "")

    def test_explicit_dates_and_labeled_fields_map_to_their_sections(self) -> None:
        profile = self.parse(
            """Internship placement period: 1 December 2026 – 28 February 2027
EDUCATION
Qualification: Bachelor of Software Engineering
Programme / Major: Software Engineering
Institution: Asia Pacific University
Location: Kuala Lumpur
Start date: 15 September 2024
End date: 30 June 2027
Currently studying: Yes
Description: Current undergraduate programme.
WORK EXPERIENCE
Job Title: Software Engineer Intern
Company: Acme Technologies
Employment Type: Internship
Location: Kuala Lumpur
Work Arrangement: Hybrid
Start Date: 1 December 2024
End Date: Present
Description: Built internal tools.
"""
        )

        education = profile["education"][0]
        experience = profile["workExperience"][0]
        self.assertEqual(profile["internshipStartDate"], "2026-12-01")
        self.assertEqual(profile["internshipEndDate"], "2027-02-28")
        self.assertEqual(profile["internshipPlacementPeriod"], "")
        self.assertEqual(education["institution"], "Asia Pacific University")
        self.assertEqual(education["qualification"], "Bachelor of Software Engineering")
        self.assertEqual(education["programme"], "Software Engineering")
        self.assertEqual(education["location"], "Kuala Lumpur")
        self.assertEqual(education["startDate"], "2024-09-15")
        self.assertEqual(education["endDate"], "2027-06-30")
        self.assertTrue(education["currentlyStudying"])
        self.assertEqual(experience["role"], "Software Engineer Intern")
        self.assertEqual(experience["organization"], "Acme Technologies")
        self.assertEqual(experience["employmentType"], "Internship")
        self.assertEqual(experience["location"], "Kuala Lumpur")
        self.assertEqual(experience["workArrangement"], "Hybrid")
        self.assertEqual(experience["startDate"], "2024-12-01")
        self.assertEqual(experience["endDate"], "")
        self.assertTrue(experience["currentlyWorking"])
        self.assertEqual(experience["summary"], "Built internal tools.")

    def test_month_only_placement_range_does_not_invent_days(self) -> None:
        profile = self.parse(
            """Internship placement: December 2026 – February 2027
EDUCATION
Bachelor of Computing
Asia Pacific University
"""
        )

        self.assertEqual(profile["internshipStartDate"], "")
        self.assertEqual(profile["internshipEndDate"], "")
        self.assertEqual(profile["internshipPlacementPeriod"], "December 2026 – February 2027")
        self.assertEqual(profile["education"][0]["location"], "")
        self.assertEqual(profile["education"][0]["startDate"], "")
        self.assertEqual(profile["education"][0]["endDate"], "")

    def test_missing_placement_dates_remain_empty_and_work_details_are_not_guessed(self) -> None:
        profile = self.parse(
            """EDUCATION
Bachelor of Computing
Asia Pacific University
WORK EXPERIENCE
Software Engineer Internship
Acme
2022 – 2023
Built a remote collaboration tool in Kuala Lumpur.
"""
        )

        self.assertEqual(profile["internshipStartDate"], "")
        self.assertEqual(profile["internshipEndDate"], "")
        self.assertEqual(profile["internshipPlacementPeriod"], "")
        experience = profile["workExperience"][0]
        self.assertEqual(experience["location"], "")
        self.assertEqual(experience["workArrangement"], "")
        self.assertEqual(experience["employmentType"], "")
        self.assertEqual(experience["startDate"], "")
        self.assertEqual(experience["endDate"], "")


if __name__ == "__main__":
    unittest.main()
