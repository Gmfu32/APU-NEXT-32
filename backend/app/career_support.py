"""Career Support bookings: CV reviews and mock interviews.

Career Centre staff post time slots. Students book a staff slot, join the staff
queue when no slot suits them, or send a mock interview request to another
student and propose a time. This module holds the rules that do not need the
database, so they can be tested on their own.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

SERVICES = ("cv_review", "mock_interview")
SLOT_SERVICES = ("cv_review", "mock_interview", "both")
PROVIDERS = ("staff", "peer")
INTERVIEW_TYPES = ("Behavioural", "Technical", "Situational", "Case")
PURPOSES = ("upcoming_interview", "practice")
SLOT_MODES = ("In person", "Online")

STATUSES = ("queued", "pending", "rescheduled", "accepted", "rejected", "completed", "cancelled")
OPEN_STATUSES = ("queued", "pending", "rescheduled", "accepted")
SLOT_HOLDING_STATUSES = ("pending", "rescheduled", "accepted")
TERMINAL_STATUSES = ("rejected", "completed", "cancelled")

SERVICE_LABELS = {"cv_review": "CV review", "mock_interview": "Mock interview"}


class TransitionError(ValueError):
    """Raised when a booking cannot move to the requested status."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_client_time(value: str | None) -> datetime:
    """Parse an ISO time from the browser and return naive UTC.

    Times without an offset are read as UTC, because the frontend always sends
    `Date.toISOString()` values.
    """
    text = str(value or "").strip()
    if not text:
        raise ValueError("Choose a date and time")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("Choose a valid date and time") from error
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed.replace(microsecond=0)


def iso_utc(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.replace(microsecond=0).isoformat() + "Z"


def slot_matches_service(slot_service: str, service: str) -> bool:
    return slot_service == "both" or slot_service == service


def clean_text(value: Any, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def validate_request_details(kind: str, details: dict[str, Any]) -> dict[str, Any]:
    """Check and tidy what the student wrote about the session."""
    purpose = str(details.get("purpose") or "").strip()
    cleaned: dict[str, Any] = {
        "purpose": purpose,
        "company": clean_text(details.get("company"), 120),
        "role": clean_text(details.get("role"), 120),
        "interviewDate": clean_text(details.get("interviewDate"), 20),
        "interviewType": str(details.get("interviewType") or "").strip(),
        "focus": clean_text(details.get("focus"), 120),
        "notes": str(details.get("notes") or "").strip()[:1000],
        "shareCv": bool(details.get("shareCv")),
    }
    if purpose not in PURPOSES:
        raise ValueError("Say whether this is for an upcoming interview or for practice")
    if purpose == "upcoming_interview" and not (cleaned["company"] or cleaned["role"]):
        raise ValueError("Add the company or role you are interviewing for")
    if kind == "mock_interview":
        if cleaned["interviewType"] not in INTERVIEW_TYPES:
            raise ValueError("Choose the type of interview to practise")
    else:
        cleaned["interviewType"] = ""
        cleaned["shareCv"] = True
    return cleaned


def history_entry(status: str, actor: str, note: str = "", at: datetime | None = None, time: datetime | None = None) -> dict[str, Any]:
    entry: dict[str, Any] = {"status": status, "by": actor, "at": iso_utc(at or utc_now())}
    if note:
        entry["note"] = note
    if time is not None:
        entry["time"] = iso_utc(time)
    return entry


def provider_side(provider: str) -> str:
    return "staff" if provider == "staff" else "recipient"


def available_actions(status: str, awaiting: str, provider: str, viewer_side: str) -> list[str]:
    """Which buttons the viewer gets on one booking."""
    if status in TERMINAL_STATUSES:
        return []
    if viewer_side == "requester":
        actions = ["cancel"]
        if status == "rescheduled" and awaiting == "requester":
            actions.insert(0, "accept")
        return actions
    if viewer_side != provider_side(provider):
        return []
    if status == "accepted":
        return ["reschedule", "complete"]
    if status == "queued" and viewer_side == "staff":
        return ["accept", "reschedule", "reject"]
    if status in ("pending", "rescheduled") and awaiting == viewer_side:
        return ["accept", "reschedule", "reject"]
    return []


def apply_transition(
    booking: Any,
    viewer_side: str,
    action: str,
    *,
    actor_name: str,
    new_time: datetime | None = None,
    note: str = "",
    feedback: str = "",
    now: datetime | None = None,
) -> None:
    """Move a booking to its next status and record it on the timeline.

    `booking` needs `status`, `provider`, `scheduled_at`, `data` and `history`.
    Slot capacity is checked by the caller before this is called.
    """
    data = dict(booking.data or {})
    awaiting = str(data.get("awaiting") or "")
    allowed = available_actions(booking.status, awaiting, booking.provider, viewer_side)
    if action not in allowed:
        raise TransitionError("This request can't be changed that way right now")
    now = now or utc_now()
    note = note.strip()[:500]
    history = list(booking.history or [])

    if action == "accept":
        if booking.status == "queued" and new_time is None:
            raise TransitionError("Choose a time slot for this student")
        if new_time is not None:
            booking.scheduled_at = new_time
        if booking.scheduled_at is None:
            raise TransitionError("This request has no agreed time yet")
        if booking.scheduled_at < now:
            raise TransitionError("The agreed time has already passed. Propose a new time instead")
        booking.status = "accepted"
        data["awaiting"] = ""
        history.append(history_entry("accepted", actor_name, note, now, booking.scheduled_at))
    elif action == "reschedule":
        if new_time is None:
            raise TransitionError("Choose the new time to propose")
        if new_time < now:
            raise TransitionError("Choose a time in the future")
        booking.scheduled_at = new_time
        booking.status = "rescheduled"
        data["awaiting"] = "requester"
        history.append(history_entry("rescheduled", actor_name, note, now, new_time))
    elif action == "reject":
        booking.status = "rejected"
        data["awaiting"] = ""
        history.append(history_entry("rejected", actor_name, note, now))
    elif action == "cancel":
        booking.status = "cancelled"
        data["awaiting"] = ""
        history.append(history_entry("cancelled", actor_name, note, now))
    elif action == "complete":
        booking.status = "completed"
        data["awaiting"] = ""
        data["feedback"] = feedback.strip()[:3000]
        history.append(history_entry("completed", actor_name, note, now))
    booking.data = data
    booking.history = history
