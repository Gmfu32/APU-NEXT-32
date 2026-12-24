"""The linked demo world: seeding, removal, no email to demo accounts, live matching,
and numbers that agree across the student, Career Centre and employer portals."""
import hashlib
import os
import secrets
import tempfile
import unittest
import uuid
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import demo_world, main, notifications

PASSWORD = "demo-test-password"
TABLE_MODELS = (
    main.Account, main.Student, main.OpportunityRecord, main.Match, main.StudentApplication, main.ApprovalEvent,
    main.CareerSupportSlot, main.CareerSupportBooking, main.LearningResource, main.InternshipReport,
    main.InternshipReportFile, main.CommunityPost, main.CommunityMessage,
)


def make_account(db: Session, role: str, name: str, email: str, **extra) -> main.Account:
    salt = secrets.token_bytes(16)
    account = main.Account(id=str(uuid.uuid4()), name=name, email=email, role=role, password_salt=salt.hex(),
                           password_hash=hashlib.pbkdf2_hmac("sha256", b"real-password-1", salt, 1000).hex(), **extra)
    db.add(account)
    return account


def snapshot(engine) -> dict[str, list[tuple]]:
    """Every row of every table the demo world touches, as plain tuples."""
    out = {}
    with engine.connect() as connection:
        for model in TABLE_MODELS:
            table = model.__table__
            out[table.name] = sorted(tuple(str(value) for value in row) for row in connection.execute(sa.select(table)).fetchall())
    return out


class DemoWorldTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.engine = sa.create_engine(f"sqlite:///{root / 'demo.db'}", connect_args={"check_same_thread": False})
        self.upload_dir = root / "uploads"
        self.patches = [patch.object(main, "engine", self.engine), patch.object(main, "UPLOAD_DIR", self.upload_dir),
                        patch.dict(os.environ, {"N8N_WEBHOOK_URL": "", "SMTP_USERNAME": "", "SMTP_PASSWORD": ""})]
        for item in self.patches:
            item.start()
        main.Base.metadata.create_all(self.engine)
        with Session(self.engine) as db:
            self.staff = make_account(db, "admin", "Real Staff", "staff@apu.example")
            self.real_student = make_account(db, "student", "Real Student", "real.student@apu.example")
            self.real_employer = make_account(db, "employer", "Real Company", "hr@realcompany.example", approval_status="Approved",
                                              employer_profile={"companyName": "Real Company", "location": "Kuala Lumpur"})
            db.add(main.Student(id=self.real_student.id, data={"name": "Real Student", "studentId": self.real_student.id, "email": "real.student@apu.example",
                                                                "degree": "BSc (Hons) in Data Analytics", "programmeId": "data-analytics", "skills": ["SQL", "Power BI"],
                                                                "careerInterests": [], "projects": [], "workExperience": [], "preferredLocations": ["Kuala Lumpur"]}))
            real_listing = {"id": "employer-real", "title": "Real Data Intern", "company": "Real Company", "location": "Kuala Lumpur, Malaysia",
                            "skills": ["SQL", "Power BI"], "eligibleMajors": ["BSc (Hons) in Data Analytics"], "approvalStatus": "Approved",
                            "sourceLabel": f"Employer listing · {self.real_employer.id}", "postedByEmployer": True}
            db.add(main.OpportunityRecord(id="employer-real", status="Approved", data=real_listing))
            db.add(main.StudentApplication(id="real-app", student_id=self.real_student.id, opportunity_id="employer-real", status="Submitted", cv_share_consent=False))
            db.add(main.CareerSupportBooking(id="real-booking", kind="mock_interview", provider="staff", requester_id=self.real_student.id, status="queued",
                                             data={"details": {"purpose": "practice", "interviewType": "Technical"}}, history=[]))
            db.commit()
            main.recompute(db, self.real_student.id)
            db.commit()
            for account in (self.staff, self.real_student, self.real_employer):
                db.refresh(account)
                db.expunge(account)

    def tearDown(self) -> None:
        for item in reversed(self.patches):
            item.stop()
        self.engine.dispose()
        self.folder.cleanup()

    def seed(self, **kwargs) -> demo_world.SeedResult:
        with Session(self.engine) as db:
            return demo_world.seed(db, main, PASSWORD, self.upload_dir, main.recompute, **kwargs)

    def account(self, account_id: str) -> main.Account:
        with Session(self.engine) as db:
            item = db.get(main.Account, account_id)
            db.expunge(item)
            return item


