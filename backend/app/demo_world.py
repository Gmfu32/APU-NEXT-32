"""One linked demo world for APU NEXT: sample students, companies and everything they touch.

Every portal reads the same records, so the student, Career Centre and employer
pages all tell one story: 32 students and 6 companies from Kuala Lumpur, Riyadh,
Singapore, Dubai, Doha and Jakarta, with listings, live matches, applications,
Career Support bookings, peer mock interviews, internship reports, learning
resources and company approvals.

Rules this module keeps:
- Every record it writes has is_demo = True and an id that starts with "demo-world-",
  so remove() takes out demo records only and never touches real ones.
- Demo students and companies are real login accounts. They all share one password,
  read from DEMO_ACCOUNT_PASSWORD; nothing here stores or prints it.
- Demo emails use DEMO_EMAIL_DOMAIN, which cannot receive mail, and the n8n and SMTP
  helpers never email a demo account.
- Matches are not made up: the app's own matching works them out, so a listing that
  is published later matches demo students exactly like real ones.

Run it with scripts/seed_demo_world.py.
"""
from __future__ import annotations

import hashlib
import random
import secrets
import shutil
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from . import career_support
from .notifications import DEMO_EMAIL_DOMAIN
from .programmes import get_programme

PREFIX = "demo-world-"
PASSWORD_ENV = "DEMO_ACCOUNT_PASSWORD"
PASSWORD_ITERATIONS = 310_000  # the same as sign-up and sign-in in app.main
KL = ZoneInfo("Asia/Kuala_Lumpur")
UPLOAD_SUBFOLDER = "demo-world"

# The four programmes the app already searches and teaches for, plus Cyber Security
# and Accounting & Finance (FinTech), two APU degrees that are already in the catalogue.
SE, AI, CLOUD, DA, CYBER, FIN = (
    "software-engineering", "computer-science-intelligent-systems", "information-technology-cloud-computing",
    "data-analytics", "computer-science-cyber-security", "accounting-finance-fintech",
)
PROGRAMME_IDS = (SE, AI, CLOUD, DA, CYBER, FIN)
# The Learning Resources page tags resources with these programme names.
LEARNING_PROGRAMME = {SE: "Software Engineering", AI: "Artificial Intelligence", CLOUD: "Information Technology", DA: "Data Science/Analytics", CYBER: "Cyber Security", FIN: "Accounting & Finance (FinTech)"}

CITIES = {
    "Kuala Lumpur": "Malaysia", "Riyadh": "Saudi Arabia", "Singapore": "Singapore",
    "Dubai": "United Arab Emirates", "Doha": "Qatar", "Jakarta": "Indonesia",
}


CITY_ZONES = {"Kuala Lumpur": "Asia/Kuala_Lumpur", "Riyadh": "Asia/Riyadh", "Singapore": "Asia/Singapore", "Dubai": "Asia/Dubai", "Doha": "Asia/Qatar", "Jakarta": "Asia/Jakarta"}


def place(city: str) -> str:
    return city if city == "Singapore" else f"{city}, {CITIES[city]}"


@dataclass
class DemoStudent:
    key: str
    name: str
    country: str
    programme: str
    cities: list[str]
    skills: list[str]
    year: str = "Year 3"
    cgpa: str = "3.41"
    has_cv: bool = True
    open_to_matches: bool = True
    languages: list[str] = field(default_factory=lambda: ["English"])
    interests: list[str] = field(default_factory=list)


# 32 students. Home countries come only from the six demo cities' countries.
STUDENTS: list[DemoStudent] = [
    DemoStudent("aisyah", "Nurul Aisyah Kamarudin", "Malaysia", DA, ["Kuala Lumpur"], ["SQL", "Power BI", "Excel", "Python", "Statistics"], "Final year", "3.62", languages=["Malay", "English"]),
    DemoStudent("weijie", "Tan Wei Jie", "Malaysia", SE, ["Kuala Lumpur", "Singapore"], ["React", "TypeScript", "JavaScript", "Node.js", "Git"], "Final year", "3.48", languages=["English", "Mandarin", "Malay"]),
    DemoStudent("haziq", "Muhammad Haziq Rosli", "Malaysia", CLOUD, ["Kuala Lumpur"], ["AWS", "Linux", "Networking", "Docker"], "Year 3", "3.12", languages=["Malay", "English"]),
    DemoStudent("kavitha", "Kavitha Subramaniam", "Malaysia", FIN, ["Kuala Lumpur"], ["Excel", "Financial Analysis", "Auditing", "Power BI"], "Final year", "3.71", languages=["English", "Tamil", "Malay"]),
    DemoStudent("jiaxin", "Lee Jia Xin", "Malaysia", AI, ["Kuala Lumpur", "Singapore"], ["Python", "Machine Learning", "OpenCV", "PyTorch"], "Final year", "3.80", languages=["English", "Mandarin"]),
    DemoStudent("darren", "Darren Ong Kah Meng", "Malaysia", SE, ["Kuala Lumpur"], ["Java", "Spring Boot", "SQL", "Git"], "Year 3", "3.05", languages=["English", "Mandarin"]),
    DemoStudent("sitihajar", "Siti Hajar Ahmad Fauzi", "Malaysia", CYBER, ["Kuala Lumpur"], ["Linux", "Network Security", "Wireshark"], "Year 2", "3.33", languages=["Malay", "English"]),
    DemoStudent("arvind", "Arvind Raj Muniandy", "Malaysia", DA, ["Kuala Lumpur"], ["Python", "SQL", "Tableau"], "Year 3", "2.94", has_cv=False, languages=["English", "Tamil"]),
    DemoStudent("meiyee", "Chong Mei Yee", "Malaysia", FIN, ["Kuala Lumpur"], ["Accounting", "Bookkeeping"], "Year 2", "3.20", has_cv=False, languages=["English", "Cantonese"]),
    DemoStudent("amirul", "Amirul Hakim Zulkifli", "Malaysia", CLOUD, ["Kuala Lumpur"], ["Microsoft Azure", "Windows Server", "Networking", "Communication"], "Final year", "3.15", languages=["Malay", "English"]),
    DemoStudent("zhenhao", "Low Zhen Hao", "Malaysia", SE, ["Kuala Lumpur"], ["PHP", "Laravel", "MySQL"], "Year 2", "2.88", languages=["English", "Mandarin"]),
    DemoStudent("rizky", "Rizky Aditya Pratama", "Indonesia", SE, ["Jakarta", "Kuala Lumpur"], ["React", "JavaScript", "TypeScript", "Figma"], "Final year", "3.57", languages=["Indonesian", "English"]),
    DemoStudent("putri", "Putri Ayu Lestari", "Indonesia", DA, ["Jakarta"], ["Python", "SQL", "Statistics", "Airflow"], "Final year", "3.66", languages=["Indonesian", "English"]),
    DemoStudent("bagas", "Bagas Wicaksono", "Indonesia", CYBER, ["Jakarta"], ["Penetration Testing", "Python", "Linux", "Burp Suite"], "Final year", "3.29", languages=["Indonesian", "English", "Javanese"]),
    DemoStudent("nadia", "Nadia Kusumawardani", "Indonesia", FIN, ["Jakarta", "Kuala Lumpur"], ["Python", "SQL", "Excel", "Statistics"], "Year 3", "3.52", languages=["Indonesian", "English"]),
    DemoStudent("fajar", "Fajar Nugroho", "Indonesia", CLOUD, ["Jakarta"], ["Linux", "Bash"], "Year 2", "2.71", has_cv=False, languages=["Indonesian", "English"]),
    DemoStudent("dewi", "Dewi Anggraini Siregar", "Indonesia", AI, ["Jakarta", "Singapore"], ["Python", "NLP", "Machine Learning"], "Final year", "3.74", languages=["Indonesian", "English"]),
    DemoStudent("abdulrahman", "Abdulrahman Al-Otaibi", "Saudi Arabia", SE, ["Riyadh"], ["Java", "Spring Boot", "SQL", "Docker"], "Final year", "3.38", languages=["Arabic", "English"]),
    DemoStudent("reem", "Reem Al-Qahtani", "Saudi Arabia", FIN, ["Riyadh"], ["Excel", "Financial Analysis", "Power BI", "SQL"], "Final year", "3.69", languages=["Arabic", "English"]),
    DemoStudent("faisal", "Faisal Al-Harbi", "Saudi Arabia", CYBER, ["Riyadh", "Dubai"], ["Linux", "SIEM", "Network Security", "Splunk"], "Year 3", "3.24", languages=["Arabic", "English"]),
    DemoStudent("lama", "Lama Al-Dosari", "Saudi Arabia", DA, ["Riyadh"], ["Power BI", "SQL", "Excel"], "Year 3", "3.45", languages=["Arabic", "English"]),
    DemoStudent("omar", "Omar Al-Zahrani", "Saudi Arabia", AI, ["Riyadh"], ["Python", "Machine Learning"], "Year 2", "3.02", open_to_matches=False, languages=["Arabic", "English"]),
    DemoStudent("mariam", "Mariam Al-Mansoori", "United Arab Emirates", CLOUD, ["Dubai"], ["AWS", "Linux", "Networking", "Python"], "Final year", "3.58", languages=["Arabic", "English"]),
    DemoStudent("hamdan", "Hamdan Al-Ketbi", "United Arab Emirates", SE, ["Dubai"], ["C++", "Linux", "Git"], "Year 3", "3.10", languages=["Arabic", "English"]),
    DemoStudent("aaliyah", "Aaliyah Siddiqui", "United Arab Emirates", AI, ["Dubai"], ["Python", "LLM", "Prompt Engineering", "React"], "Final year", "3.77", languages=["English", "Urdu", "Arabic"]),
    DemoStudent("khalid", "Khalid Al-Shamsi", "United Arab Emirates", DA, ["Dubai", "Riyadh"], ["Excel", "Statistics"], "Year 2", "2.97", has_cv=False, languages=["Arabic", "English"]),
    DemoStudent("noora", "Noora Al-Kuwari", "Qatar", FIN, ["Doha"], ["Excel", "SQL", "Product Analytics"], "Year 3", "3.49", languages=["Arabic", "English"]),
    DemoStudent("tamim", "Tamim Al-Marri", "Qatar", CLOUD, ["Doha"], ["Networking", "Cisco", "Linux"], "Final year", "3.18", languages=["Arabic", "English"]),
    DemoStudent("hessa", "Hessa Al-Sulaiti", "Qatar", CYBER, ["Doha"], ["Threat Intelligence", "Python"], "Year 2", "3.36", has_cv=False, languages=["Arabic", "English"]),
    DemoStudent("priya", "Priya Nair", "Singapore", AI, ["Singapore"], ["Python", "Machine Learning", "OpenCV", "SQL"], "Final year", "3.83", languages=["English", "Malayalam"]),
    DemoStudent("marcus", "Marcus Goh Jun Wei", "Singapore", SE, ["Singapore"], ["Python", "Selenium", "Software Testing", "Java"], "Year 3", "3.27", languages=["English", "Mandarin"]),
    DemoStudent("syafiqah", "Nur Syafiqah Hamzah", "Singapore", DA, ["Singapore", "Kuala Lumpur"], ["Python", "SQL", "Power BI", "Statistics"], "Final year", "3.55", languages=["English", "Malay"]),
]

