"""Add (or remove) made-up records so the Career Centre dashboard has something to show.

Run from the backend folder:

    python scripts/seed_dashboard_demo.py           # demo students, companies, listings, resources and bookings
    python scripts/seed_dashboard_demo.py --remove  # take every dashboard demo record out again

Every record uses an id that starts with "demo-dash-" and is flagged is_demo, so
--remove never touches real data and the app can tell sample records from real
ones. Names are invented. Demo students get a random password nobody knows.
"""
import argparse
import hashlib
import random
import secrets
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import or_, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.main import (  # noqa: E402
    Account, Base, CareerSupportBooking, LearningResource, Match, OpportunityRecord,
    Student, StudentApplication, engine,
)
from app.programmes import PROGRAMMES  # noqa: E402

PREFIX = "demo-dash-"
STUDENTS = [
    ("Aisha Rahman", "Malaysia"), ("Daniel Wong", "Malaysia"), ("Nur Iman Zakaria", "Malaysia"),
    ("Kavitha Raj", "Malaysia"), ("Haziq Omar", "Malaysia"), ("Lim Jia Hui", "Malaysia"),
    ("Yonas Tesfay", "Eritrea"), ("Selam Berhe", "Eritrea"), ("Faisal Al-Harbi", "Saudi Arabia"),
    ("Reem Al-Qahtani", "Saudi Arabia"), ("Omar Haddad", "Jordan"), ("Mariam Farouk", "Egypt"),
    ("Rizky Pratama", "Indonesia"), ("Putri Lestari", "Indonesia"), ("Chen Wei", "China"),
    ("Zhang Min", "China"), ("Ravi Kumar", "India"), ("Ananya Iyer", "India"),
    ("Tanvir Ahmed", "Bangladesh"), ("Nimal Perera", "Sri Lanka"), ("Amina Bello", "Nigeria"),
    ("Grace Wanjiru", "Kenya"), ("Hamza Yusuf", "Sudan"), ("Ali Rezaei", "Iran"),
    ("Mohammed Al-Nasser", "Yemen"), ("Sara Ahmadi", "Pakistan"), ("Thandiwe Moyo", "Zimbabwe"),
    ("Kenji Sato", "Japan"), ("Minh Anh Nguyen", "Vietnam"), ("Bilal Khan", "Pakistan"),
]
SKILLS = ["Python", "SQL", "React", "Power BI", "Java", "TypeScript", "Excel", "Cloud", "Machine Learning", "Communication"]
COMPANIES = [
    ("Maybank", "Kuala Lumpur", "Approved"), ("Grab", "Kuala Lumpur", "Approved"),
    ("Petronas Digital", "Kuala Lumpur", "Approved"), ("Shopee", "Petaling Jaya", "Approved"),
    ("Axiata", "Kuala Lumpur", "Pending"), ("Boost Credit", "Cyberjaya", "Pending"),
]
LISTINGS = [
    ("Data Analyst Intern", "Maybank", "Kuala Lumpur, Malaysia", "Employer"),
    ("Backend Engineering Intern", "Grab", "Kuala Lumpur, Malaysia", "Employer"),
    ("Cloud Support Intern", "Petronas Digital", "Kuala Lumpur, Malaysia", "Employer"),
    ("Frontend Developer Intern", "Shopee", "Petaling Jaya, Malaysia", "Employer"),
    ("Cyber Security Intern", "Axiata", "Kuala Lumpur, Malaysia", "Employer"),
    ("Machine Learning Intern", "Aerodyne Group", "Cyberjaya, Malaysia", "Exa"),
    ("Business Intelligence Intern", "DKSH Malaysia", "Petaling Jaya, Malaysia", "Exa"),
    ("Software Engineer Intern", "Agoda", "Singapore", "Exa"),
    ("Data Engineering Intern", "Carsome", "Kuala Lumpur, Malaysia", "Exa"),
    ("Finance Technology Intern", "Ryt Bank", "Kuala Lumpur, Malaysia", "Exa"),
    ("IT Support Intern", "Intel Malaysia", "Penang, Malaysia", "CareerJet"),
    ("QA Automation Intern", "Experian", "Kuala Lumpur, Malaysia", "CareerJet"),
    ("HR Analytics Intern", "Nestle Malaysia", "Shah Alam, Malaysia", "CareerJet"),
    ("DevOps Intern", "Hilti Asia IT", "Kuala Lumpur, Malaysia", "CareerJet"),
    ("Accounting Intern", "Deloitte", "Kuala Lumpur, Malaysia", "CareerJet"),
    ("AI Research Intern", "Lazada", "Singapore", "CareerJet"),
    ("Network Engineering Intern", "TM One", "Cyberjaya, Malaysia", "Career Centre"),
    ("Graduate Data Scientist", "Allianz", "Kuala Lumpur, Malaysia", "Career Centre"),
]
RESOURCES = [
    ("Python for data analysis in 20 minutes", "videos"), ("How to answer behavioural questions", "videos"),
    ("Reading a job description like a recruiter", "videos"), ("Malaysia's digital economy outlook", "news"),
    ("Tech hiring trends in Southeast Asia", "news"), ("What fintech banks look for in graduates", "news"),
    ("APU Career Fair talk: breaking into data", "events"), ("Google Cloud study jam", "events"),
    ("AWS community day Kuala Lumpur", "events"), ("One-page CV template for internships", "guides"),
    ("STAR method worksheet", "guides"), ("SQL interview practice set", "skills"), ("Git and GitHub basics", "skills"),
]
RESOURCE_CITIES = ["Kuala Lumpur", "Singapore", "Riyadh", "Dubai"]


