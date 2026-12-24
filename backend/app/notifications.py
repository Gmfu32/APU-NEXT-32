"""Platform notification events sent to the n8n "APU NEXT – Platform notifications" workflow.

Each event is POSTed as {"event_id", "event_type", "data"} to N8N_WEBHOOK_URL. n8n skips an
event_id it has already handled, so a retry never emails twice. If the URL is not set or n8n
does not accept the event, the caller's SMTP fallback runs instead, so email keeps working
without n8n.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Callable
from urllib import error as urllib_error
from urllib import request as urllib_request
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

EVENT_TYPES = {"company_signup", "company_decision", "strong_match", "session_confirmed"}

# Demo (sample) accounts use addresses on a domain that cannot receive mail, and no
# email is ever sent to them. "apu-next.demo" is the domain the older seed scripts used.
DEMO_EMAIL_DOMAIN = "demo.apunext.invalid"
DEMO_EMAIL_DOMAINS = (DEMO_EMAIL_DOMAIN, "apu-next.demo")


def is_demo_email(address: str | None) -> bool:
    """True for an address on a demo domain (or a subdomain of one)."""
    domain = str(address or "").strip().lower().rpartition("@")[2]
    return bool(domain) and any(domain == item or domain.endswith(f".{item}") for item in DEMO_EMAIL_DOMAINS)


def post_to_n8n(event_type: str, event_id: str, data: dict[str, Any]) -> str:
    """Send one event to n8n. Returns "sent", "not_configured" or "failed"."""
    if event_type not in EVENT_TYPES:
        raise ValueError(f"Unknown notification event type: {event_type}")
    url = os.getenv("N8N_WEBHOOK_URL", "").strip()
    if not url:
        return "not_configured"
    try:
        timeout = float(os.getenv("N8N_TIMEOUT_SECONDS", "5"))
    except ValueError:
        timeout = 5.0
    body = json.dumps({"event_id": event_id, "event_type": event_type, "data": data}, default=str).encode()
    req = urllib_request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib_request.urlopen(req, timeout=timeout) as response:
            if 200 <= response.status < 300:
                return "sent"
            logger.warning("n8n answered %s for %s", response.status, event_id)
            return "failed"
    except (urllib_error.URLError, TimeoutError, OSError) as error:
        logger.warning("n8n notification failed for %s: %s", event_id, error)
        return "failed"


def notify(
    event_type: str,
    event_id: str,
    data: dict[str, Any],
    fallback: Callable[[], str] | None = None,
    recipient_email: str | None = None,
    recipient_is_demo: bool = False,
) -> str:
    """Send through n8n, and fall back to the existing SMTP email if n8n is unset or fails.

    Returns "n8n" when n8n accepted the event, otherwise the fallback's status
    ("sent", "not_configured" or "failed"), or the n8n status when there is no fallback.
    Returns "skipped_demo", sending nothing at all, when the event is about a demo
    (sample) account: neither n8n nor SMTP ever emails one.
    """
    if recipient_is_demo or is_demo_email(recipient_email):
        logger.info("Skipped %s: it is about a demo account", event_id)
        return "skipped_demo"
    status = post_to_n8n(event_type, event_id, data)
    if status == "sent":
        return "n8n"
    if fallback is None:
        return status
    try:
        return fallback()
    except Exception:  # never let a notification break the request that triggered it
        logger.exception("SMTP fallback failed for %s", event_id)
        return "failed"


def local_date_time(value: datetime | None) -> tuple[str, str]:
    """Format a stored UTC time as ("Mon, 4 Jan 2027", "2:00 PM") in APP_TIMEZONE."""
    if value is None:
        return "", ""
    zone_name = os.getenv("APP_TIMEZONE", "Asia/Kuala_Lumpur")
    try:
        zone = ZoneInfo(zone_name)
    except Exception:
        zone = ZoneInfo("Asia/Kuala_Lumpur")
    aware = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    local = aware.astimezone(zone)
    hour = local.strftime("%I").lstrip("0") or "12"
    return f"{local.strftime('%a')}, {local.day} {local.strftime('%b %Y')}", f"{hour}:{local.strftime('%M %p')}"