# (key, company name, city, employees, approval status, description, days since sign-up)
EMPLOYERS = [
    ("sentul", "Sentul Data Works Sdn Bhd", "Kuala Lumpur", 140, "Approved", "Data and AI consultancy for Malaysian retailers and banks.", 150),
    ("tampines", "Tampines Motion Robotics Pte Ltd", "Singapore", 60, "Approved", "Builds vision-guided robots for warehouses in Southeast Asia.", 120),
    ("najd", "Najd Ledger Technologies", "Riyadh", 220, "Approved", "Payments and treasury software for Saudi SMEs.", 96),
    ("creekside", "Creekside Cloud FZ-LLC", "Dubai", 85, "Approved", "Managed AWS and Azure hosting for companies across the Gulf.", 71),
    ("kenari", "Kenari Pay", "Jakarta", 310, "Approved", "Indonesian e-wallet and merchant payments platform.", 54),
    ("pearlcoast", "Pearl Coast Logistics WLL", "Doha", 40, "Pending", "Freight forwarding and customs software for Qatar's ports. Registered and waiting for approval.", 1),
]


@dataclass
class DemoListing:
    key: str
    title: str
    company: str  # employer key for employer listings, otherwise the company name
    city: str
    skills: list[str]
    programmes: list[str]
    status: str  # Approved, Pending Review or Rejected
    source: str  # employer, career_centre, careerjet or exa
    work_mode: str = "Hybrid"
    allowance: str = ""
    days_ago: int = 30
    summary: str = ""


LISTINGS: list[DemoListing] = [
    DemoListing("sentul-da", "Data Analyst Intern", "sentul", "Kuala Lumpur", ["SQL", "Power BI", "Excel"], [DA, FIN], "Approved", "employer", allowance="RM 1,400 a month", days_ago=60, summary="Build Power BI dashboards for retail clients and clean the SQL that feeds them."),
    DemoListing("sentul-ml", "Machine Learning Intern", "sentul", "Kuala Lumpur", ["Python", "Machine Learning", "SQL"], [AI, DA], "Approved", "employer", allowance="RM 1,600 a month", days_ago=44, summary="Help the data science team train and test demand-forecasting models."),
    DemoListing("sentul-ae", "Analytics Engineering Intern (dbt)", "sentul", "Kuala Lumpur", ["SQL", "Python", "dbt"], [DA], "Pending Review", "employer", allowance="RM 1,400 a month", days_ago=2, summary="Model warehouse tables in dbt and write tests for them."),
    DemoListing("tampines-cv", "Computer Vision Intern", "tampines", "Singapore", ["Python", "OpenCV", "Machine Learning"], [AI], "Approved", "employer", work_mode="On-site", allowance="SGD 1,200 a month", days_ago=50, summary="Label data and tune object detection for pick-and-place robots."),
    DemoListing("tampines-emb", "Embedded Software Intern", "tampines", "Singapore", ["C++", "Linux", "Git"], [SE, AI], "Approved", "employer", work_mode="On-site", allowance="SGD 1,100 a month", days_ago=33, summary="Write and test C++ drivers on the robots' Linux boards."),
    DemoListing("najd-fa", "Junior Financial Analyst Intern", "najd", "Riyadh", ["Excel", "Financial Analysis", "Power BI"], [FIN], "Approved", "employer", allowance="SAR 3,000 a month", days_ago=40, summary="Prepare monthly revenue reports and variance analysis for the finance team."),
    DemoListing("najd-be", "Backend Developer Intern", "najd", "Riyadh", ["Java", "Spring Boot", "SQL"], [SE], "Approved", "employer", allowance="SAR 3,500 a month", days_ago=28, summary="Build REST endpoints for the invoicing service in Spring Boot."),
    DemoListing("najd-soc", "Security Operations Intern", "najd", "Riyadh", ["Linux", "Network Security", "SIEM"], [CYBER], "Rejected", "employer", allowance="SAR 3,000 a month", days_ago=19, summary="Watch SIEM alerts with the SOC team. (Returned: the listing asked for a security clearance students cannot hold.)"),
    DemoListing("creek-cloud", "Cloud Support Intern", "creekside", "Dubai", ["AWS", "Linux", "Networking"], [CLOUD], "Approved", "employer", allowance="AED 3,000 a month", days_ago=36, summary="Answer customer tickets about EC2, VPCs and backups with the support engineers."),
    DemoListing("creek-devops", "DevOps Intern", "creekside", "Dubai", ["Docker", "Kubernetes", "CI/CD"], [CLOUD, SE], "Pending Review", "employer", allowance="AED 3,200 a month", days_ago=3, summary="Move build pipelines to GitHub Actions and containerise internal tools."),
    DemoListing("kenari-fe", "Frontend Developer Intern", "kenari", "Jakarta", ["React", "TypeScript", "JavaScript"], [SE], "Approved", "employer", allowance="IDR 4,500,000 a month", days_ago=25, summary="Build merchant dashboard screens in React and TypeScript."),
    DemoListing("kenari-fraud", "Fraud Analytics Intern", "kenari", "Jakarta", ["Python", "SQL", "Statistics"], [DA, FIN], "Approved", "employer", allowance="IDR 4,500,000 a month", days_ago=21, summary="Look for patterns in failed and disputed payments and report them weekly."),
    DemoListing("kenari-pentest", "Penetration Testing Intern", "kenari", "Jakarta", ["Penetration Testing", "Python", "Linux"], [CYBER], "Approved", "employer", allowance="IDR 4,000,000 a month", days_ago=15, summary="Test the mobile app's APIs with the red team before each release."),
    DemoListing("apu-helpdesk", "IT Helpdesk Intern, APU Technology Services", "Asia Pacific University", "Kuala Lumpur", ["Networking", "Windows Server", "Communication"], [CLOUD, CYBER], "Approved", "career_centre", work_mode="On-site", allowance="RM 900 a month", days_ago=80, summary="Support staff and students with network, account and lab machine issues."),
    DemoListing("apu-nlp", "Graduate Research Assistant (NLP)", "APU Centre for Data Science", "Kuala Lumpur", ["Python", "Machine Learning", "NLP"], [AI], "Approved", "career_centre", allowance="RM 1,200 a month", days_ago=65, summary="Prepare Malay and English text datasets for a sentiment research project."),
    DemoListing("cj-bi", "Business Intelligence Intern", "Halcyon Retail Group", "Kuala Lumpur", ["Power BI", "SQL"], [DA], "Approved", "careerjet", days_ago=12, summary="Retail group's BI team is looking for an intern to maintain sales dashboards."),
    DemoListing("cj-qa", "QA Automation Intern", "Kallang Software Studio", "Singapore", ["Selenium", "Python", "Software Testing"], [SE], "Approved", "careerjet", days_ago=9, summary="Write Selenium tests for a booking web app."),
    DemoListing("cj-audit", "Audit Associate Intern", "Hartwell & Rahim Chartered Accountants", "Kuala Lumpur", ["Auditing", "Excel"], [FIN], "Pending Review", "careerjet", work_mode="On-site", days_ago=4, summary="Join statutory audit fieldwork for SME clients during peak season."),
    DemoListing("cj-net", "Network Engineer Intern", "Telnova Communications", "Doha", ["Networking", "Cisco", "Linux"], [CLOUD], "Rejected", "careerjet", work_mode="On-site", days_ago=11, summary="The posting turned out to be a full-time role for graduates with two years' experience."),
    DemoListing("exa-aiprod", "AI Product Intern", "Sahara Mind Labs", "Dubai", ["Python", "LLM", "Prompt Engineering"], [AI], "Approved", "exa", days_ago=8, summary="Test and document LLM features for an Arabic customer-service assistant."),
    DemoListing("exa-cti", "Cyber Threat Intelligence Intern", "Ironvale Security", "Singapore", ["Threat Intelligence", "Python", "Network Security"], [CYBER], "Pending Review", "exa", days_ago=2, summary="Collect and summarise threat reports for the regional SOC."),
    DemoListing("exa-de", "Data Engineering Intern", "Cikarang Freight Tech", "Jakarta", ["Python", "SQL", "Airflow"], [DA, SE], "Approved", "exa", days_ago=6, summary="Build Airflow jobs that load shipment events into the warehouse."),
    DemoListing("exa-fin", "FinTech Product Analyst Intern", "Al Dafna Digital Bank", "Doha", ["SQL", "Excel", "Product Analytics"], [FIN], "Pending Review", "exa", days_ago=1, summary="Track onboarding funnels for the bank's new mobile app."),
]

