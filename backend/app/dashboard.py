"""Career Centre dashboard: small helpers that sort records into the groups the
dashboard counts and filters by. They do not touch the database, so they can be
tested on their own."""
from __future__ import annotations

from typing import Any

STRONG_MATCH_SCORE = 80

# The staff Learning Resources page shows four categories; "guides" and
# "skills" share the "Skills & guides" tile there, so they share one here too.
RESOURCE_GROUPS = {
    "videos": "Videos",
    "news": "News & insights",
    "events": "Events & courses",
    "guides": "Skills & guides",
    "skills": "Skills & guides",
}

WAITING_BOOKING_STATUSES = ("queued", "pending", "rescheduled")


def opportunity_source(data: dict[str, Any]) -> str:
    """Which channel a listing came in through."""
    label = str(data.get("sourceLabel") or "")
    source_type = str(data.get("sourceType") or "").lower()
    if source_type == "careerjet" or label.startswith("Careerjet"):
        return "CareerJet"
    if source_type == "web_search" or label.startswith(("Exa", "Web Search")):
        return "Exa"
    if data.get("postedByEmployer") or label.startswith("Employer listing"):
        return "Employer"
    return "Career Centre"


def location_label(value: Any) -> str:
    """Shorten "Kuala Lumpur, Malaysia" style text to its first part for filters."""
    text = " ".join(str(value or "").split())
    if not text:
        return "Not stated"
    first = text.split(",")[0].strip()
    return first[:60] or "Not stated"


def resource_group(category: Any) -> str:
    return RESOURCE_GROUPS.get(str(category or ""), "Other")


def booking_stage(status: str) -> str:
    """Group a Career Support booking status into what the dashboard shows."""
    if status in WAITING_BOOKING_STATUSES:
        return "Waiting"
    if status == "accepted":
        return "Confirmed"
    if status == "completed":
        return "Done"
    return "Closed"


def home_country(profile: dict[str, Any]) -> str:
    return " ".join(str(profile.get("homeCountry") or "").split())[:80]
