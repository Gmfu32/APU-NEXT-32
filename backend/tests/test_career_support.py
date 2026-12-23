import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import career_support as support
from app import main


def iso(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat() + "Z"


class TransitionRuleTests(unittest.TestCase):
    def booking(self, **values):
        base = {"status": "pending", "provider": "peer", "scheduled_at": datetime(2030, 1, 10, 9), "data": {"awaiting": "recipient"}, "history": []}
        base.update(values)
        return SimpleNamespace(**base)

    def test_peer_recipient_can_accept_reject_or_propose(self):
        self.assertEqual(support.available_actions("pending", "recipient", "peer", "recipient"), ["accept", "reschedule", "reject"])
        self.assertEqual(support.available_actions("pending", "recipient", "peer", "requester"), ["cancel"])
        self.assertEqual(support.available_actions("pending", "recipient", "peer", "staff"), [])

    def test_proposed_time_waits_on_the_requester(self):
        booking = self.booking()
        new_time = datetime(2030, 1, 12, 14)
        support.apply_transition(booking, "recipient", "reschedule", actor_name="Ahmed", new_time=new_time, now=datetime(2030, 1, 1))
        self.assertEqual((booking.status, booking.data["awaiting"], booking.scheduled_at), ("rescheduled", "requester", new_time))
        self.assertEqual(support.available_actions(booking.status, "requester", "peer", "requester"), ["accept", "cancel"])
        self.assertEqual(support.available_actions(booking.status, "requester", "peer", "recipient"), [])
        support.apply_transition(booking, "requester", "accept", actor_name="Ammar", now=datetime(2030, 1, 1))
        self.assertEqual(booking.status, "accepted")
        self.assertEqual([entry["status"] for entry in booking.history], ["rescheduled", "accepted"])

    def test_queued_staff_request_needs_a_time_to_accept(self):
        booking = self.booking(status="queued", provider="staff", scheduled_at=None, data={"awaiting": "staff"})
        with self.assertRaises(support.TransitionError):
            support.apply_transition(booking, "staff", "accept", actor_name="Staff", now=datetime(2030, 1, 1))
        support.apply_transition(booking, "staff", "accept", actor_name="Staff", new_time=datetime(2030, 1, 3, 10), now=datetime(2030, 1, 1))
        self.assertEqual(booking.status, "accepted")

    def test_complete_keeps_feedback_and_closes_actions(self):
        booking = self.booking(status="accepted", data={"awaiting": ""})
        support.apply_transition(booking, "recipient", "complete", actor_name="Ahmed", feedback="Clear STAR answers.", now=datetime(2030, 1, 11))
        self.assertEqual(booking.data["feedback"], "Clear STAR answers.")
        self.assertEqual(support.available_actions("completed", "", "peer", "recipient"), [])

    def test_mock_interview_needs_type_and_target_for_real_interviews(self):
        with self.assertRaises(ValueError):
            support.validate_request_details("mock_interview", {"purpose": "practice"})
        with self.assertRaises(ValueError):
            support.validate_request_details("mock_interview", {"purpose": "upcoming_interview", "interviewType": "Technical"})
        cleaned = support.validate_request_details("mock_interview", {"purpose": "upcoming_interview", "company": "  Grab  ", "interviewType": "Case"})
        self.assertEqual(cleaned["company"], "Grab")

    def test_parse_client_time_converts_to_utc(self):
        self.assertEqual(support.parse_client_time("2030-01-10T10:00:00+08:00"), datetime(2030, 1, 10, 2))
        self.assertEqual(support.parse_client_time("2030-01-10T02:00:00.000Z"), datetime(2030, 1, 10, 2))


class BookingFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.original_engine = main.engine
        main.engine = create_engine(f"sqlite:///{Path(self.tmp.name) / 'test.db'}", connect_args={"check_same_thread": False})
        main.Base.metadata.create_all(main.engine)
        cv_path = Path(self.tmp.name) / "cv.pdf"
        cv_path.write_bytes(b"%PDF-1.4 test")
        with Session(main.engine) as db:
            for account_id, name, role in (("s1", "Ammar Ibrahim", "student"), ("s2", "Ahmed Ali", "student"), ("a1", "Career Staff", "admin")):
                db.add(main.Account(id=account_id, name=name, email=f"{account_id}@example.test", role=role, password_salt="00", password_hash="00"))
            db.add(main.Student(id="s1", data={"degree": "BSc Software Engineering", "preferredLocations": ["Kuala Lumpur"], "skills": []}, cv_file_name="Ammar CV.pdf", cv_file_path=str(cv_path)))
            db.add(main.Student(id="s2", data={"degree": "BSc Data Science", "preferredLocations": [], "skills": ["Python", "SQL"]}))
            db.commit()
        self.student = self.account("s1")
        self.peer = self.account("s2")
        self.staff = self.account("a1")

    def tearDown(self):
        main.engine.dispose()
        main.engine = self.original_engine
        self.tmp.cleanup()

    def account(self, account_id):
        with Session(main.engine) as db:
            account = db.get(main.Account, account_id)
            db.expunge(account)
            return account

    def slot(self, service="cv_review", capacity=1):
        payload = main.CareerSupportSlotPayload(service=service, startsAt=iso(datetime.utcnow() + timedelta(days=2)), durationMinutes=30, mode="In person", location="Career Centre, Level 3", capacity=capacity)
        return main.create_staff_support_slots(payload, self.staff)[0]

    def test_cv_review_slot_booking_fills_the_slot_and_staff_accepts(self):
        slot = self.slot()
        self.assertEqual(len(main.list_open_support_slots("cv_review", self.student)), 1)
        booking = main.create_support_booking(main.CareerSupportBookingPayload(kind="cv_review", slotId=slot["id"], details={"purpose": "practice"}), self.student)
        self.assertEqual((booking["status"], booking["cvFileName"]), ("pending", "Ammar CV.pdf"))
        self.assertEqual(booking["requester"]["location"], "Kuala Lumpur")
        self.assertEqual(main.list_open_support_slots("cv_review", self.student), [])
        queue = main.list_staff_support_bookings(self.staff)
        self.assertEqual(queue[0]["actions"], ["accept", "reschedule", "reject"])
        accepted = main.act_on_staff_support_booking(booking["id"], main.CareerSupportActionPayload(action="accept"), self.staff)
        self.assertEqual(accepted["status"], "accepted")
        done = main.act_on_staff_support_booking(booking["id"], main.CareerSupportActionPayload(action="complete", feedback="Add numbers to your results."), self.staff)
        self.assertEqual(main.list_support_bookings(self.student)["sent"][0]["feedback"], "Add numbers to your results.")
        self.assertEqual(done["status"], "completed")

    def test_queue_request_is_assigned_a_slot_by_staff(self):
        booking = main.create_support_booking(main.CareerSupportBookingPayload(kind="mock_interview", joinQueue=True, availability="Weekday afternoons", details={"purpose": "practice", "interviewType": "Behavioural"}), self.student)
        self.assertEqual(booking["status"], "queued")
        slot = self.slot(service="both")
        accepted = main.act_on_staff_support_booking(booking["id"], main.CareerSupportActionPayload(action="accept", slotId=slot["id"]), self.staff)
        self.assertEqual((accepted["status"], accepted["slotId"]), ("accepted", slot["id"]))

    def test_removing_a_slot_puts_bookings_back_in_the_queue(self):
        slot = self.slot()
        booking = main.create_support_booking(main.CareerSupportBookingPayload(kind="cv_review", slotId=slot["id"], details={"purpose": "practice"}), self.student)
        self.assertEqual(main.remove_staff_support_slot(slot["id"], self.staff)["requestsMovedToQueue"], 1)
        self.assertEqual(main.list_support_bookings(self.student)["sent"][0]["status"], "queued")
        self.assertNotEqual(booking["status"], "queued")

    def test_peer_request_shows_in_both_tabs_and_peer_can_propose_a_time(self):
        self.assertEqual([peer["name"] for peer in main.search_support_peers("ahm", self.student)], ["Ahmed Ali"])
        self.assertNotIn("email", main.search_support_peers("", self.student)[0])
        booking = main.create_support_booking(main.CareerSupportBookingPayload(kind="mock_interview", provider="peer", peerId="s2", proposedTime=iso(datetime.utcnow() + timedelta(days=3)), details={"purpose": "upcoming_interview", "company": "Grab", "interviewType": "Technical", "shareCv": False}), self.student)
        received = main.list_support_bookings(self.peer)["received"]
        self.assertEqual((received[0]["id"], received[0]["actions"]), (booking["id"], ["accept", "reschedule", "reject"]))
        self.assertIsNone(received[0]["cvFileName"])
        with self.assertRaises(HTTPException):
            main.download_support_booking_cv(booking["id"], self.peer)
        moved = main.act_on_support_booking(booking["id"], main.CareerSupportActionPayload(action="reschedule", proposedTime=iso(datetime.utcnow() + timedelta(days=4)), note="Thursday suits me better"), self.peer)
        self.assertEqual((moved["status"], moved["awaiting"]), ("rescheduled", "requester"))
        accepted = main.act_on_support_booking(booking["id"], main.CareerSupportActionPayload(action="accept"), self.student)
        self.assertEqual(accepted["status"], "accepted")
        self.assertEqual(accepted["recipient"]["email"], "s2@example.test")

    def test_staff_cannot_act_on_peer_requests_and_students_cannot_act_twice(self):
        booking = main.create_support_booking(main.CareerSupportBookingPayload(kind="mock_interview", provider="peer", peerId="s2", proposedTime=iso(datetime.utcnow() + timedelta(days=3)), details={"purpose": "practice", "interviewType": "Situational"}), self.student)
        with self.assertRaises(HTTPException):
            main.act_on_staff_support_booking(booking["id"], main.CareerSupportActionPayload(action="accept"), self.staff)
        with self.assertRaises(HTTPException) as raised:
            main.act_on_support_booking(booking["id"], main.CareerSupportActionPayload(action="accept"), self.student)
        self.assertEqual(raised.exception.status_code, 409)

    def test_cv_review_needs_a_saved_cv(self):
        with self.assertRaises(HTTPException) as raised:
            main.create_support_booking(main.CareerSupportBookingPayload(kind="cv_review", joinQueue=True, availability="Mornings", details={"purpose": "practice"}), self.peer)
        self.assertIn("My Profile", raised.exception.detail)


if __name__ == "__main__":
    unittest.main()