class SeedAndRemoveTests(DemoWorldTestCase):
    def test_seed_fills_every_part_of_the_world(self) -> None:
        result = self.seed()
        self.assertEqual(len(result.students), 32)
        self.assertEqual(len(result.employers), 6)
        with Session(self.engine) as db:
            students = db.scalars(select(main.Student).where(main.Student.is_demo.is_(True))).all()
            countries = {item.data["homeCountry"] for item in students}
            cities = {city for item in students for city in item.data["preferredLocations"]}
            programmes = {item.data["programmeId"] for item in students}
            self.assertEqual(countries, set(demo_world.CITIES.values()))
            self.assertEqual(cities, set(demo_world.CITIES))
            self.assertEqual(programmes, set(demo_world.PROGRAMME_IDS))
            listing_cities = {item.data["location"].split(",")[0] for item in db.scalars(select(main.OpportunityRecord).where(main.OpportunityRecord.is_demo.is_(True))).all()}
            self.assertTrue(listing_cities <= set(demo_world.CITIES))
            for model in TABLE_MODELS:
                rows = db.scalars(select(model).where(model.is_demo.is_(True))).all()
                self.assertTrue(rows, f"no demo {model.__tablename__}")
                self.assertTrue(all(row.id.startswith(demo_world.PREFIX) or ":" in row.id for row in rows), model.__tablename__)
            # Some students have no strong match at all, and the counts are not round.
            no_match = [item for item in result.students if item["matches"] == 0]
            self.assertTrue(2 <= len(no_match) <= 10)
            statuses = Counter(item.status for item in db.scalars(select(main.CareerSupportBooking).where(main.CareerSupportBooking.is_demo.is_(True))).all())
            self.assertTrue({"queued", "pending", "accepted", "completed", "cancelled", "rejected", "rescheduled"} <= set(statuses))
            self.assertTrue(all(account.email.endswith("@" + notifications.DEMO_EMAIL_DOMAIN) for account in db.scalars(select(main.Account).where(main.Account.is_demo.is_(True))).all()))
        cv_files = list((self.upload_dir / "demo-world" / "cv").glob("*.pdf"))
        self.assertTrue(cv_files and cv_files[0].read_bytes().startswith(b"%PDF"))

    def test_seed_then_remove_leaves_real_data_unchanged(self) -> None:
        before = snapshot(self.engine)
        self.seed(peer_request_for="real.student@apu.example")
        self.seed()  # seeding twice replaces the demo world, it does not double it
        with Session(self.engine) as db:
            self.assertEqual(db.scalar(select(sa.func.count()).select_from(main.Student).where(main.Student.is_demo.is_(True))), 32)
            removed = demo_world.remove(db, main, self.upload_dir)
        self.assertGreater(removed["accounts"], 30)
        self.assertEqual(snapshot(self.engine), before)
        self.assertFalse((self.upload_dir / "demo-world").exists())

    def test_remove_also_clears_records_that_point_at_demo_ones(self) -> None:
        self.seed()
        listing = demo_world.listing_id("sentul-da")
        with Session(self.engine) as db:
            # A real student matched and applied to a demo listing while browsing.
            main.recompute(db, self.real_student.id)
            db.add(main.StudentApplication(id=str(uuid.uuid4()), student_id=self.real_student.id, opportunity_id=listing))
            db.commit()
            self.assertTrue(db.get(main.Match, f"{self.real_student.id}:{listing}").is_demo)
            demo_world.remove(db, main, self.upload_dir)
            self.assertIsNone(db.get(main.Match, f"{self.real_student.id}:{listing}"))
            self.assertEqual([row.id for row in db.scalars(select(main.StudentApplication)).all()], ["real-app"])

    def test_old_seed_records_are_replaced_too(self) -> None:
        with Session(self.engine) as db:
            make_account(db, "student", "Old Demo", "demo-peer-1@apu-next.demo").id = "demo-peer-1"
            db.commit()
        self.seed()
        with Session(self.engine) as db:
            self.assertIsNone(db.get(main.Account, "demo-peer-1"))

    def test_demo_accounts_sign_in_with_the_shared_password(self) -> None:
        result = self.seed()
        student = main.login(main.AuthPayload(email=result.students[0]["email"], password=PASSWORD))
        self.assertEqual(student["user"]["role"], "student")
        employer = main.login(main.AuthPayload(email=demo_world.employer_email("sentul"), password=PASSWORD))
        self.assertEqual(employer["user"]["role"], "employer")
        with self.assertRaises(main.HTTPException) as pending:
            main.login(main.AuthPayload(email=demo_world.employer_email("pearlcoast"), password=PASSWORD))
        self.assertEqual(pending.exception.status_code, 403)
        with self.assertRaises(main.HTTPException):
            main.login(main.AuthPayload(email=result.students[0]["email"], password="wrong-password"))

    def test_seed_refuses_a_missing_password(self) -> None:
        with Session(self.engine) as db, self.assertRaises(ValueError):
            demo_world.seed(db, main, "", self.upload_dir, main.recompute)

    def test_account_list_has_every_login_and_never_the_password(self) -> None:
        result = self.seed()
        text = demo_world.accounts_markdown(result) + demo_world.accounts_table(result)
        self.assertNotIn(PASSWORD, text)
        for item in [*result.students, *result.employers]:
            self.assertIn(item["email"], text)
        self.assertIn("Data Analyst Intern (Approved)", text)