def stamp(days_ago: float) -> datetime:
    return datetime.utcnow() - timedelta(days=days_ago)


def password() -> tuple[str, str]:
    salt = secrets.token_bytes(16)
    return salt.hex(), hashlib.pbkdf2_hmac("sha256", secrets.token_bytes(32), salt, 1000).hex()


def remove(db: Session) -> None:
    for model in (Match, StudentApplication, CareerSupportBooking, LearningResource, OpportunityRecord, Student, Account):
        for row in db.scalars(select(model).where(model.id.like(f"{PREFIX}%"))).all():
            db.delete(row)
    # Matches the app worked out between a real student and a demo listing go too.
    for row in db.scalars(select(Match).where(or_(Match.opportunity_id.like(f"{PREFIX}%"), Match.student_id.like(f"{PREFIX}%")))).all():
        db.delete(row)
    db.commit()
    print("Removed the dashboard demo records.")


def seed(db: Session) -> None:
    if db.get(Account, f"{PREFIX}student-1"):
        print("Dashboard demo records are already there. Run with --remove first to start again.")
        return
    rng = random.Random(2412)
    student_ids = []
    for index, (name, country) in enumerate(STUDENTS, start=1):
        sid = f"{PREFIX}student-{index}"
        programme = PROGRAMMES[index % len(PROGRAMMES)]
        salt, hashed = password()
        created = stamp(rng.uniform(2, 170))
        db.add(Account(is_demo=True, id=sid, name=name, email=f"student{index}@apu-next.demo", role="student", password_salt=salt, password_hash=hashed, created_at=created))
        db.add(Student(is_demo=True, id=sid, data={
            "name": name, "studentId": sid, "email": f"student{index}@apu-next.demo", "degree": programme["name"], "programmeId": programme["id"],
            "major": "", "yearOfStudy": rng.choice(["Year 2", "Year 3", "Final year"]), "homeCountry": country,
            "preferredLocations": [rng.choice(["Kuala Lumpur", "Petaling Jaya", "Cyberjaya", "Remote"])],
            "skills": rng.sample(SKILLS, 4), "openToMatches": True, "cvFileName": "CV.pdf" if index % 3 else None, "demoAccount": True,
        }))
        student_ids.append(sid)

    for index, (company, city, status) in enumerate(COMPANIES, start=1):
        salt, hashed = password()
        db.add(Account(is_demo=True, id=f"{PREFIX}employer-{index}", name=company, email=f"employer{index}@apu-next.demo", role="employer", password_salt=salt, password_hash=hashed,
                       employer_profile={"companyName": company, "location": city, "description": "Demo company for the dashboard."}, approval_status=status, created_at=stamp(rng.uniform(5, 150))))

    opportunity_ids = []
    for index, (title, company, location, source) in enumerate(LISTINGS, start=1):
        oid = f"{PREFIX}opp-{index}"
        label = {"Employer": "Employer listing · demo", "Exa": "Exa import", "CareerJet": "Careerjet import", "Career Centre": "Career Centre listing"}[source]
        status = "Pending Review" if index in (5, 10, 15) else "Approved"
        programme = PROGRAMMES[index % len(PROGRAMMES)]["name"]
        db.add(OpportunityRecord(is_demo=True, id=oid, status=status, created_at=stamp(rng.uniform(1, 120)), data={
            "id": oid, "title": title, "company": company, "location": location, "roleType": "Internship", "workMode": "Hybrid",
            "approvalStatus": status, "sourceLabel": label, "sourceType": {"CareerJet": "careerjet", "Exa": "web_search"}.get(source, ""),
            "postedByEmployer": source == "Employer", "eligibleMajors": [programme], "skills": rng.sample(SKILLS, 3), "isDemoListing": True,
            "summary": "Demo listing for the Career Centre dashboard.",
        }))
        if status == "Approved":
            opportunity_ids.append(oid)

    for sid in student_ids:
        for oid in rng.sample(opportunity_ids, rng.choice([0, 1, 1, 2, 3])):
            db.add(Match(is_demo=True, id=f"{PREFIX}match-{sid}-{oid}", student_id=sid, opportunity_id=oid, score=rng.randint(80, 97), components={}, reasons=[],
                         response=rng.choice([None, None, "Interested", "Not interested"])))
        if rng.random() < 0.4:
            oid = rng.choice(opportunity_ids)
            db.add(StudentApplication(is_demo=True, id=f"{PREFIX}app-{sid}", student_id=sid, opportunity_id=oid, status="Submitted", applied_at=stamp(rng.uniform(1, 40))))

    for index, (title, category) in enumerate(RESOURCES, start=1):
        db.add(LearningResource(is_demo=True, id=f"{PREFIX}res-{index}", status="Draft" if index in (3, 9) else "Published", created_by="demo", created_at=stamp(rng.uniform(1, 100)), data={
            "title": title, "category": category, "focus": "cv" if category == "guides" else ("skills" if category == "skills" else ""),
            "locations": rng.sample(RESOURCE_CITIES, rng.choice([1, 2])), "programmes": [PROGRAMMES[index % len(PROGRAMMES)]["name"]],
            "sourceName": "APU Career Centre", "description": "Demo resource for the dashboard.",
        }))

    statuses = ["queued", "pending", "pending", "accepted", "accepted", "completed", "completed", "completed", "cancelled"]
    for index in range(1, 25):
        sid = rng.choice(student_ids)
        kind = "cv_review" if index % 2 else "mock_interview"
        status = rng.choice(statuses)
        created = stamp(rng.uniform(1, 90))
        db.add(CareerSupportBooking(
            is_demo=True, id=f"{PREFIX}booking-{index}", kind=kind, provider="peer" if kind == "mock_interview" and index % 5 == 0 else "staff",
            requester_id=sid, scheduled_at=None if status == "queued" else created + timedelta(days=rng.randint(1, 10)), status=status,
            data={"details": {"interviewType": rng.choice(["Behavioural", "Technical", "Situational", "Case"]) if kind == "mock_interview" else "", "purpose": "practice"}},
            history=[], created_at=created, updated_at=created,
        ))
    db.commit()
    print(f"Added {len(STUDENTS)} demo students, {len(COMPANIES)} companies, {len(LISTINGS)} listings, {len(RESOURCES)} learning resources and 24 Career Support bookings.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--remove", action="store_true", help="remove every dashboard demo record")
    args = parser.parse_args()
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        remove(db) if args.remove else seed(db)


if __name__ == "__main__":
    main()
