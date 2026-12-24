"""Add (or remove) demo data for the Career Support pages.

Run from the backend folder, after at least one Career Centre staff account exists:

    python scripts/seed_career_support_demo.py                     # staff slots + 3 demo students
    python scripts/seed_career_support_demo.py --student you@x.com # also a peer request sent to you
    python scripts/seed_career_support_demo.py --remove            # take every demo record out again

Demo records use ids that start with "demo-" and are flagged is_demo, so --remove
never touches real data and the app can tell sample records from real ones.
Demo students get a random password nobody knows; they exist so search and the
Received tab have something to show.
"""
import argparse
import hashlib
import secrets
import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import career_support  # noqa: E402
from app.main import Account, Base, CareerSupportBooking, CareerSupportSlot, Student, engine  # noqa: E402

KL = ZoneInfo("Asia/Kuala_Lumpur")
DEMO_PEERS = [
    ("demo-peer-1", "Ahmed Hassan", "BSc (Hons) in Computer Science", "Kuala Lumpur", ["Java", "Spring Boot", "SQL"]),
    ("demo-peer-2", "Mei Ling Tan", "BSc (Hons) in Data Science and Business Analytics", "Kuala Lumpur", ["Python", "Power BI", "Statistics"]),
    ("demo-peer-3", "Arjun Nair", "BSc (Hons) in Software Engineering", "Singapore", ["React", "TypeScript", "Node.js"]),
]
# (local time, service, mode, location, capacity), repeated on each of the next 8 weekdays
SLOT_PATTERN = [
    (time(10, 0), "cv_review", "In person", "Career Centre, Level 3, Room 3-07", 1),
    (time(11, 30), "mock_interview", "In person", "Career Centre, Level 3, Interview Room B", 1),
    (time(15, 0), "both", "Online", "Microsoft Teams (link sent after confirmation)", 2),
]


def to_utc(local: datetime) -> datetime:
    return local.replace(tzinfo=KL).astimezone(timezone.utc).replace(tzinfo=None)


def remove(db: Session) -> None:
    for model in (CareerSupportBooking, CareerSupportSlot, Student, Account):
        for row in db.scalars(select(model).where(model.id.like("demo-%"))).all():
            db.delete(row)
    db.commit()
    print("Removed the Career Support demo records.")


def seed(db: Session, student_email: str | None) -> None:
    staff = db.scalar(select(Account).where(Account.role == "admin").order_by(Account.created_at))
    if not staff:
        raise SystemExit("Create a Career Centre staff account first, then run this again.")
    for peer_id, name, programme, city, skills in DEMO_PEERS:
        if db.get(Account, peer_id):
            continue
        salt = secrets.token_bytes(16)
        db.add(Account(is_demo=True, id=peer_id, name=name, email=f"{peer_id}@apu-next.demo", role="student", password_salt=salt.hex(), password_hash=hashlib.pbkdf2_hmac("sha256", secrets.token_bytes(32), salt, 1000).hex()))
        db.add(Student(is_demo=True, id=peer_id, data={"name": name, "studentId": peer_id, "email": f"{peer_id}@apu-next.demo", "degree": programme, "preferredLocations": [city], "skills": skills, "demoAccount": True}))

    day = datetime.now(KL).date() + timedelta(days=1)
    added = 0
    while added < 8:
        if day.weekday() < 5:
            for slot_time, service, mode, location, capacity in SLOT_PATTERN:
                slot_id = f"demo-slot-{day.isoformat()}-{slot_time.strftime('%H%M')}"
                if not db.get(CareerSupportSlot, slot_id):
                    db.add(CareerSupportSlot(is_demo=True, id=slot_id, staff_id=staff.id, service=service, starts_at=to_utc(datetime.combine(day, slot_time)), duration_minutes=45 if service != "cv_review" else 30, mode=mode, location=location, capacity=capacity, status="open"))
            added += 1
        day += timedelta(days=1)

    if student_email:
        student = db.scalar(select(Account).where(Account.email == student_email.strip().lower(), Account.role == "student"))
        if not student:
            print(f"No student account uses {student_email}; skipped the demo peer request.")
        elif not db.get(CareerSupportBooking, "demo-booking-received"):
            when = to_utc(datetime.combine(datetime.now(KL).date() + timedelta(days=3), time(16, 0)))
            requester = {"id": "demo-peer-1", "name": "Ahmed Hassan", "email": "demo-peer-1@apu-next.demo", "programme": DEMO_PEERS[0][2], "location": "Kuala Lumpur", "initials": "AH"}
            db.add(CareerSupportBooking(
                is_demo=True, id="demo-booking-received", kind="mock_interview", provider="peer", requester_id="demo-peer-1", recipient_id=student.id,
                scheduled_at=when, status="pending",
                data={"awaiting": "recipient", "durationMinutes": 45, "requester": requester, "cvFileName": None, "availability": "",
                      "details": {"purpose": "upcoming_interview", "company": "Grab", "role": "Backend Engineering Intern", "interviewDate": "", "interviewType": "Technical", "focus": "Java and SQL questions", "notes": "Could you ask me two coding questions and one system design warm-up?", "shareCv": False}},
                history=[career_support.history_entry("pending", "Ahmed Hassan", "", None, when)],
            ))
    db.commit()
    print(f"Added demo time slots for the next 8 weekdays under {staff.name}, and 3 demo students to search for.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--student", help="email of your student account, to receive a demo peer request")
    parser.add_argument("--remove", action="store_true", help="remove every Career Support demo record")
    args = parser.parse_args()
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        remove(db) if args.remove else seed(db, args.student)


if __name__ == "__main__":
    main()