class NoEmailToDemoAccountsTests(DemoWorldTestCase):
    def test_demo_domain_is_recognised(self) -> None:
        self.assertTrue(notifications.is_demo_email("x@demo.apunext.invalid"))
        self.assertTrue(notifications.is_demo_email("x@apu-next.demo"))
        self.assertFalse(notifications.is_demo_email("x@gmail.com"))
        self.assertFalse(notifications.is_demo_email("x@notdemo.apunext.invalid.com"))

    def test_notify_skips_n8n_and_smtp_for_demo_recipients(self) -> None:
        fallback = unittest.mock.MagicMock(return_value="sent")
        with patch.object(notifications, "post_to_n8n", return_value="sent") as post:
            self.assertEqual(notifications.notify("strong_match", "e1", {}, fallback, recipient_email="a@demo.apunext.invalid"), "skipped_demo")
            self.assertEqual(notifications.notify("session_confirmed", "e2", {}, fallback, recipient_is_demo=True), "skipped_demo")
            self.assertEqual(notifications.notify("strong_match", "e3", {}, fallback, recipient_email="real@gmail.com"), "n8n")
        self.assertEqual(post.call_count, 1)
        fallback.assert_not_called()

    def test_send_email_never_reaches_smtp_for_a_demo_address(self) -> None:
        with patch.dict(os.environ, {"SMTP_USERNAME": "u", "SMTP_PASSWORD": "p", "EMAIL_FROM": "u@example.com"}), patch.object(main.smtplib, "SMTP") as smtp:
            self.assertEqual(main.send_email("someone@demo.apunext.invalid", "Hi", "Body"), "skipped_demo")
        smtp.assert_not_called()

    def test_each_platform_email_skips_demo_accounts(self) -> None:
        self.seed()
        with patch.object(notifications, "post_to_n8n", return_value="sent") as post, patch.object(main, "send_email", return_value="sent") as smtp:
            with Session(self.engine) as db:
                self.assertEqual(main.notify_student_match(db, demo_world.student_id("aisyah"), {"id": "x", "title": "T"}, 90), "skipped_demo")
                self.assertEqual(main.notify_student_match(db, self.real_student.id, {"id": "x", "title": "T"}, 90), "n8n")
            self.assertEqual(main.notify_session_confirmed("b", "Demo", "d@demo.apunext.invalid", "CV review", None, True), "skipped_demo")
            self.assertEqual(main.notify_company_decision("e", "approved", "Demo Co", demo_world.employer_email("pearlcoast"), "Demo", True), "skipped_demo")
            self.assertEqual(main.notify_company_signup("e", "Demo Co", demo_world.employer_email("pearlcoast"), "Demo"), "skipped_demo")
        self.assertEqual(post.call_count, 1)  # only the real student's match
        smtp.assert_not_called()

    def test_approving_a_demo_company_sends_nothing(self) -> None:
        self.seed()
        from fastapi import BackgroundTasks
        tasks = BackgroundTasks()
        main.decide_employer(demo_world.employer_id("pearlcoast"), main.EmployerDecisionPayload(decision="approve"), account=self.staff, background_tasks=tasks)
        with patch.object(notifications, "post_to_n8n", return_value="sent") as post, patch.object(main, "send_email", return_value="sent") as smtp:
            for task in tasks.tasks:
                self.assertEqual(task.func(*task.args, **task.kwargs), "skipped_demo")
        post.assert_not_called()
        smtp.assert_not_called()


