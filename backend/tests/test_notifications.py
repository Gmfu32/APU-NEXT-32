import json
import os
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch
from urllib.error import URLError

from app import main, notifications


def fake_response(status: int = 202) -> MagicMock:
    response = MagicMock()
    response.status = status
    response.__enter__.return_value = response
    return response


class PostToN8nTests(unittest.TestCase):
    def test_not_configured_without_url(self) -> None:
        with patch.dict(os.environ, {"N8N_WEBHOOK_URL": ""}):
            self.assertEqual(notifications.post_to_n8n("company_signup", "e1", {}), "not_configured")

    def test_posts_event_json(self) -> None:
        with patch.dict(os.environ, {"N8N_WEBHOOK_URL": "https://n8n.example/webhook/apu-next-notifications", "N8N_TIMEOUT_SECONDS": "3"}), \
                patch.object(notifications.urllib_request, "urlopen", return_value=fake_response()) as urlopen:
            status = notifications.post_to_n8n("strong_match", "match-email:s1:o1", {"match_score": 86})
        self.assertEqual(status, "sent")
        request, = urlopen.call_args.args
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 3.0)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(json.loads(request.data), {"event_id": "match-email:s1:o1", "event_type": "strong_match", "data": {"match_score": 86}})

    def test_failure_is_reported(self) -> None:
        with patch.dict(os.environ, {"N8N_WEBHOOK_URL": "https://n8n.example/webhook/x"}), \
                patch.object(notifications.urllib_request, "urlopen", side_effect=URLError("down")):
            self.assertEqual(notifications.post_to_n8n("company_signup", "e1", {}), "failed")

    def test_unknown_event_type_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            notifications.post_to_n8n("something_else", "e1", {})


class NotifyFallbackTests(unittest.TestCase):
    def test_n8n_success_skips_fallback(self) -> None:
        fallback = MagicMock(return_value="sent")
        with patch.object(notifications, "post_to_n8n", return_value="sent"):
            self.assertEqual(notifications.notify("company_signup", "e1", {}, fallback), "n8n")
        fallback.assert_not_called()

    def test_falls_back_to_smtp_when_n8n_fails_or_is_unset(self) -> None:
        for n8n_status in ("failed", "not_configured"):
            fallback = MagicMock(return_value="sent")
            with patch.object(notifications, "post_to_n8n", return_value=n8n_status):
                self.assertEqual(notifications.notify("company_signup", "e1", {}, fallback), "sent")
            fallback.assert_called_once()

    def test_fallback_error_never_raises(self) -> None:
        with patch.object(notifications, "post_to_n8n", return_value="failed"):
            self.assertEqual(notifications.notify("company_signup", "e1", {}, MagicMock(side_effect=RuntimeError("smtp"))), "failed")


class EventPayloadTests(unittest.TestCase):
    def test_company_signup_goes_to_staff_inbox_on_fallback(self) -> None:
        with patch.dict(os.environ, {"CAREER_CENTER_EMAIL": "staff@example.com", "N8N_WEBHOOK_URL": ""}), \
                patch.object(main, "send_email", return_value="sent") as send_email:
            self.assertEqual(main.notify_company_signup("emp-1", "Demo Tech", "hr@demo.example", "Sara"), "sent")
        self.assertEqual(send_email.call_args.args[0], "staff@example.com")

    def test_company_decision_event(self) -> None:
        with patch.object(notifications, "post_to_n8n", return_value="sent") as post:
            main.notify_company_decision("emp-1", "approved", "Demo Tech", "hr@demo.example", "Sara")
        event_type, event_id, data = post.call_args.args
        self.assertEqual((event_type, event_id), ("company_decision", "company_decision:emp-1:approved"))
        self.assertEqual(data["company_email"], "hr@demo.example")
        self.assertEqual(data["decision"], "approved")

    def test_session_confirmed_uses_local_time(self) -> None:
        with patch.dict(os.environ, {"APP_TIMEZONE": "Asia/Kuala_Lumpur"}), \
                patch.object(notifications, "post_to_n8n", return_value="sent") as post:
            main.notify_session_confirmed("b-1", "Daniel", "daniel@student.example", "CV review", datetime(2027, 1, 4, 6, 0))
        event_type, event_id, data = post.call_args.args
        self.assertEqual(event_type, "session_confirmed")
        self.assertEqual(event_id, "session_confirmed:b-1:2027-01-04T06:00:00")
        self.assertEqual((data["session_date"], data["session_time"]), ("Mon, 4 Jan 2027", "2:00 PM"))


class AppOriginTests(unittest.TestCase):
    def test_links_follow_the_frontend_port(self) -> None:
        token = main.REQUEST_APP_ORIGIN.set(main.trusted_app_origin("http://localhost:3001"))
        try:
            self.assertEqual(main.app_base_url(), "http://localhost:3001")
        finally:
            main.REQUEST_APP_ORIGIN.reset(token)

    def test_untrusted_origin_is_ignored(self) -> None:
        with patch.dict(os.environ, {"APP_BASE_URL": "http://localhost:3000", "CORS_ORIGINS": "http://localhost:3000"}):
            self.assertEqual(main.trusted_app_origin("https://evil.example"), "")
            self.assertEqual(main.app_base_url(), "http://localhost:3000")


if __name__ == "__main__":
    unittest.main()