# (student key, listing key, status, days ago, shares CV)
APPLICATIONS = [
    ("aisyah", "sentul-da", "Shortlisted", 41, True), ("syafiqah", "sentul-da", "Under Review", 12, True),
    ("lama", "sentul-da", "Submitted", 5, True), ("reem", "sentul-da", "Rejected", 30, True),
    ("jiaxin", "sentul-ml", "Interview", 22, True), ("priya", "sentul-ml", "Under Review", 9, True),
    ("putri", "sentul-ml", "Submitted", 3, False),
    ("jiaxin", "tampines-cv", "Placed", 38, True), ("priya", "tampines-cv", "Interview", 14, True),
    ("hamdan", "tampines-emb", "Submitted", 7, True),
    ("reem", "najd-fa", "Placed", 33, True), ("kavitha", "najd-fa", "Shortlisted", 20, True),
    ("abdulrahman", "najd-be", "Interview", 16, True), ("darren", "najd-be", "Under Review", 10, True),
    ("mariam", "creek-cloud", "Placed", 27, True), ("haziq", "creek-cloud", "Shortlisted", 13, True), ("tamim", "creek-cloud", "Rejected", 24, True),
    ("rizky", "kenari-fe", "Interview", 18, True), ("weijie", "kenari-fe", "Submitted", 6, True),
    ("putri", "kenari-fraud", "Shortlisted", 15, True), ("nadia", "kenari-fraud", "Submitted", 4, True),
    ("bagas", "kenari-pentest", "Under Review", 8, True),
    ("amirul", "apu-helpdesk", "Placed", 60, True),
    ("dewi", "apu-nlp", "Shortlisted", 30, True),
    ("syafiqah", "cj-bi", "External Application Started", 7, False), ("aisyah", "cj-bi", "External Application Started", 10, False),
    ("marcus", "cj-qa", "External Application Started", 5, False),
    ("aaliyah", "exa-aiprod", "External Application Started", 4, False),
    ("putri", "exa-de", "External Application Started", 2, False),
]

# Students who answered a strong match: (student key, listing key, response)
MATCH_RESPONSES = [
    ("aisyah", "sentul-da", "interested"), ("jiaxin", "tampines-cv", "interested"), ("priya", "sentul-ml", "interested"),
    ("rizky", "kenari-fe", "interested"), ("weijie", "kenari-fe", "passed"), ("syafiqah", "sentul-ml", "passed"),
    ("mariam", "creek-cloud", "interested"), ("reem", "najd-fa", "interested"), ("lama", "kenari-fraud", "passed"),
]

INTERVIEW_TYPES = career_support.INTERVIEW_TYPES

# Staff Career Support bookings: (student, kind, status, days offset of the session, extra)
# A negative offset is in the past; None means no time yet (queued).
STAFF_BOOKINGS: list[tuple[str, str, str, int | None, dict[str, Any]]] = [
    ("aisyah", "cv_review", "completed", -34, {"feedback": "Strong structure. Move the Power BI project above coursework and add the number of users who used your dashboard."}),
    ("jiaxin", "mock_interview", "completed", -25, {"interviewType": "Technical", "purpose": "upcoming_interview", "company": "Tampines Motion Robotics Pte Ltd", "role": "Computer Vision Intern", "feedback": "Clear answers on CNNs. Practise explaining your model's errors in plain words before the panel."}),
    ("reem", "mock_interview", "completed", -36, {"interviewType": "Behavioural", "purpose": "upcoming_interview", "company": "Najd Ledger Technologies", "role": "Junior Financial Analyst Intern", "feedback": "Good STAR stories. Shorten the opening answer to under a minute."}),
    ("kavitha", "cv_review", "completed", -18, {"feedback": "Add your ACCA papers in progress and cut the secondary school section."}),
    ("rizky", "mock_interview", "completed", -20, {"interviewType": "Technical", "purpose": "upcoming_interview", "company": "Kenari Pay", "role": "Frontend Developer Intern", "feedback": "You knew React well. Talk through state management choices out loud next time."}),
    ("haziq", "cv_review", "completed", -9, {"feedback": "List the AWS services you used in each project, not just 'cloud'."}),
    ("mariam", "cv_review", "completed", -40, {"feedback": "Ready to send. Consider adding your AWS Cloud Practitioner date."}),
    ("abdulrahman", "mock_interview", "accepted", 2, {"interviewType": "Technical", "purpose": "upcoming_interview", "company": "Najd Ledger Technologies", "role": "Backend Developer Intern"}),
    ("priya", "mock_interview", "accepted", 3, {"interviewType": "Case", "purpose": "upcoming_interview", "company": "Tampines Motion Robotics Pte Ltd", "role": "Computer Vision Intern"}),
    ("putri", "cv_review", "accepted", 1, {}),
    ("syafiqah", "cv_review", "pending", 4, {}),
    ("darren", "mock_interview", "pending", 5, {"interviewType": "Behavioural", "purpose": "practice"}),
    ("bagas", "mock_interview", "rescheduled", 6, {"interviewType": "Technical", "purpose": "upcoming_interview", "company": "Kenari Pay", "role": "Penetration Testing Intern"}),
    ("weijie", "cv_review", "pending", 7, {}),
    ("tamim", "cv_review", "queued", None, {"availability": "Weekday mornings before 11am, Doha time"}),
    ("nadia", "mock_interview", "queued", None, {"interviewType": "Situational", "purpose": "practice", "availability": "Tuesday and Thursday afternoons"}),
    ("faisal", "mock_interview", "queued", None, {"interviewType": "Technical", "purpose": "practice", "availability": "Any evening after 6pm"}),
    ("lama", "cv_review", "cancelled", -6, {"note": "I found a clash with my final exam."}),
    ("marcus", "mock_interview", "cancelled", -3, {"interviewType": "Technical", "purpose": "practice", "note": "Moving to next week instead."}),
    ("amirul", "cv_review", "rejected", -12, {"note": "Please upload your CV first, the file on your profile is empty."}),
    ("dewi", "mock_interview", "completed", -11, {"interviewType": "Behavioural", "purpose": "upcoming_interview", "company": "APU Centre for Data Science", "role": "Graduate Research Assistant (NLP)", "feedback": "Calm and specific. Bring one question for the panel about the dataset licence."}),
]

# Peer mock interviews between demo students: (requester, recipient, status, days offset, interview type, note)
PEER_BOOKINGS = [
    ("weijie", "rizky", "completed", -15, "Technical", "Can we do React questions and one take-home review?"),
    ("rizky", "weijie", "accepted", 3, "Technical", "Return match! TypeScript generics please."),
    ("lama", "aisyah", "pending", 4, "Behavioural", "I have a Sentul Data Works interview soon, could you play the hiring manager?"),
    ("hamdan", "darren", "rescheduled", 5, "Technical", "Data structures warm-up before my Tampines Motion application."),
    ("nadia", "putri", "completed", -8, "Case", "Fraud case practice, 30 minutes."),
    ("bagas", "sitihajar", "cancelled", -2, "Technical", "Web security questions."),
    ("noora", "reem", "pending", 6, "Behavioural", "Finance interview practice, Arabic or English is fine."),
    ("khalid", "lama", "rejected", -4, "Situational", "Any time this week?"),
]

# Internship reports for placed students: (student, phase, report status, {requirement: file status}, reviewer comment)
REPORTS = [
    ("jiaxin", "part1", "Approved", {"part1-cover": "Approved", "cv": "Approved", "cover-letter": "Approved", "project-log": "Approved", "logbooks-1-8": "Approved"}, "All Part 1 evidence approved."),
    ("jiaxin", "part2", "Submitted", {"part2-cover": "Submitted", "placement-report": "Submitted", "logbooks-9-16": "Draft"}, ""),
    ("reem", "part1", "Submitted", {"part1-cover": "Approved", "cv": "Approved", "cover-letter": "Submitted", "logbooks-1-8": "Submitted"}, ""),
    ("mariam", "part1", "Changes Requested", {"part1-cover": "Approved", "cv": "Approved", "project-log": "Changes Requested", "logbooks-1-8": "Submitted"}, "Week 3 and 4 logbooks are missing your supervisor's signature."),
    ("amirul", "part1", "Approved", {"part1-cover": "Approved", "cv": "Approved", "cover-letter": "Approved", "project-log": "Approved", "logbooks-1-8": "Approved"}, "Approved. Well kept logbooks."),
    ("amirul", "part2", "Changes Requested", {"part2-cover": "Approved", "placement-report": "Changes Requested", "clearance": "Submitted", "logbooks-9-16": "Approved", "attendance": "Approved"}, "The placement report is about 1,600 words. Expand the reflection section towards 3,000."),
    ("dewi", "part1", "Draft", {"part1-cover": "Draft", "cv": "Draft"}, ""),
]