class LiveMatchingTests(DemoWorldTestCase):
    def test_a_newly_published_listing_matches_demo_students_without_emailing_them(self) -> None:
        self.seed()
        listing = {"title": "Junior BI Analyst Intern", "company": "Real Company", "location": "Kuala Lumpur, Malaysia", "skills": ["SQL", "Power BI", "Excel"],
                   "eligibleMajors": ["BSc (Hons) in Data Analytics"], "degreeTarget": "BSc (Hons) in Data Analytics", "deadline": ""}
        with patch.object(notifications, "post_to_n8n", return_value="sent") as post, patch.object(main, "send_email", return_value="sent"):
            result = main.create_opportunity(main.OpportunityPayload(opportunity=listing), account=self.staff)
        matched = {row["studentId"] for row in result["matches"]}
        demo_matched = {sid for sid in matched if sid.startswith(demo_world.PREFIX)}
        self.assertIn(demo_world.student_id("aisyah"), demo_matched)
        self.assertNotIn(demo_world.student_id("meiyee"), matched)  # FinTech student without these skills
        self.assertEqual(post.call_count, len(matched - demo_matched))  # only real students are told
        with Session(self.engine) as db:
            row = db.get(main.Match, f"{demo_world.student_id('aisyah')}:{result['opportunity']['id']}")
            self.assertTrue(row.is_demo)
        seen = main.get_matches(demo_world.student_id("aisyah"), account=self.account(demo_world.student_id("aisyah")))
        self.assertIn(result["opportunity"]["id"], {item["opportunity"]["id"] for item in seen})

    def test_a_published_learning_resource_reaches_demo_and_real_students(self) -> None:
        self.seed()
        resource = {"title": "New interview video", "category": "videos", "programmes": ["Software Engineering"], "locations": ["Riyadh"], "skills": [], "imageUrl": "https://example.com/cover.png"}
        created = main.create_learning_resource(main.LearningResourcePayload(resource=resource, status="Pending Review"), account=self.staff)
        main.update_learning_resource_status(created["id"], main.LearningResourceStatusPayload(status="Published"), account=self.staff)
        for student in (self.account(demo_world.student_id("abdulrahman")), self.real_student):
            titles = {item["title"] for item in main.student_learning_resources(account=student)}
            self.assertIn("New interview video", titles, student.name)

    def test_approving_a_pending_demo_listing_matches_like_a_real_one(self) -> None:
        self.seed()
        with patch.object(notifications, "post_to_n8n", return_value="sent") as post:
            result = main.decide_employer_opportunity(demo_world.listing_id("sentul-ae"), main.OpportunityDecisionPayload(decision="approve"), account=self.staff)
        self.assertTrue(any(row["studentId"] == demo_world.student_id("putri") for row in result["matches"]))
        post.assert_not_called()