FILE_NAMES = {
    "part1-cover": "Part 1 Cover.pdf", "cv": "Approved CV.pdf", "cover-letter": "Cover Letter.pdf", "project-log": "Project Log Sheet.pdf",
    "logbooks-1-8": "Logbooks Weeks 1-8.pdf", "part2-cover": "Part 2 Cover.pdf", "placement-report": "Industrial Placement Report.pdf",
    "clearance": "Report Clearance Form.pdf", "logbooks-9-16": "Logbooks Weeks 9-16.pdf", "attendance": "Attendance Record.pdf",
    "assessment": "Supervisor Assessment.pdf", "mentor-visit": "Mentor Visit Report.pdf",
}

# (title, category, programme ids, cities, status, extra fields)
RESOURCES: list[tuple[str, str, list[str], list[str], str, dict[str, Any]]] = [
    ("Explaining a data project in an interview, in five minutes", "videos", [DA, AI], ["Kuala Lumpur", "Singapore"], "Published", {"sourceName": "APU Career Centre", "skills": ["Communication", "Data Analysis"]}),
    ("What a recruiter looks at in your GitHub profile", "videos", [SE], ["Kuala Lumpur", "Dubai"], "Published", {"sourceName": "APU Career Centre", "skills": ["Git"]}),
    ("Cloud support roles: a day in the life", "videos", [CLOUD], ["Dubai", "Doha"], "Draft", {"sourceName": "APU Career Centre"}),
    ("How a SOC analyst spends the first hour of a shift", "videos", [CYBER], ["Kuala Lumpur", "Jakarta", "Doha"], "Published", {"sourceName": "APU Career Centre", "skills": ["SIEM", "Network Security"]}),
    ("Saudi Vision 2030 and the demand for fintech graduates", "news", [FIN, DA], ["Riyadh"], "Published", {"sourceName": "APU Career Centre newsletter", "skills": ["FinTech"]}),
    ("Singapore tightens internship pass rules for 2027", "news", [SE, AI, DA], ["Singapore"], "Published", {"sourceName": "APU Career Centre newsletter"}),
    ("Indonesia's e-wallets are hiring analysts again", "news", [FIN, DA], ["Jakarta"], "Published", {"sourceName": "APU Career Centre newsletter", "skills": ["SQL", "FinTech"]}),
    ("Qatar's digital agenda and student training places", "news", [CLOUD, CYBER, SE], ["Doha"], "Published", {"sourceName": "APU Career Centre newsletter"}),
    ("Dubai's cloud region expansion and what it means for interns", "news", [CLOUD], ["Dubai"], "Pending Review", {"sourceName": "APU Career Centre newsletter"}),
    ("APU Industry Talk: breaking into data analytics", "events", [DA, AI], ["Kuala Lumpur"], "Published", {"eventType": "apu_in_person", "eventCity": "Kuala Lumpur", "venueType": "auditorium", "room": "Auditorium 3, Level 3", "days": 9, "startTime": "14:00", "endTime": "16:00", "organizer": "APU Career Centre"}),
    ("Cloud study jam: AWS foundations", "events", [CLOUD], ["Kuala Lumpur"], "Published", {"eventType": "apu_in_person", "eventCity": "Kuala Lumpur", "venueType": "computer_lab", "room": "Tech Lab 4-02", "days": 16, "startTime": "10:00", "endTime": "13:00", "organizer": "APU Cloud Club"}),
    ("Riyadh fintech meetup for students", "events", [FIN, SE], ["Riyadh"], "Published", {"eventType": "city_in_person", "eventCity": "Riyadh", "venueName": "King Fahd Road innovation hub", "address": "King Fahd Road, Riyadh", "days": 21, "startTime": "18:00", "endTime": "20:30", "organizer": "Riyadh Fintech Community"}),
    ("Jakarta fintech careers evening", "events", [FIN, DA], ["Jakarta"], "Published", {"eventType": "city_in_person", "eventCity": "Jakarta", "venueName": "Coworking space in SCBD", "address": "Sudirman Central Business District, Jakarta", "days": 12, "startTime": "18:30", "endTime": "20:30", "organizer": "Jakarta Fintech Students Network"}),
    ("Doha capture-the-flag night for students", "events", [CYBER], ["Doha"], "Published", {"eventType": "city_in_person", "eventCity": "Doha", "venueName": "Education City student hub", "address": "Education City, Al Rayyan, Doha", "days": 19, "startTime": "17:00", "endTime": "21:00", "organizer": "Doha Security Meetup"}),
    ("Live online: preparing for technical interviews", "events", [SE, AI, CYBER], ["Kuala Lumpur", "Singapore", "Dubai", "Riyadh", "Doha", "Jakarta"], "Published", {"eventType": "online_live", "onlineUrl": "https://example.com/apu-next-demo/technical-interviews", "days": 5, "startTime": "20:00", "endTime": "21:00", "organizer": "APU Career Centre"}),
    ("Self-paced: SQL for analysts", "events", [DA, FIN], ["Kuala Lumpur", "Singapore", "Riyadh", "Dubai", "Doha", "Jakarta"], "Published", {"eventType": "online_self_paced", "onlineUrl": "https://example.com/apu-next-demo/sql-course", "evergreen": True, "organizer": "APU Career Centre"}),
    ("One-page CV template for computing internships", "guides", [SE, AI, CLOUD, DA, CYBER], ["Kuala Lumpur", "Singapore", "Riyadh", "Dubai", "Doha", "Jakarta"], "Published", {"focus": "cv", "evergreen": True, "sourceName": "APU Career Centre"}),
    ("STAR method worksheet with three worked answers", "guides", list(PROGRAMME_IDS), ["Kuala Lumpur", "Singapore", "Riyadh", "Dubai", "Doha", "Jakarta"], "Published", {"focus": "interview", "evergreen": True, "sourceName": "APU Career Centre"}),
    ("Writing a cover letter for Gulf employers", "guides", [FIN, SE], ["Riyadh", "Dubai", "Doha"], "Hidden", {"focus": "cv", "sourceName": "APU Career Centre"}),
    ("Skills employers in Kuala Lumpur ask for in 2027", "skills", [SE, DA, CLOUD], ["Kuala Lumpur"], "Published", {"sourceName": "APU Career Centre", "skills": ["SQL", "Python", "Cloud Computing"]}),
    ("Linux command line basics for security interns", "skills", [CYBER, CLOUD], ["Kuala Lumpur", "Dubai", "Jakarta"], "Published", {"sourceName": "APU Career Centre", "skills": ["Linux", "Bash"]}),
    ("Excel and SQL skills audit firms test for", "skills", [FIN], ["Kuala Lumpur", "Riyadh", "Doha"], "Published", {"sourceName": "APU Career Centre", "skills": ["Excel", "SQL", "Auditing"]}),
]

RESOURCE_TEXT = {
    "videos": "A short talk recorded by the Career Centre, with the main points listed underneath.",
    "news": "What changed, who it affects and what to do about it, in a two-minute read.",
    "events": "Bring your student ID. Seats are limited, so register early.",
    "guides": "A worked example you can copy and adapt, with notes on what recruiters look for.",
    "skills": "The skills that came up most in recent internship adverts, with free ways to learn each one.",
}

# Community posts: (author key, title, body, days ago, likes, [(reply author key, body)])
POSTS = [
    ("jiaxin", "Got the Tampines Motion Robotics placement!", "Thank you to the Career Centre for the mock interview last month. Happy to share what they asked for the computer vision role.", 30, 14, [("priya", "Congrats! Did they ask about deployment or only models?"), ("jiaxin", "Mostly models, plus one question on running inference on a Jetson board.")]),
    ("lama", "Anyone else applying to Sentul Data Works?", "Their data analyst intern listing looks good. Looking for someone to practise interviews with this week.", 6, 3, [("aisyah", "I am shortlisted there, happy to do a mock with you.")]),
    ("bagas", "Free Burp Suite labs that helped me", "Collected a list of beginner web security labs. Ask me for the list if you are in Cyber Security.", 12, 7, []),
    ("noora", "Internship pass questions for Doha", "Has anyone done an internship in Qatar while studying at APU? What did the paperwork look like?", 3, 1, [("tamim", "My cousin did one, the company handled most of it. I will ask him for details.")]),
]

MESSAGES = [
    ("lama", "aisyah", "Hi Aisyah, thanks for offering the mock interview! Does Thursday work?", 5),
    ("aisyah", "lama", "Thursday 4pm works. I'll send the request from Career Support.", 5),
    ("priya", "jiaxin", "Could you share how you prepared for the Tampines Motion technical round?", 13),
]


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_password(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ITERATIONS).hex()


def student_id(key: str) -> str:
    return f"{PREFIX}student-{key}"


def employer_id(key: str) -> str:
    return f"{PREFIX}employer-{key}"


def listing_id(key: str) -> str:
    return f"{PREFIX}opp-{key}"


# Login names for students whose family name comes first, or who go by another name.
EMAIL_NAMES = {
    "weijie": "weijie.tan", "jiaxin": "jiaxin.lee", "zhenhao": "zhenhao.low", "meiyee": "meiyee.chong",
    "darren": "darren.ong", "marcus": "marcus.goh", "haziq": "haziq.rosli", "syafiqah": "syafiqah.hamzah",
    "aisyah": "aisyah.kamarudin", "sitihajar": "sitihajar.fauzi", "amirul": "amirul.hakim", "arvind": "arvind.raj",
}


def student_email(student: DemoStudent) -> str:
    if student.key in EMAIL_NAMES:
        return f"{EMAIL_NAMES[student.key]}@{DEMO_EMAIL_DOMAIN}"
    first, *rest = student.name.lower().replace("-", "").split()
    return f"{first}.{rest[-1] if rest else 'student'}@{DEMO_EMAIL_DOMAIN}"


def employer_email(key: str) -> str:
    return f"careers.{key}@{DEMO_EMAIL_DOMAIN}"


def initials(name: str) -> str:
    return "".join(part[0] for part in name.split()[:2]).upper()


def _pdf_bytes(title: str, lines: list[str]) -> bytes:
    """A small, valid one-page PDF with text on it, so CVs and report files open."""
    def escape(text: str) -> str:
        return text.encode("latin-1", "replace").decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    text_lines = [f"BT /F1 16 Tf 56 780 Td ({escape(title)}) Tj ET"]
    for index, line in enumerate(lines):
        text_lines.append(f"BT /F1 11 Tf 56 {748 - index * 18} Td ({escape(line)}) Tj ET")
    stream = "\n".join(text_lines).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)



# One short bio per student, in their own voice.
BIOS = {
    "aisyah": "Final-year Data Analytics student who likes turning messy sales sheets into dashboards people actually open.",
    "weijie": "Frontend person at heart. Built the booking page for my church's youth camp and have been hooked on React since.",
    "haziq": "Started with fixing my family's home network, now studying cloud. Working towards AWS Solutions Architect Associate.",
    "kavitha": "Accounting and Finance student, part-time tutor for Form 5 accounts. Interested in audit and financial reporting.",
    "jiaxin": "Intelligent Systems student. My FYP detects ripeness in durian photos, which started as a joke with my housemates.",
    "darren": "Backend developer in training. Java and Spring Boot mostly, some SQL tuning for a friend's e-commerce side project.",
    "sitihajar": "Second year in Cyber Security. Member of the APU FSEC-SS club and slowly getting through TryHackMe paths.",
    "arvind": "Data Analytics student who prefers Tableau over Excel any day. Looking for a placement in Klang Valley.",
    "meiyee": "Accounting student, second year. Helping out with bookkeeping at my parents' hardware shop on weekends.",
    "amirul": "Cloud Computing student, did a short attachment at the APU helpdesk and enjoyed the troubleshooting side.",
    "zhenhao": "I build small PHP and Laravel sites for local businesses. Want to learn more modern frameworks during internship.",
    "rizky": "From Jakarta, studying Software Engineering in KL. I design in Figma first, then build it in React.",
    "putri": "Data Analytics, final year. Wrote Airflow jobs for a campus research group and like data pipelines more than charts.",
    "bagas": "Cyber Security student, CTF player on weekends. Most interested in web application testing.",
    "nadia": "FinTech student who ended up loving Python. Curious about fraud and risk analytics in digital payments.",
    "fajar": "Second year in IT. Comfortable on the Linux command line, still learning networking and cloud.",
    "dewi": "Intelligent Systems student working on Indonesian and Malay text classification for my final year project.",
    "abdulrahman": "Software Engineering student from Riyadh. Built a Spring Boot API for a university club's event sign-ups.",
    "reem": "Finance student, Riyadh. I like budgeting models and explaining numbers to people who hate numbers.",
    "faisal": "Interested in SOC work. Set up Splunk at home to watch my own router logs, which was more interesting than expected.",
    "lama": "Data Analytics student who enjoys Power BI and wants to work in retail or banking analytics.",
    "omar": "Second year in Intelligent Systems. Taking a break from internship applications this semester to focus on modules.",
    "mariam": "Cloud Computing, final year. AWS Cloud Practitioner certified and helping run the APU Cloud Club.",
    "hamdan": "Software Engineering student who enjoys low-level work. C++ and embedded Linux are my favourite modules.",
    "aaliyah": "Grew up in Dubai. Building small LLM tools for study groups and interested in AI products.",
    "khalid": "Second year Data Analytics student. Strong in statistics, still building up my technical skills.",
    "noora": "FinTech student from Doha, interested in digital banking and product analytics.",
    "tamim": "Networking is my thing. Cisco labs, home lab, and lots of patience with cables.",
    "hessa": "Cyber Security student from Doha, reading a lot about threat intelligence and OSINT.",
    "priya": "Intelligent Systems student from Singapore. Computer vision projects and a lot of late nights with OpenCV.",
    "marcus": "I break things for a living, or I want to. QA automation with Selenium and Python.",
    "syafiqah": "Data Analytics student from Singapore studying in KL. Power BI, SQL and the occasional Python script.",
}

PROJECT_IDEAS = {
    SE: ("Campus parking finder", "Web app that shows free parking bays at APU from a shared sheet."),
    AI: ("Plant disease classifier", "Image classifier for chilli leaf diseases trained on a small labelled set."),
    CLOUD: ("Serverless timetable bot", "Telegram bot on AWS Lambda that sends each student their next class."),
    DA: ("Food delivery prices dashboard", "Dashboard comparing delivery fees across Kuala Lumpur districts."),
    CYBER: ("Home lab SOC", "A small lab with a firewall, a vulnerable VM and log collection."),
    FIN: ("SME cash flow model", "Spreadsheet model forecasting 12 months of cash flow for a family business."),
}


def _profile(student: DemoStudent, sid: str, rng: random.Random, today: date) -> dict[str, Any]:
    programme = get_programme(student.programme) or {}
    project_title, project_summary = PROJECT_IDEAS[student.programme]
    start = today + timedelta(days=rng.choice([20, 34, 48, 62, 90]))
    end = start + timedelta(weeks=16)
    final_year = student.year == "Final year"
    work = []
    if final_year and rng.random() < 0.6:
        work.append({"id": f"{sid}-work-1", "role": rng.choice(["Part-time tutor", "Student assistant", "Freelance developer", "Retail assistant"]), "organization": rng.choice(["APU Library", "Tuition centre", "Self-employed", "Family business"]), "period": "2025 - 2026", "summary": "Worked part-time alongside studies.", "employmentType": "Part-time", "location": student.cities[0]})
    return {
        "name": student.name, "studentId": sid, "email": student_email(student), "degree": programme.get("name", ""), "programmeId": student.programme,
        "major": "", "yearOfStudy": student.year, "graduationStatus": "Expected 2027" if final_year else "Expected 2028", "cgpa": student.cgpa,
        "bio": BIOS.get(student.key, ""),
        "skills": student.skills, "careerInterests": student.interests, "languages": student.languages, "homeCountry": student.country,
        "preferredIndustries": [], "preferredLocations": student.cities,
        "internshipAvailability": f"From {start.strftime('%d %b %Y')}", "internshipStartDate": start.isoformat(), "internshipEndDate": end.isoformat(),
        "openToMatches": student.open_to_matches,
        "cvFileName": f"{student.name.replace(' ', '_')}_CV.pdf" if student.has_cv else None,
        "cvUpdatedDate": (today - timedelta(days=rng.randint(3, 60))).isoformat() if student.has_cv else None,
        "projects": [{"id": f"{sid}-project-1", "title": project_title, "role": "Developer", "techStack": student.skills[:3], "summary": project_summary}],
        "certifications": [],
        "education": [{"id": f"{sid}-edu-1", "institution": "Asia Pacific University of Technology & Innovation", "qualification": programme.get("name", ""), "period": "2024 - 2027" if final_year else "2025 - 2028", "grade": f"CGPA {student.cgpa}", "location": "Kuala Lumpur", "currentlyStudying": True}],
        "workExperience": work,
        "demoAccount": True,
    }


def _listing_data(listing: DemoListing, employer_names: dict[str, str], today: date, rng: random.Random) -> tuple[str, dict[str, Any]]:
    oid = listing_id(listing.key)
    programme_names = [get_programme(pid)["name"] for pid in listing.programmes]
    company = employer_names.get(listing.company, listing.company)
    start = today + timedelta(days=rng.choice([30, 45, 60, 75]))
    end = start + timedelta(weeks=16 if listing.source != "career_centre" else 24)
    deadline = today + timedelta(days=rng.randint(10, 45))
    data: dict[str, Any] = {
        "id": oid, "title": listing.title, "company": company, "logoKey": "", "industry": "", "location": place(listing.city),
        "workMode": listing.work_mode, "roleType": "Internship", "degreeTarget": programme_names[0], "experienceLevel": "Student placement",
        "duration": f"{(end - start).days // 7} weeks", "allowance": listing.allowance or "Not stated", "deadline": deadline.isoformat(),
        "matchScore": 0, "matchExplanation": "", "skills": listing.skills, "summary": listing.summary,
        "responsibilities": [], "requirements": [f"Placement dates: {start.isoformat()} to {end.isoformat()}", f"Eligible programmes: {', '.join(programme_names)}"],
        "isDemoListing": True, "approvalStatus": listing.status, "postedByEmployer": listing.source == "employer",
        "eligibleMajors": programme_names, "internshipStartDate": start.isoformat(), "internshipEndDate": end.isoformat(),
        "applicationMode": "internal",
    }
    imported_at = (utc_now() - timedelta(days=listing.days_ago)).isoformat()
    demo_url = f"https://example.com/apu-next-demo/jobs/{listing.key}"
    if listing.source == "employer":
        data["sourceLabel"] = f"Employer listing · {employer_id(listing.company)}"
    elif listing.source == "career_centre":
        data["sourceLabel"] = "Career Centre listing"
    elif listing.source == "careerjet":
        data.update({
            "sourceType": "careerjet", "sourceLabel": "Careerjet import", "sourceUrl": demo_url, "applicationUrl": demo_url, "applicationMode": "external",
            "careerjetListingId": f"{PREFIX}{listing.key}", "careerjetFingerprint": hashlib.sha256(demo_url.encode()).hexdigest(), "careerjetOriginalUrl": demo_url,
            "careerjetDate": imported_at[:10], "careerjetSite": "example.com", "careerjetSearchProgrammeId": listing.programmes[0],
            "importedAt": imported_at, "lastCheckedAt": imported_at, "reviewStatus": listing.status, "reviewReason": listing.summary if listing.status == "Rejected" else "",
            "availabilityStatus": "Found in Careerjet search", "availabilityCheckMessage": "",
        })
    else:
        data.update({
            "sourceType": "web_search", "sourceLabel": "Exa import", "webSearchProvider": "exa", "sourceUrl": demo_url, "webSearchSourceUrl": demo_url,
            "webSearchSourceDomain": "example.com", "applicationUrl": demo_url, "applicationMode": "external", "importedAt": imported_at,
            "reviewStatus": listing.status, "reviewReason": "", "possibleDuplicate": False, "linkUnverified": False, "mayNotBeInternship": False,
            "isInternshipPosting": True, "confidence": rng.choice([0.78, 0.84, 0.91]),
        })
    if listing.status == "Approved":
        data["publishedAt"] = (utc_now() - timedelta(days=max(listing.days_ago - 1, 0))).isoformat()
    return oid, data