class DemoTagTests(DemoWorldTestCase):
    def test_staff_pages_say_which_records_are_demo(self) -> None:
        self.seed()
        overview = main.admin_dashboard_overview(account=self.staff)
        for key in ("students", "employers", "opportunities", "resources"):
            flags = {row["id"]: row["isDemo"] for row in overview[key]}
            self.assertTrue(any(flags.values()), key)
            self.assertTrue(all(flag == row_id.startswith(demo_world.PREFIX) for row_id, flag in flags.items()), key)
        companies = {item["id"]: item for item in main.list_employers(account=self.staff)}
        self.assertTrue(companies[demo_world.employer_id("sentul")]["isDemo"])
        self.assertFalse(companies[self.real_employer.id]["isDemo"])
        self.assertTrue(all(listing["isDemoListing"] for listing in companies[demo_world.employer_id("sentul")]["listings"]))
        self.assertTrue(main.get_admin_student_detail(demo_world.student_id("reem"), account=self.staff)["account"]["isDemo"])
        self.assertFalse(main.get_admin_student_detail(self.real_student.id, account=self.staff)["account"]["isDemo"])
        self.assertTrue(all(item["isDemo"] for item in main.admin_learning_resources(account=self.staff)))


class DemoTagAccuracyTests(DemoWorldTestCase):
    """Every record each portal shows carries the Demo flag exactly when it is a demo record."""

    def check(self, rows, flag, truth, kind):
        tagged = {key for key, value in ((row["id"] if "id" in row else row["applicationId"], flag(row)) for row in rows) if value}
        self.assertEqual(tagged, truth, kind)
        return len(tagged)

    def test_every_tag_matches_the_is_demo_column(self) -> None:
        self.seed()
        with Session(self.engine) as db:
            demo = lambda model: {row.id for row in db.scalars(select(model).where(model.is_demo.is_(True))).all()}
            demo_students = {row.id for row in db.scalars(select(main.Account).where(main.Account.is_demo.is_(True), main.Account.role == "student")).all()}
            demo_companies = {row.id for row in db.scalars(select(main.Account).where(main.Account.is_demo.is_(True), main.Account.role == "employer")).all()}
            demo_listings, demo_resources, demo_reports = demo(main.OpportunityRecord), demo(main.LearningResource), demo(main.InternshipReport)
            staff_demo_bookings = {row.id for row in db.scalars(select(main.CareerSupportBooking).where(main.CareerSupportBooking.is_demo.is_(True), main.CareerSupportBooking.provider == "staff")).all()}
            by_status = {status: {row.id for row in db.scalars(select(main.OpportunityRecord).where(main.OpportunityRecord.status == status, main.OpportunityRecord.is_demo.is_(True))).all()} for status in ("Approved", "Pending Review", "Rejected")}
            careerjet = {row.id for row in db.scalars(select(main.OpportunityRecord).where(main.OpportunityRecord.is_demo.is_(True))).all() if row.data.get("sourceType") == "careerjet"}
            exa = {row.id for row in db.scalars(select(main.OpportunityRecord).where(main.OpportunityRecord.is_demo.is_(True))).all() if row.data.get("sourceType") == "web_search"}
            published = {row.id for row in db.scalars(select(main.LearningResource).where(main.LearningResource.is_demo.is_(True), main.LearningResource.status == "Published")).all()}
        overview = main.admin_dashboard_overview(account=self.staff)
        counts = {
            "students": self.check(overview["students"], lambda row: row["isDemo"], demo_students, "students"),
            "companies": self.check(main.list_employers(account=self.staff), lambda row: row["isDemo"], demo_companies, "companies"),
            "learning resources": self.check(main.admin_learning_resources(account=self.staff), lambda row: row["isDemo"], demo_resources, "resources"),
            "internship reports": self.check(main.admin_internship_reports(account=self.staff), lambda row: row["isDemo"], demo_reports, "reports"),
            "staff bookings": self.check(main.list_staff_support_bookings(account=self.staff), lambda row: row["isDemo"], staff_demo_bookings, "bookings"),
        }
        for status, truth in by_status.items():
            counts[f"listings {status}"] = self.check(main.list_opportunities(status=status, account=self.staff), lambda row: row.get("isDemoListing"), truth, status)
        counts["careerjet"] = self.check([row["opportunity"] for row in main.list_careerjet_opportunities(status="all", account=self.staff)["opportunities"]], lambda row: row.get("isDemoListing"), careerjet, "careerjet")
        counts["exa"] = self.check([row["opportunity"] for row in main.list_web_search_opportunities(account=self.staff)["opportunities"]], lambda row: row.get("isDemoListing"), exa, "exa")
        self.check(main.student_learning_resources(account=self.real_student), lambda row: row["isDemo"], published, "student Learn")
        self.check(main.list_opportunities(account=self.real_student), lambda row: row.get("isDemoListing"), by_status["Approved"], "student feed")
        mine = main.list_support_bookings(account=self.account(demo_world.student_id("weijie")))
        self.assertTrue(all(row["isDemo"] for row in mine["sent"] + mine["received"]))
        self.assertTrue(all(row["isDemo"] for row in main.search_support_peers(q="", account=self.real_student)))
        employer = self.account(demo_world.employer_id("sentul"))
        self.assertTrue(main.get_employer_profile(account=employer)["isDemo"])
        self.assertFalse(main.get_employer_profile(account=self.account(self.real_employer.id))["isDemo"])
        applicants = main.employer_applications(demo_world.listing_id("sentul-da"), account=employer)
        self.assertTrue(applicants and all(row["isDemo"] and row["student"]["isDemo"] for row in applicants))
        real_applicants = main.employer_applications("employer-real", account=self.account(self.real_employer.id))
        self.assertTrue(real_applicants and not any(row["isDemo"] for row in real_applicants))
        self.assertEqual(counts["students"], 32)
        self.assertEqual(counts["companies"], 6)
        print("Demo tag counts:", counts)