def _kl_to_utc(day: date, at: time) -> datetime:
    return datetime.combine(day, at).replace(tzinfo=KL).astimezone(timezone.utc).replace(tzinfo=None)


def _write_file(folder: Path, name: str, title: str, lines: list[str]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(_pdf_bytes(title, lines))
    return path


def demo_upload_folder(upload_dir: Path) -> Path:
    return Path(upload_dir) / UPLOAD_SUBFOLDER


def remove(db: Session, models: Any, upload_dir: Path) -> dict[str, int]:
    """Delete every demo record (this module's and the older seed scripts'), and only those.

    Also removes records that point at a demo account or a demo listing, such as a
    match the app worked out between a real student and a demo listing, because they
    would point at nothing afterwards. A real booking on a demo time slot goes back
    to the queue instead of being deleted.
    """
    m = models
    counts: dict[str, int] = {}

    def is_demo(model: Any):
        return or_(model.is_demo.is_(True), model.id.like("demo-%"))

    account_ids = set(db.scalars(select(m.Account.id).where(is_demo(m.Account))).all())
    student_ids = account_ids | set(db.scalars(select(m.Student.id).where(is_demo(m.Student))).all())
    opportunity_ids = set(db.scalars(select(m.OpportunityRecord.id).where(is_demo(m.OpportunityRecord))).all())
    slot_ids = set(db.scalars(select(m.CareerSupportSlot.id).where(is_demo(m.CareerSupportSlot))).all())
    report_ids = set(db.scalars(select(m.InternshipReport.id).where(or_(is_demo(m.InternshipReport), m.InternshipReport.student_id.in_(student_ids)))).all())

    def delete(name: str, rows: list[Any]) -> None:
        for row in rows:
            db.delete(row)
        counts[name] = counts.get(name, 0) + len(rows)

    # Real bookings on a demo slot go back to the Career Centre queue.
    for booking in db.scalars(select(m.CareerSupportBooking).where(m.CareerSupportBooking.slot_id.in_(slot_ids), m.CareerSupportBooking.is_demo.is_(False))).all():
        if booking.requester_id in student_ids or booking.recipient_id in student_ids:
            continue
        booking.status, booking.slot_id, booking.scheduled_at = "queued", None, None
        booking.data = {**(booking.data or {}), "awaiting": "staff"}
        booking.history = [*(booking.history or []), career_support.history_entry("queued", "APU NEXT", "The sample time slot was removed, so the request is back in the queue")]

    delete("matches", db.scalars(select(m.Match).where(or_(is_demo(m.Match), m.Match.student_id.in_(student_ids), m.Match.opportunity_id.in_(opportunity_ids)))).all())
    delete("applications", db.scalars(select(m.StudentApplication).where(or_(is_demo(m.StudentApplication), m.StudentApplication.student_id.in_(student_ids), m.StudentApplication.opportunity_id.in_(opportunity_ids)))).all())
    delete("bookings", db.scalars(select(m.CareerSupportBooking).where(or_(is_demo(m.CareerSupportBooking), m.CareerSupportBooking.requester_id.in_(student_ids), m.CareerSupportBooking.recipient_id.in_(student_ids)))).all())
    delete("slots", db.scalars(select(m.CareerSupportSlot).where(m.CareerSupportSlot.id.in_(slot_ids))).all())
    report_files = db.scalars(select(m.InternshipReportFile).where(or_(is_demo(m.InternshipReportFile), m.InternshipReportFile.report_id.in_(report_ids)))).all()
    upload_root = Path(upload_dir).resolve()
    for item in report_files:
        _unlink_inside(item.file_path, upload_root)
    delete("report files", report_files)
    delete("internship reports", db.scalars(select(m.InternshipReport).where(m.InternshipReport.id.in_(report_ids))).all())
    delete("approval history", db.scalars(select(m.ApprovalEvent).where(or_(is_demo(m.ApprovalEvent), m.ApprovalEvent.opportunity_id.in_(opportunity_ids), m.ApprovalEvent.actor.in_(student_ids)))).all())
    delete("community posts", db.scalars(select(m.CommunityPost).where(or_(is_demo(m.CommunityPost), m.CommunityPost.author_id.in_(student_ids)))).all())
    delete("community messages", db.scalars(select(m.CommunityMessage).where(or_(is_demo(m.CommunityMessage), m.CommunityMessage.sender_id.in_(student_ids), m.CommunityMessage.recipient_id.in_(student_ids)))).all())
    delete("learning resources", db.scalars(select(m.LearningResource).where(is_demo(m.LearningResource))).all())
    delete("listings", db.scalars(select(m.OpportunityRecord).where(m.OpportunityRecord.id.in_(opportunity_ids))).all())
    students = db.scalars(select(m.Student).where(m.Student.id.in_(student_ids))).all()
    for item in students:
        _unlink_inside(item.cv_file_path, upload_root)
    delete("student profiles", students)
    delete("accounts", db.scalars(select(m.Account).where(m.Account.id.in_(account_ids))).all())
    db.commit()
    folder = demo_upload_folder(upload_root)
    if folder.is_dir() and folder.resolve().parent == upload_root:
        shutil.rmtree(folder)
    return {name: count for name, count in counts.items() if count}


def _unlink_inside(path_text: str | None, root: Path) -> None:
    """Delete a demo account's uploaded file, but only if it sits inside the upload folder."""
    if not path_text:
        return
    path = Path(path_text).resolve()
    if root in path.parents and path.is_file():
        path.unlink()


@dataclass
class SeedResult:
    students: list[dict[str, Any]]
    employers: list[dict[str, Any]]
    counts: dict[str, int]
    notes: list[str]


def seed(db: Session, models: Any, password: str, upload_dir: Path, recompute: Any, peer_request_for: str | None = None, now: datetime | None = None) -> SeedResult:
    """Replace any demo records with a fresh demo world and return what was made.

    `models` is app.main (for the model classes), and `recompute` is app.main.recompute,
    the app's own matching. Passed in so this module does not import app.main.
    """
    if len(password or "") < 8:
        raise ValueError(f"Set {PASSWORD_ENV} in backend/.env to a password of at least 8 characters.")
    m = models
    remove(db, m, upload_dir)
    now = now or utc_now()
    today = now.date()
    rng = random.Random(2701)
    notes: list[str] = []
    counts: dict[str, int] = {}
    upload_folder = demo_upload_folder(upload_dir)

    def count(name: str, amount: int = 1) -> None:
        counts[name] = counts.get(name, 0) + amount

    def ago(days: float, hour: int | None = None) -> datetime:
        moment = now - timedelta(days=days)
        return moment.replace(hour=hour, minute=rng.choice([0, 10, 25, 40, 55])) if hour is not None else moment

    def new_account(account_id: str, name: str, email: str, role: str, created: datetime, **extra: Any) -> Any:
        salt = secrets.token_bytes(16)
        account = m.Account(id=account_id, name=name, email=email, role=role, password_salt=salt.hex(), password_hash=hash_password(password, salt), created_at=created, is_demo=True, **extra)
        db.add(account)
        return account

    staff = db.scalar(select(m.Account).where(m.Account.role == "admin", m.Account.is_demo.is_(False)).order_by(m.Account.created_at))
    staff_id = staff.id if staff else "career-centre"
    staff_name = staff.name if staff else "Career Centre"
    if not staff:
        notes.append("No Career Centre staff account exists yet, so no Career Support time slots were added. Create one, then seed again.")

    # Companies.
    employer_names: dict[str, str] = {}
    employers_out = []
    for key, name, city, size, status, description, days in EMPLOYERS:
        employer_names[key] = name
        contact = {"sentul": "Farah Idris", "tampines": "Jonathan Lim", "najd": "Sultan Al-Mutairi", "creekside": "Rania Haddad", "kenari": "Andi Saputra", "pearlcoast": "Yousef Al-Emadi"}[key]
        new_account(employer_id(key), name, employer_email(key), "employer", ago(days, 10), approval_status=status,
                    employer_profile={"companyName": name, "employerCount": size, "location": city, "website": f"https://example.com/apu-next-demo/{key}", "description": description, "contactName": contact})
        employers_out.append({"id": employer_id(key), "name": name, "email": employer_email(key), "city": city, "status": status, "listings": []})
        count("companies")

    # Students, with a CV file for most of them.
    students_out = []
    for index, student in enumerate(STUDENTS):
        sid = student_id(student.key)
        created = ago(rng.uniform(20, 175), rng.randint(8, 22))
        new_account(sid, student.name, student_email(student), "student", created)
        profile = _profile(student, sid, rng, today)
        record = m.Student(id=sid, data=profile, is_demo=True, updated_at=created + timedelta(days=rng.uniform(0, 15)))
        if student.has_cv:
            programme = get_programme(student.programme) or {}
            path = _write_file(upload_folder / "cv", f"{student.key}.pdf", student.name, [
                f"{programme.get('name', '')}, Asia Pacific University (expected {'2027' if student.year == 'Final year' else '2028'})",
                f"Email: {student_email(student)}   Home country: {student.country}",
                f"Skills: {', '.join(student.skills)}", f"Languages: {', '.join(student.languages)}",
                f"Project: {PROJECT_IDEAS[student.programme][0]} - {PROJECT_IDEAS[student.programme][1]}",
                "Sample CV made for the APU NEXT demo.",
            ])
            record.cv_file_name, record.cv_file_path = profile["cvFileName"], str(path)
        db.add(record)
        students_out.append({"id": sid, "key": student.key, "name": student.name, "email": student_email(student), "programme": profile["degree"], "country": student.country, "cities": student.cities})
        count("students")
    db.flush()

    # Listings and their approval history.
    for listing in LISTINGS:
        oid, data = _listing_data(listing, employer_names, today, rng)
        created = ago(listing.days_ago, rng.randint(9, 17))
        db.add(m.OpportunityRecord(id=oid, status=listing.status, data=data, created_at=created, is_demo=True))
        actor = employer_id(listing.company) if listing.source == "employer" else staff_id
        first = {"employer": "submitted_by_employer", "career_centre": "published_by_career_centre", "careerjet": "imported_from_careerjet", "exa": "imported_from_web_search"}[listing.source]
        db.add(m.ApprovalEvent(id=f"{oid}:first", opportunity_id=oid, action=first, actor=actor, created_at=created, is_demo=True))
        if listing.source != "career_centre" and listing.status in ("Approved", "Rejected"):
            word = "approved" if listing.status == "Approved" else "rejected"
            action = {"employer": f"employer_listing_{word}", "careerjet": f"careerjet_{word}", "exa": f"web_search_{word}"}[listing.source]
            db.add(m.ApprovalEvent(id=f"{oid}:decision", opportunity_id=oid, action=action, actor=staff_id, created_at=created + timedelta(hours=rng.randint(3, 40)), is_demo=True))
        if listing.source == "employer":
            next(item for item in employers_out if item["id"] == employer_id(listing.company))["listings"].append({"title": listing.title, "status": listing.status})
        count("listings")
    db.flush()

    # Matches: the app's own matching, exactly as when a student opens their matches.
    for student in STUDENTS:
        recompute(db, student_id(student.key))
    db.flush()
    for student_key, listing_key, response in MATCH_RESPONSES:
        row = db.get(m.Match, f"{student_id(student_key)}:{listing_id(listing_key)}")
        if row and row.score >= 80:
            row.response = response
    strong = {}
    for row in db.scalars(select(m.Match).where(m.Match.student_id.like(f"{PREFIX}%"), m.Match.score >= 80)).all():
        row.is_demo = True
        strong[row.student_id] = strong.get(row.student_id, 0) + 1
    count("strong matches", sum(strong.values()))
    for item in students_out:
        item["matches"] = strong.get(item["id"], 0)

    # Applications.
    for student_key, listing_key, status, days, shares_cv in APPLICATIONS:
        external = status == "External Application Started"
        db.add(m.StudentApplication(
            id=f"{PREFIX}app-{student_key}-{listing_key}", student_id=student_id(student_key), opportunity_id=listing_id(listing_key), status=status,
            note="External application website opened from APU NEXT; completion is not confirmed." if external else rng.choice(["", "I am available from the start date listed.", "My CV is attached from my profile."]),
            cv_share_consent=bool(shares_cv and not external), applied_at=ago(days, rng.randint(8, 23)), is_demo=True,
        ))
        count("applications")

    # Career Support: staff time slots for the next 8 weekdays, then bookings on them.
    slots_by_day: dict[int, list[Any]] = {}
    if staff:
        day, weekdays = today + timedelta(days=1), 0
        pattern = [(time(10, 0), "cv_review", "In person", "Career Centre, Level 3, Room 3-07", 1, 30),
                   (time(11, 30), "mock_interview", "In person", "Career Centre, Level 3, Interview Room B", 1, 45),
                   (time(15, 0), "both", "Online", "Microsoft Teams (link sent after confirmation)", 2, 45)]
        while weekdays < 8:
            if day.weekday() < 5:
                weekdays += 1
                for at, service, mode, location, capacity, minutes in pattern:
                    slot = m.CareerSupportSlot(id=f"{PREFIX}slot-{day.isoformat()}-{at.strftime('%H%M')}", staff_id=staff.id, service=service, starts_at=_kl_to_utc(day, at),
                                               duration_minutes=minutes, mode=mode, location=location, capacity=capacity, status="open", created_at=ago(10), is_demo=True)
                    db.add(slot)
                    slots_by_day.setdefault((day - today).days, []).append(slot)
                    count("time slots")
            day += timedelta(days=1)
        db.flush()

    taken: dict[str, int] = {}

    def slot_for(offset: int, kind: str) -> Any:
        for days in sorted(slots_by_day, key=lambda value: (abs(value - offset), value)):
            for slot in slots_by_day[days]:
                if career_support.slot_matches_service(slot.service, kind) and taken.get(slot.id, 0) < slot.capacity:
                    taken[slot.id] = taken.get(slot.id, 0) + 1
                    return slot
        return None

    profiles = {item["key"]: item for item in students_out}
    demo_students = {student.key: student for student in STUDENTS}

    def requester_summary(key: str) -> dict[str, Any]:
        item = profiles[key]
        return {"id": item["id"], "name": item["name"], "email": item["email"], "programme": item["programme"], "location": item["cities"][0], "initials": initials(item["name"])}

    def details_for(kind: str, extra: dict[str, Any]) -> dict[str, Any]:
        purpose = extra.get("purpose", "practice")
        return {"purpose": purpose, "company": extra.get("company", ""), "role": extra.get("role", ""), "interviewDate": "",
                "interviewType": extra.get("interviewType", "") if kind == "mock_interview" else "", "focus": extra.get("focus", ""),
                "notes": extra.get("notesText", ""), "shareCv": kind == "cv_review" or rng.random() < 0.5}

    for index, (key, kind, status, offset, extra) in enumerate(STAFF_BOOKINGS, start=1):
        student = demo_students[key]
        if kind == "cv_review" and not student.has_cv:
            continue
        created = ago(abs(offset or 0) + rng.randint(3, 9), rng.randint(8, 21)) if (offset or 0) < 0 else ago(rng.randint(1, 6), rng.randint(8, 21))
        details = details_for(kind, extra)
        slot = slot_for(offset, kind) if offset is not None and offset > 0 and status in ("pending", "accepted", "rescheduled") else None
        if offset is None:
            when = None
        elif slot is not None:
            when = slot.starts_at
        else:
            when = _kl_to_utc(today + timedelta(days=offset), time(rng.choice([10, 11, 14, 15]), rng.choice([0, 30])))
        name = student.name
        history = [career_support.history_entry("queued" if status == "queued" else "pending", name, "", created, None if status == "queued" else when)]
        awaiting = "staff"
        if status in ("accepted", "completed"):
            history.append(career_support.history_entry("accepted", staff_name, "", created + timedelta(hours=rng.randint(2, 30)), when))
        if status == "completed":
            history.append(career_support.history_entry("completed", staff_name, "", (when or created) + timedelta(hours=1)))
        if status == "rescheduled":
            history.append(career_support.history_entry("rescheduled", staff_name, "That slot clashes with a careers fair. Would this time work?", created + timedelta(hours=5), when))
            awaiting = "requester"
        if status in ("cancelled", "rejected"):
            history.append(career_support.history_entry(status, name if status == "cancelled" else staff_name, extra.get("note", ""), created + timedelta(hours=rng.randint(4, 48))))
        if status in ("accepted", "completed", "cancelled", "rejected"):
            awaiting = ""
        data = {"details": details, "requester": requester_summary(key), "awaiting": awaiting, "availability": extra.get("availability", ""),
                "cvFileName": f"{student.name.replace(' ', '_')}_CV.pdf" if student.has_cv and details["shareCv"] else None,
                "feedback": extra.get("feedback", "")}
        if slot is None and when is not None:
            data.update({"durationMinutes": 30 if kind == "cv_review" else 45, "mode": "In person", "location": "Career Centre, Level 3"})
        db.add(m.CareerSupportBooking(
            id=f"{PREFIX}booking-{index}", kind=kind, provider="staff", requester_id=student_id(key), recipient_id=None,
            staff_id=staff.id if staff and status not in ("queued",) else None, slot_id=slot.id if slot else None,
            scheduled_at=when, status=status, data=data, history=history, created_at=created, updated_at=created + timedelta(hours=1), is_demo=True,
        ))
        count("Career Support bookings")

    for index, (requester, recipient, status, offset, interview_type, note) in enumerate(PEER_BOOKINGS, start=1):
        created = ago(abs(offset) + rng.randint(2, 6) if offset < 0 else rng.randint(1, 4), rng.randint(9, 22))
        when = _kl_to_utc(today + timedelta(days=offset), time(rng.choice([16, 17, 20]), 0))
        requester_name, recipient_name = demo_students[requester].name, demo_students[recipient].name
        history = [career_support.history_entry("pending", requester_name, "", created, when)]
        awaiting = "recipient"
        if status in ("accepted", "completed"):
            history.append(career_support.history_entry("accepted", recipient_name, "", created + timedelta(hours=6), when))
            awaiting = ""
        if status == "completed":
            history.append(career_support.history_entry("completed", recipient_name, "", when + timedelta(minutes=45)))
        if status == "rescheduled":
            history.append(career_support.history_entry("rescheduled", recipient_name, "I have a lab that evening, could we do the next day?", created + timedelta(hours=8), when))
            awaiting = "requester"
        if status in ("cancelled", "rejected"):
            history.append(career_support.history_entry(status, requester_name if status == "cancelled" else recipient_name, "", created + timedelta(hours=10)))
            awaiting = ""
        details = {"purpose": "practice", "company": "", "role": "", "interviewDate": "", "interviewType": interview_type, "focus": "", "notes": note, "shareCv": False}
        db.add(m.CareerSupportBooking(
            id=f"{PREFIX}peer-{index}", kind="mock_interview", provider="peer", requester_id=student_id(requester), recipient_id=student_id(recipient),
            scheduled_at=when, status=status, data={"details": details, "requester": requester_summary(requester), "awaiting": awaiting, "durationMinutes": 45, "availability": "", "cvFileName": None},
            history=history, created_at=created, updated_at=created + timedelta(hours=6), is_demo=True,
        ))
        count("peer mock interviews")

    if peer_request_for:
        real = db.scalar(select(m.Account).where(m.Account.email == peer_request_for.strip().lower(), m.Account.role == "student", m.Account.is_demo.is_(False)))
        if not real:
            notes.append(f"No real student account uses {peer_request_for}, so no peer request was sent to it.")
        else:
            when = _kl_to_utc(today + timedelta(days=3), time(16, 0))
            details = {"purpose": "upcoming_interview", "company": "Najd Ledger Technologies", "role": "Backend Developer Intern", "interviewDate": "", "interviewType": "Technical", "focus": "Java and SQL questions", "notes": "Could you ask me two coding questions and one system design warm-up?", "shareCv": False}
            db.add(m.CareerSupportBooking(
                id=f"{PREFIX}peer-for-you", kind="mock_interview", provider="peer", requester_id=student_id("abdulrahman"), recipient_id=real.id, scheduled_at=when, status="pending",
                data={"details": details, "requester": requester_summary("abdulrahman"), "awaiting": "recipient", "durationMinutes": 45, "availability": "", "cvFileName": None},
                history=[career_support.history_entry("pending", demo_students["abdulrahman"].name, "", now, when)], created_at=now, updated_at=now, is_demo=True,
            ))
            notes.append(f"Sent a demo peer mock interview request to {real.email}; it shows in that student's My Requests, Received tab.")

    # Internship reports, with small PDF files that open.
    for index, (key, phase, status, files, comment) in enumerate(REPORTS, start=1):
        rid = f"{PREFIX}report-{key}-{phase}"
        created = ago(rng.randint(15, 40))
        submitted = created + timedelta(days=rng.randint(2, 8)) if status != "Draft" else None
        reviewed = submitted + timedelta(days=rng.randint(1, 5)) if submitted and status in ("Approved", "Changes Requested") else None
        db.add(m.InternshipReport(id=rid, student_id=student_id(key), phase=phase, status=status, note="", reviewer_comment=comment,
                                  created_at=created, updated_at=reviewed or submitted or created, submitted_at=submitted, reviewed_at=reviewed, is_demo=True))
        for requirement, file_status in files.items():
            name = FILE_NAMES[requirement]
            path = _write_file(upload_folder / "reports", f"{key}-{phase}-{requirement}.pdf", name.removesuffix(".pdf"), [demo_students[key].name, f"{phase.replace('part', 'Part ')} internship evidence", "Sample document made for the APU NEXT demo."])
            db.add(m.InternshipReportFile(id=f"{rid}-{requirement}", report_id=rid, requirement_id=requirement, file_name=name, file_path=str(path), status=file_status,
                                          reviewer_comment=comment if file_status == "Changes Requested" else "", uploaded_at=created + timedelta(days=1), is_demo=True))
            count("report files")
        count("internship reports")

    # Learning resources.
    for index, (title, category, programmes, cities, status, extra) in enumerate(RESOURCES, start=1):
        data: dict[str, Any] = {
            "title": title, "category": category, "description": extra.get("description", RESOURCE_TEXT.get(category, "")), "sourceDescription": "",
            "sourceName": extra.get("sourceName", "APU Career Centre"), "sourceUrl": "", "imageUrl": "", "imageAlt": "",
            "programmes": list(dict.fromkeys(LEARNING_PROGRAMME[pid] for pid in programmes)), "locations": cities, "skills": extra.get("skills", []),
            "eventType": extra.get("eventType", ""), "eventCity": extra.get("eventCity", ""), "venueType": extra.get("venueType", ""),
            "eventDate": (today + timedelta(days=extra["days"])).isoformat() if "days" in extra else "", "eventEndDate": "",
            "startTime": extra.get("startTime", ""), "endTime": extra.get("endTime", ""), "timezone": CITY_ZONES.get(extra.get("eventCity") or "Kuala Lumpur", "Asia/Kuala_Lumpur"),
            "venueName": extra.get("venueName", ""), "building": "", "room": extra.get("room", ""), "address": extra.get("address", ""),
            "onlineUrl": extra.get("onlineUrl", ""), "organizer": extra.get("organizer", ""), "registrationUrl": "", "evergreen": bool(extra.get("evergreen")),
            "focus": extra.get("focus", "skills" if category == "skills" else ""),
        }
        created = ago(rng.randint(2, 90), rng.randint(9, 18))
        db.add(m.LearningResource(id=f"{PREFIX}resource-{index}", status=status, data=data, created_by=staff_id, created_at=created, updated_at=created + timedelta(hours=2), is_demo=True))
        count("learning resources")

    # Community posts and messages between demo students.
    for index, (author, title, body, days, likes, replies) in enumerate(POSTS, start=1):
        created = ago(days, rng.randint(9, 22))
        db.add(m.CommunityPost(id=f"{PREFIX}post-{index}", author_id=student_id(author), title=title, body=body, likes=likes, created_at=created, is_demo=True,
                               replies=[{"id": f"{PREFIX}reply-{index}-{n}", "author": demo_students[who].name, "role": "Student", "body": text, "createdAt": (created + timedelta(hours=3 * n)).isoformat()} for n, (who, text) in enumerate(replies, start=1)]))
        count("community posts")
    for index, (sender, recipient, body, days) in enumerate(MESSAGES, start=1):
        sent = ago(days, 20) + timedelta(minutes=index * 7)
        db.add(m.CommunityMessage(id=f"{PREFIX}message-{index}", sender_id=student_id(sender), recipient_id=student_id(recipient), body=body, read_at=sent + timedelta(hours=1), created_at=sent, is_demo=True))
        count("messages")

    db.commit()
    return SeedResult(students=students_out, employers=employers_out, counts=counts, notes=notes)


def accounts_markdown(result: SeedResult, generated_at: datetime | None = None) -> str:
    """The list of demo logins, for DEMO_ACCOUNTS.md. It never includes the password."""
    when = (generated_at or datetime.now(KL)).strftime("%d %b %Y, %H:%M")
    lines = [
        "# APU NEXT demo accounts", "",
        f"Made by `python scripts/seed_demo_world.py` on {when}. Running it again replaces every demo record and this file.",
        f"Every account below signs in with the shared demo password, the `{PASSWORD_ENV}` value in `backend/.env`. It is not written here.",
        f"Addresses on `{DEMO_EMAIL_DOMAIN}` cannot receive mail, and APU NEXT never emails them.", "",
        f"## Students ({len(result.students)})", "",
        "| Name | Login email | Programme | Home country | Preferred cities | Strong matches |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in sorted(result.students, key=lambda row: row["name"]):
        lines.append(f"| {item['name']} | {item['email']} | {item['programme']} | {item['country']} | {', '.join(item['cities'])} | {item.get('matches', 0)} |")
    lines += ["", f"## Companies ({len(result.employers)})", "",
              "| Company | Login email | City | Status | Listings |", "| --- | --- | --- | --- | --- |"]
    for item in result.employers:
        listings = "; ".join(f"{row['title']} ({row['status']})" for row in item["listings"]) or "None yet"
        status = item["status"] + (" (cannot sign in until approved)" if item["status"] != "Approved" else "")
        lines.append(f"| {item['name']} | {item['email']} | {item['city']} | {status} | {listings} |")
    return "\n".join(lines) + "\n"


def accounts_table(result: SeedResult) -> str:
    """A plain-text version of the same list for the terminal."""
    rows = [("Role", "Name", "Login email", "Programme / city", "Details")]
    for item in sorted(result.students, key=lambda row: row["name"]):
        rows.append(("Student", item["name"], item["email"], f"{item['programme'].replace('BSc (Hons) in ', '').replace('BA (Hons) in ', '')}, {item['cities'][0]}", f"{item['country']}, {item.get('matches', 0)} strong match(es)"))
    for item in result.employers:
        listings = ", ".join(f"{row['title']} ({row['status']})" for row in item["listings"]) or "no listings yet"
        rows.append(("Company", item["name"], item["email"], item["city"], f"{item['status']}: {listings}"))
    widths = [max(len(row[col]) for row in rows[:]) if col < 4 else 0 for col in range(5)]
    out = []
    for number, row in enumerate(rows):
        out.append("  ".join(value.ljust(widths[col]) if col < 4 else value for col, value in enumerate(row)))
        if number == 0:
            out.append("  ".join("-" * widths[col] if col < 4 else "-------" for col in range(5)))
    return "\n".join(out)