class MatchScoreTests(unittest.TestCase):
    def test_half_scores_round_up_like_the_browser(self) -> None:
        # Half the keywords: 35 + 17.5. The browser's Math.round gives 53, so the server must too.
        result = main.match_score({"skills": ["SQL"], "degree": "", "preferredLocations": []}, {"skills": ["SQL", "Python"], "approvalStatus": "Approved"})
        self.assertEqual(result["components"]["skills"], 53)


class CountsAgreeTests(DemoWorldTestCase):
    """Every number the three portals show, checked against the raw records."""

    def test_counts_agree_across_portals(self) -> None:
        self.seed()
        overview = main.admin_dashboard_overview(account=self.staff)
        summary = main.admin_summary(account=self.staff)
        stats = main.admin_dashboard_stats(account=self.staff)
        employers = main.list_employers(account=self.staff)
        pending = main.list_pending_employers(account=self.staff)
        staff_bookings = main.list_staff_support_bookings(account=self.staff)
        reports = main.admin_internship_reports(account=self.staff)

        with Session(self.engine) as db:
            raw_students = db.scalars(select(main.Student)).all()
            raw_accounts = {item.id: item for item in db.scalars(select(main.Account)).all()}
            raw_opps = db.scalars(select(main.OpportunityRecord)).all()
            raw_apps = db.scalars(select(main.StudentApplication)).all()
            raw_bookings = db.scalars(select(main.CareerSupportBooking)).all()
            raw_reports = db.scalars(select(main.InternshipReport)).all()
            raw_strong = [row for row in db.scalars(select(main.Match).where(main.Match.score >= 80)).all()
                          if (opp := db.get(main.OpportunityRecord, row.opportunity_id)) and opp.status == "Approved"]

        # Students and companies.
        self.assertEqual(len(overview["students"]), len(raw_students))
        self.assertEqual(stats["students"], len(overview["students"]))
        self.assertEqual(stats["employers"], len(overview["employers"]))
        self.assertEqual(stats["employers"], len(employers))
        self.assertEqual(stats["vacancies"], sum(item.status == "Approved" for item in raw_opps))
        self.assertEqual(len(pending), sum(item["status"] == "Pending" for item in overview["employers"]))
        self.assertEqual(len(overview["opportunities"]), len(raw_opps))

        # Matches: the staff dashboard, the Opportunity Matching page and each student's own page.
        by_student = Counter(row.student_id for row in raw_strong)
        for student in overview["students"]:
            self.assertEqual(student["matchCount"], len(student["matches"]), student["name"])
            self.assertEqual(student["matchCount"], by_student.get(student["id"], 0), student["name"])
            if student["id"].startswith(demo_world.PREFIX):
                own = main.get_matches(student["id"], account=self.account(student["id"]))
                self.assertEqual(len(own), student["matchCount"], student["name"])
        self.assertEqual(sum(row["strongMatches"] for row in summary), len(raw_strong))
        for row in summary:
            self.assertEqual(row["strongMatches"], len(row["matches"]))
            self.assertEqual(row["interested"] + row["passed"], sum(match["response"] is not None for match in row["matches"]))

        # Applications: student pages, staff pages and employer pages.
        apps_by_student = Counter(item.student_id for item in raw_apps)
        apps_by_listing = Counter(item.opportunity_id for item in raw_apps)
        for student in overview["students"]:
            self.assertEqual(student["applicationCount"], apps_by_student.get(student["id"], 0))
            if student["id"].startswith(demo_world.PREFIX):
                self.assertEqual(len(main.student_applications(student["id"], account=self.account(student["id"]))), apps_by_student.get(student["id"], 0))
        for opp in raw_opps:
            detail = main.admin_opportunity_detail(opp.id, account=self.staff)
            self.assertEqual(detail["applicationCount"], apps_by_listing.get(opp.id, 0), opp.id)
            self.assertEqual(len(detail["applicants"]), detail["applicationCount"])

        for company in employers:
            listing_ids = {item["id"] for item in company["listings"]}
            detail = main.get_admin_employer_detail(company["id"], account=self.staff)
            self.assertEqual({item["opportunity"]["id"] for item in detail["listings"]}, listing_ids)
            if company["approvalStatus"] == "Approved" and company["id"].startswith(demo_world.PREFIX):
                employer = self.account(company["id"])
                own = main.list_own_employer_opportunities(account=employer)
                self.assertEqual({item["id"] for item in own}, listing_ids, company["companyName"])
                for listing_id in listing_ids:
                    self.assertEqual(len(main.employer_applications(listing_id, account=employer)), apps_by_listing.get(listing_id, 0))
        self.assertEqual(sum(len(item["listings"]) for item in employers),
                         sum(item.data.get("postedByEmployer", False) for item in raw_opps))

        # Career Support: dashboard, staff Requests page and each student's My Requests.
        self.assertEqual(len(overview["bookings"]), len(raw_bookings))
        self.assertEqual(Counter(item["stage"] for item in overview["bookings"]), Counter(main.dashboard.booking_stage(item.status) for item in raw_bookings))
        self.assertEqual(len(staff_bookings), sum(item.provider == "staff" for item in raw_bookings))
        sent = received = 0
        for student in overview["students"]:
            if student["id"].startswith(demo_world.PREFIX):
                mine = main.list_support_bookings(account=self.account(student["id"]))
                sent += len(mine["sent"])
                received += len(mine["received"])
        self.assertEqual(sent, sum(item.requester_id.startswith(demo_world.PREFIX) for item in raw_bookings))
        self.assertEqual(received, sum(item.provider == "peer" and (item.recipient_id or "").startswith(demo_world.PREFIX) for item in raw_bookings))

        # Internship reports: staff review queue and each student's own page.
        self.assertEqual(len(reports), len(raw_reports))
        own_reports = sum(len(main.get_internship_reports(account=self.account(sid))) for sid in {item.student_id for item in raw_reports})
        self.assertEqual(own_reports, len(raw_reports))
        for report in reports:
            self.assertIsNotNone(report["studentName"])

        # Every demo account shows on the staff pages.
        demo_accounts = {item.id for item in raw_accounts.values() if item.is_demo}
        shown = {item["id"] for item in overview["students"]} | {item["id"] for item in employers}
        self.assertTrue(demo_accounts <= shown)


if __name__ == "__main__":
    unittest.main()
