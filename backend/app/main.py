"""APU NEXT API: account access, student profiles, opportunity matching and requests."""
import base64
import contextvars
import hashlib
import hmac
import html
import ipaddress
import json
import logging
import os
import smtplib
import re
import secrets
import ssl
import unicodedata
import uuid
from urllib import error as urllib_error
from urllib.parse import urlencode, urlparse
from urllib import request as urllib_request
from email.message import EmailMessage
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import Boolean, DateTime, Float, Integer, JSON, String, Text, create_engine, false, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from .programmes import PROGRAMMES, get_programme, infer_programme_id
from . import assistant_service
from . import learning_discovery
from . import career_support
from . import notifications
from . import dashboard

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")
from . import web_search_discovery

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./apu_next.db")
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("sqlite:///./"):
    DATABASE_URL = f"sqlite:///{(BACKEND_DIR / DATABASE_URL.removeprefix('sqlite:///./')).resolve()}"
engine_options: dict[str, Any] = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False}
engine = create_engine(DATABASE_URL, **engine_options)
configured_auth_secret = os.getenv("AUTH_SECRET", "").strip()
if configured_auth_secret == "replace-with-a-long-random-secret-before-deployment":
    configured_auth_secret = ""
AUTH_SECRET = configured_auth_secret or secrets.token_urlsafe(48)
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "./uploads")).resolve()
EVENT_QR_PATH = BACKEND_DIR / "assets" / "event-qr.webp"
CAREERJET_API_URL = "https://search.api.careerjet.net/v4/query"
LOGGER = logging.getLogger(__name__)
BACKEND_PUBLIC_IP: str | None = None


def detect_backend_public_ip() -> str | None:
    try:
        request = urllib_request.Request("https://api.ipify.org", headers={"User-Agent": "APU-NEXT-IP-Check/1.0"})
        with urllib_request.urlopen(request, timeout=4) as response:
            value = response.read(80).decode("ascii", "ignore").strip()
        address = ipaddress.ip_address(value)
        return value if address.is_global else None
    except (urllib_error.URLError, TimeoutError, OSError, UnicodeDecodeError, ValueError):
        return None


def refresh_careerjet_ip_status() -> dict[str, Any]:
    global BACKEND_PUBLIC_IP
    BACKEND_PUBLIC_IP = detect_backend_public_ip()
    configured_ip = os.getenv("CAREERJET_USER_IP", "").strip()
    matches = bool(BACKEND_PUBLIC_IP and configured_ip and BACKEND_PUBLIC_IP == configured_ip)
    if BACKEND_PUBLIC_IP and BACKEND_PUBLIC_IP != configured_ip:
        LOGGER.warning("CareerJet public IP mismatch: backend public IP %s differs from CAREERJET_USER_IP.", BACKEND_PUBLIC_IP)
    message = (
        f"Your public IP is {BACKEND_PUBLIC_IP}. Update it in your CareerJet account and CAREERJET_USER_IP."
        if BACKEND_PUBLIC_IP and BACKEND_PUBLIC_IP != configured_ip
        else None
    )
    return {"publicIp": BACKEND_PUBLIC_IP, "matchesConfigured": matches, "message": message}


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(20))
    password_salt: Mapped[str] = mapped_column(String(64))
    password_hash: Mapped[str] = mapped_column(String(128))
    employer_profile: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    approval_status: Mapped[str] = mapped_column(String(20), default="Approved")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class Student(Base):
    __tablename__ = "students"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    cv_file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cv_file_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class OpportunityRecord(Base):
    __tablename__ = "opportunities"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    status: Mapped[str] = mapped_column(String(30), default="Approved")
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class Match(Base):
    __tablename__ = "matches"
    id: Mapped[str] = mapped_column(String(200), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(80), index=True)
    opportunity_id: Mapped[str] = mapped_column(String(100), index=True)
    score: Mapped[int] = mapped_column(Integer)
    components: Mapped[dict[str, int]] = mapped_column(JSON)
    reasons: Mapped[list[str]] = mapped_column(JSON)
    response: Mapped[str | None] = mapped_column(String(30), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class StudentApplication(Base):
    __tablename__ = "student_applications"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(80), index=True)
    opportunity_id: Mapped[str] = mapped_column(String(100), index=True)
    status: Mapped[str] = mapped_column(String(30), default="Submitted")
    note: Mapped[str] = mapped_column(Text, default="")
    cv_share_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    applied_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class ApprovalEvent(Base):
    __tablename__ = "approval_history"
    id: Mapped[str] = mapped_column(String(200), primary_key=True)
    opportunity_id: Mapped[str] = mapped_column(String(100), index=True)
    action: Mapped[str] = mapped_column(String(30))
    actor: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class WebSearchRun(Base):
    __tablename__ = "web_search_runs"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(80), index=True)
    program: Mapped[str] = mapped_column(String(100))
    location: Mapped[str] = mapped_column(String(100))
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    queries: Mapped[list[str]] = mapped_column(JSON, default=list)
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    filtered_out: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False)
    limit_reached: Mapped[bool] = mapped_column(Boolean, default=False)
    date_window: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    provider: Mapped[str] = mapped_column(String(20), default="exa")
    estimated_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_results: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    content_fetches_used: Mapped[int] = mapped_column(Integer, default=0)
    processed_result_count: Mapped[int] = mapped_column(Integer, default=0)
    search_result_count: Mapped[int] = mapped_column(Integer, default=0)
    valid_result_count: Mapped[int] = mapped_column(Integer, default=0)
    imported_count: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list[str]] = mapped_column(JSON, default=list)
    stage: Mapped[str] = mapped_column(String(30), default="queued")
    progress_events: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CareerRequest(Base):
    __tablename__ = "career_requests"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(80), index=True)
    request_type: Mapped[str] = mapped_column(String(30), index=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    uploaded_file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    uploaded_file_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CareerSupportSlot(Base):
    __tablename__ = "career_support_slots"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    staff_id: Mapped[str] = mapped_column(String(80), index=True)
    service: Mapped[str] = mapped_column(String(30), index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=30)
    mode: Mapped[str] = mapped_column(String(20), default="In person")
    location: Mapped[str] = mapped_column(String(300), default="")
    capacity: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class CareerSupportBooking(Base):
    __tablename__ = "career_support_bookings"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    provider: Mapped[str] = mapped_column(String(20), index=True)
    requester_id: Mapped[str] = mapped_column(String(80), index=True)
    recipient_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    staff_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    slot_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class LearningResource(Base):
    __tablename__ = "learning_resources"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    status: Mapped[str] = mapped_column(String(30), default="Draft", index=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(String(80), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class LearningResourceDiscoveryRun(Base):
    __tablename__ = "learning_resource_discovery_runs"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(80), index=True)
    programme: Mapped[str] = mapped_column(String(100))
    location: Mapped[str] = mapped_column(String(100))
    topic: Mapped[str] = mapped_column(String(120), default="")
    queries: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    category_attempts: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    raw_results: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    filtered_out: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    errors: Mapped[list[str]] = mapped_column(JSON, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class InternshipReport(Base):
    __tablename__ = "internship_reports"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(80), index=True)
    phase: Mapped[str] = mapped_column(String(10), index=True)
    status: Mapped[str] = mapped_column(String(30), default="Draft")
    note: Mapped[str] = mapped_column(Text, default="")
    reviewer_comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class InternshipReportFile(Base):
    __tablename__ = "internship_report_files"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    report_id: Mapped[str] = mapped_column(String(80), index=True)
    requirement_id: Mapped[str] = mapped_column(String(80))
    file_name: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="Draft")
    reviewer_comment: Mapped[str] = mapped_column(Text, default="")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class CommunityPost(Base):
    __tablename__ = "community_posts"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    author_id: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    replies: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class CommunityMessage(Base):
    __tablename__ = "community_messages"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    sender_id: Mapped[str] = mapped_column(String(80), index=True)
    recipient_id: Mapped[str] = mapped_column(String(80), index=True)
    body: Mapped[str] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), index=True)


class ProfilePayload(BaseModel):
    profile: dict[str, Any]


class EmployerProfilePayload(BaseModel):
    profile: dict[str, Any]


class OpportunityPayload(BaseModel):
    opportunity: dict[str, Any]


class OpportunityDecisionPayload(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")


class CareerjetDiscoveryPayload(BaseModel):
    programme_id: str = Field(min_length=1, max_length=100)
    location: str = Field(min_length=2, max_length=100)
    skills: list[str] = Field(default_factory=list, max_length=10)
    page: int = Field(default=1, ge=1, le=50)


class LearningResourcePayload(BaseModel):
    resource: dict[str, Any]
    status: str = Field(default="Draft", pattern="^(Draft|Pending Review)$")


class LearningResourceStatusPayload(BaseModel):
    status: str = Field(pattern="^(Draft|Pending Review|Published|Hidden)$")


class YouTubeResourceSearchPayload(BaseModel):
    programme: str = Field(min_length=2, max_length=100)
    location: str = Field(min_length=2, max_length=100)
    topic: str = Field(default="", max_length=120)


class NewsResourceSearchPayload(BaseModel):
    programme: str = Field(min_length=2, max_length=100)
    location: str = Field(min_length=2, max_length=100)
    topic: str = Field(default="", max_length=120)


class YouTubeSummaryItem(BaseModel):
    videoId: str = Field(min_length=1, max_length=30)
    sentence: str = Field(min_length=1, max_length=320)


class YouTubeSummaryBatch(BaseModel):
    summaries: list[YouTubeSummaryItem] = Field(max_length=8)


class NewsRelevanceItem(BaseModel):
    index: int = Field(ge=0, le=7)
    relevant: bool
    reason: str = Field(min_length=1, max_length=240)
    sentence: str = Field(min_length=1, max_length=320)


class NewsRelevanceBatch(BaseModel):
    items: list[NewsRelevanceItem] = Field(max_length=8)


class WebSearchDiscoveryPayload(BaseModel):
    program: str = Field(min_length=2, max_length=100)
    location: str = Field(min_length=2, max_length=100)
    skills: list[str] = Field(default_factory=list, max_length=20)


class WebSearchImportPayload(BaseModel):
    run_id: str = Field(min_length=1, max_length=80)
    result_index: int = Field(ge=0, le=19)


class CareerjetImportPayload(BaseModel):
    programme_id: str = Field(min_length=1, max_length=100)
    job: dict[str, Any]


class CareerjetDecisionPayload(BaseModel):
    action: str = Field(pattern="^(approve|reject|archive)$")
    reason: str = Field(default="", max_length=1000)


class StudentApplicationPayload(BaseModel):
    note: str = Field(default="", max_length=2000)
    share_cv: bool = False


class ApplicationStatusPayload(BaseModel):
    status: str = Field(pattern="^(Under Review|Shortlisted|Interview|Rejected|Placed)$")


class EmployerDecisionPayload(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")


class ResponsePayload(BaseModel):
    response: str = Field(pattern="^(interested|passed)$")


class CareerRequestEmailPayload(BaseModel):
    action: str = Field(pattern="^(event_interest|mock_interview|cv_review)$")


class CareerSupportSlotPayload(BaseModel):
    service: str = Field(pattern="^(cv_review|mock_interview|both)$")
    starts_at: str = Field(alias="startsAt")
    duration_minutes: int = Field(default=30, alias="durationMinutes", ge=15, le=120)
    mode: str = Field(default="In person", pattern="^(In person|Online)$")
    location: str = Field(default="", max_length=300)
    capacity: int = Field(default=1, ge=1, le=10)
    repeat_weeks: int = Field(default=0, alias="repeatWeeks", ge=0, le=8)


class CareerSupportBookingPayload(BaseModel):
    kind: str = Field(pattern="^(cv_review|mock_interview)$")
    provider: str = Field(default="staff", pattern="^(staff|peer)$")
    slot_id: str | None = Field(default=None, alias="slotId")
    join_queue: bool = Field(default=False, alias="joinQueue")
    availability: str = Field(default="", max_length=300)
    peer_id: str | None = Field(default=None, alias="peerId")
    proposed_time: str | None = Field(default=None, alias="proposedTime")
    details: dict[str, Any] = Field(default_factory=dict)


class CareerSupportActionPayload(BaseModel):
    action: str = Field(pattern="^(accept|reschedule|reject|cancel|complete)$")
    slot_id: str | None = Field(default=None, alias="slotId")
    proposed_time: str | None = Field(default=None, alias="proposedTime")
    note: str = Field(default="", max_length=500)
    feedback: str = Field(default="", max_length=3000)


class AuthPayload(BaseModel):
    email: str
    password: str = Field(min_length=8)
    name: str | None = None
    role: str | None = None
    staff_code: str | None = None
    programme_id: str | None = None


class CommunityPostPayload(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)


class CommunityReplyPayload(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class CommunityMessagePayload(BaseModel):
    recipient_id: str
    body: str = Field(min_length=1, max_length=5000)


class InternshipReportReviewPayload(BaseModel):
    status: str = Field(pattern="^(Approved|Changes Requested)$")
    comment: str = Field(default="", max_length=5000)


class AssistantHistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=2500)


class AssistantQuestionPayload(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[AssistantHistoryMessage] = Field(default_factory=list, max_length=8)


app = FastAPI(title="APU NEXT Career API", version="1.0.0")
LEARNING_RESOURCE_IMAGE_DIR = UPLOAD_DIR / "learning-resource-images"
LEARNING_RESOURCE_IMAGE_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/learning-resource-images", StaticFiles(directory=str(LEARNING_RESOURCE_IMAGE_DIR)), name="learning-resource-images")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(","),
    allow_origin_regex=os.getenv("CORS_ORIGIN_REGEX", r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Authorization", "Content-Type"],
)
bearer = HTTPBearer(auto_error=False)

# The frontend address that made the current request, so email links follow whatever port the
# app runs on (3000, 3001, ...). Only origins the CORS settings already allow are trusted.
REQUEST_APP_ORIGIN: contextvars.ContextVar[str] = contextvars.ContextVar("request_app_origin", default="")


def trusted_app_origin(origin: str) -> str:
    origin = (origin or "").strip().rstrip("/")
    if not origin:
        return ""
    allowed = [item.strip().rstrip("/") for item in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",") if item.strip()]
    pattern = os.getenv("CORS_ORIGIN_REGEX", r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$")
    if origin in allowed or (pattern and re.fullmatch(pattern, origin)):
        return origin
    return ""


@app.middleware("http")
async def remember_app_origin(request: Request, call_next: Any) -> Any:
    REQUEST_APP_ORIGIN.set(trusted_app_origin(request.headers.get("origin", "")))
    return await call_next(request)

KNOWLEDGE_PATH = BACKEND_DIR / "knowledge" / "apu_internship_documents.txt"


def b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def send_email(to_email: str, subject: str, body: str, reply_to: str | None = None, attachment_path: str | None = None) -> str:
    host, username, password = os.getenv("SMTP_HOST", "smtp.gmail.com"), os.getenv("SMTP_USERNAME", ""), os.getenv("SMTP_PASSWORD", "")
    sender = os.getenv("EMAIL_FROM", username)
    if notifications.is_demo_email(to_email):
        return "skipped_demo"  # demo accounts never get email
    if not (host and username and password and sender):
        return "not_configured"
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = sender, to_email, subject
    if reply_to:
        message["Reply-To"] = reply_to
    message.set_content(body)
    if attachment_path and Path(attachment_path).is_file():
        import mimetypes
        content_type, _ = mimetypes.guess_type(attachment_path)
        major, minor = (content_type or "application/octet-stream").split("/", 1)
        message.add_attachment(Path(attachment_path).read_bytes(), maintype=major, subtype=minor, filename=Path(attachment_path).name)
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=20) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(username, password)
            server.send_message(message)
        return "sent"
    except Exception:
        return "failed"


def issue_token(account: Account) -> str:
    claims = {"sub": account.id, "exp": int((datetime.now(timezone.utc) + timedelta(days=7)).timestamp())}
    payload = b64(json.dumps(claims, separators=(",", ":")).encode())
    signature = b64(hmac.new(AUTH_SECRET.encode(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{signature}"


def current_account(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Account:
    if not credentials:
        raise HTTPException(401, "Sign in is required")
    try:
        payload, signature = credentials.credentials.split(".", 1)
        expected = b64(hmac.new(AUTH_SECRET.encode(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("invalid signature")
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if int(claims["exp"]) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("expired token")
    except Exception as error:
        raise HTTPException(401, "Session is invalid or has expired") from error
    with Session(engine) as db:
        account = db.get(Account, claims.get("sub"))
        if not account:
            raise HTTPException(401, "Account no longer exists")
        if account.role == "employer" and account.approval_status != "Approved":
            message = "Your company registration is awaiting Career Centre approval." if account.approval_status == "Pending" else "Your company registration was rejected by the Career Centre."
            raise HTTPException(403, message)
        db.expunge(account)
        return account


def require_role(*roles: str):
    def check(account: Account = Depends(current_account)) -> Account:
        if account.role not in roles:
            raise HTTPException(403, "Your account cannot perform this action")
        return account
    return check


def account_result(account: Account) -> dict[str, Any]:
    return {"token": issue_token(account), "user": {"id": account.id, "name": account.name, "email": account.email, "role": account.role, "subtitle": {"student": "Student", "admin": "Career Centre", "employer": "Employer"}[account.role], "initials": "".join(part[0] for part in account.name.split()[:2]).upper(), "verifiedEmail": False}, "approvalStatus": account.approval_status}


MATCH_SKILL_ALIASES = {
    "javascript": ["javascript", "js", "ecmascript"], "react": ["react", "reactjs", "react.js"],
    "python": ["python", "py"], "node.js": ["node.js", "nodejs", "node js"],
    "sql": ["sql", "mysql", "postgresql", "postgres", "sqlite"],
    "power bi": ["power bi", "powerbi", "microsoft power bi"], "excel": ["excel", "ms excel", "microsoft excel", "spreadsheet"],
    "machine learning": ["machine learning", "ml", "scikit-learn", "scikit learn", "sklearn"],
    "data analysis": ["data analysis", "data analytics", "analytics", "data analyst"],
    "communication": ["communication", "presentation", "public speaking"],
    "ui ux": ["ui ux", "ui/ux", "user experience", "user interface"],
}
_NON_WORD = re.compile(r"[^a-z0-9+#./\s-]")
_JOINERS = re.compile(r"[./-]+")
_SPACES = re.compile(r"\s+")


@lru_cache(maxsize=65536)
def _norm_text(text: str) -> str:
    # Same steps as normalize() in src/services/matching.ts, accents included.
    text = "".join(char for char in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(char))
    text = _NON_WORD.sub(" ", text)
    text = _JOINERS.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def norm(value: Any) -> str:
    return _norm_text(str(value))


# The first alias key whose normalised aliases include a given text, as canonical() checked in order.
_ALIAS_KEY_BY_TEXT: dict[str, str] = {}
for _key, _values in MATCH_SKILL_ALIASES.items():
    for _alias in _values:
        _ALIAS_KEY_BY_TEXT.setdefault(norm(_alias), _key)


def canonical(value: Any) -> str:
    text = norm(value)
    return _ALIAS_KEY_BY_TEXT.get(text, text)


def match_score(profile: dict[str, Any], opp: dict[str, Any]) -> dict[str, Any] | None:
    if opp.get("approvalStatus") not in (None, "Approved") or profile.get("openToMatches") is False:
        return None
    try:
        if opp.get("deadline") and date.fromisoformat(str(opp["deadline"])[:10]) < date.today():
            return None
    except ValueError:
        pass

    student_text = " ".join([
        str(profile.get("bio", "")), *map(str, profile.get("skills", [])), *map(str, profile.get("careerInterests", [])),
        *[str(value) for project in profile.get("projects", []) for value in [project.get("title", ""), project.get("summary", ""), *project.get("techStack", [])]],
        *[str(value) for experience in profile.get("workExperience", []) for value in [experience.get("role", ""), experience.get("summary", ""), experience.get("organization", "")]],
    ])
    required = list(dict.fromkeys(canonical(skill) for skill in opp.get("skills", []) if norm(skill)))
    skill_text = norm(student_text)
    profile_skills = {canonical(skill) for skill in [*profile.get("skills", []), *profile.get("careerInterests", [])]}
    matched = [skill for skill in required if skill in profile_skills or norm(skill) in skill_text]
    missing = [skill for skill in required if skill not in matched]
    coverage = len(matched) / len(required) if required else 0
    # Round halves up, like Math.round in the browser, so both show the same score.
    skills_score = int(35 + 35 * coverage + 0.5) if required and matched else (25 if not required else 0)

    targets = [norm(opp.get("degreeTarget", "")), *[norm(item) for item in opp.get("eligibleMajors", [])]]
    targets = [value for value in targets if value]
    program_text = norm(f"{profile.get('degree', '')} {profile.get('major', '')}")
    generic = any("all programme" in value or "all program" in value or "related discipline" in value or "any programme" in value for value in targets)
    program_match = not targets or generic or bool(program_text) and any(value in program_text or program_text in value or any(word in program_text for word in value.split() if len(word) > 3) for value in targets)
    program_score = 15 if program_match else 5

    places = [norm(value) for value in profile.get("preferredLocations", []) if norm(value)]
    job_place = norm(opp.get("location", ""))
    location_match = not places or not job_place or any(place in job_place or job_place in place for place in places)
    location_score = 10 if location_match else 4

    try:
        starts = [date.fromisoformat(str(value)[:10]) if value else None for value in [profile.get("internshipStartDate"), profile.get("internshipEndDate"), opp.get("internshipStartDate"), opp.get("internshipEndDate")]]
        dates_known = all(starts)
        date_match = bool(dates_known and starts[0] <= starts[3] and starts[1] >= starts[2])
    except (ValueError, TypeError):
        dates_known, date_match = False, False
    timing_score = 5 if date_match else (1 if dates_known else 3)
    score = min(100, skills_score + program_score + location_score + timing_score)
    return {"score": score, "components": {"skills": skills_score, "programme": program_score, "location": location_score, "timing": timing_score}, "matchedSkills": matched, "missingSkills": missing,
            "reasons": [f"{len(matched)}/{len(required)} listing keywords found" + (f": {', '.join(matched)}" if matched else "") + (f"; still to develop: {', '.join(missing)}" if missing else ""), "Your programme appears eligible" if program_match else "Programme eligibility may need Career Centre review", "Location fits your preferences or no preference was set" if location_match else "Location differs from your preferred locations", "Your placement dates overlap the listing" if date_match else "Add or review your placement dates"]}


def is_career_centre_listing(data: dict[str, Any]) -> bool:
    return str(data.get("sourceLabel", "")).startswith("Career Centre")


def run_later(background_tasks: BackgroundTasks | None, func: Any, *args: Any) -> None:
    """Send a notification after the response; outside a request (tests, scripts) skip it."""
    if isinstance(background_tasks, BackgroundTasks):
        background_tasks.add_task(func, *args)


def app_base_url() -> str:
    """The frontend that made this request, otherwise APP_BASE_URL, otherwise localhost:3000."""
    return REQUEST_APP_ORIGIN.get() or os.getenv("APP_BASE_URL", "").strip().rstrip("/") or "http://localhost:3000"


def employer_company_name(employer: Account) -> str:
    return str((employer.employer_profile or {}).get("companyName") or employer.name)


def notify_company_signup(employer_id: str, company_name: str, company_email: str, contact_name: str) -> str:
    staff_email = os.getenv("CAREER_CENTER_EMAIL", "").strip()
    portal_url = app_base_url()

    def smtp_fallback() -> str:
        if not staff_email:
            return "not_configured"
        return send_email(staff_email, f"APU NEXT | New company waiting for approval: {company_name}", f"Hi Career Centre team,\n\n{company_name} has just signed up on APU NEXT and is waiting for approval.\nContact: {contact_name} ({company_email})\n\nOpen the Career Centre portal and go to Company registrations to approve or reject it: {portal_url}\n\nAPU NEXT")

    return notifications.notify(
        "company_signup",
        f"company_signup:{employer_id}",
        {"company_name": company_name, "company_email": company_email, "contact_name": contact_name, "portal_url": portal_url},
        fallback=smtp_fallback,
        recipient_is_demo=notifications.is_demo_email(company_email),
    )


def notify_company_decision(employer_id: str, decision: str, company_name: str, company_email: str, contact_name: str, recipient_is_demo: bool = False) -> str:
    portal_url = app_base_url()
    if decision == "approved":
        subject, body = "APU NEXT | Your employer account is approved", f"Hi {contact_name},\n\nGood news: the APU Career Centre has approved {company_name} on APU NEXT. You can sign in now and post your internships: {portal_url}\n\nAPU Career Centre"
    else:
        subject, body = "APU NEXT | Update on your employer registration", f"Hi {contact_name},\n\nThank you for registering {company_name} on APU NEXT. After review, the APU Career Centre was not able to approve the account this time.\n\nIf you think this is a mistake, you can reply to this email and the Career Centre will take another look.\n\nAPU Career Centre"
    return notifications.notify(
        "company_decision",
        f"company_decision:{employer_id}:{decision}",
        {"decision": decision, "company_name": company_name, "company_email": company_email, "contact_name": contact_name, "portal_url": portal_url},
        fallback=lambda: send_email(company_email, subject, body),
        recipient_email=company_email,
        recipient_is_demo=recipient_is_demo,
    )


def notify_session_confirmed(booking_id: str, student_name: str, student_email: str, session_type: str, scheduled_at: datetime | None, recipient_is_demo: bool = False) -> str:
    session_date, session_time = notifications.local_date_time(scheduled_at)
    return notifications.notify(
        "session_confirmed",
        f"session_confirmed:{booking_id}:{scheduled_at.isoformat() if scheduled_at else ''}",
        {"student_name": student_name, "student_email": student_email, "session_type": session_type, "session_date": session_date, "session_time": session_time},
        fallback=lambda: send_email(student_email, f"APU NEXT | Your Career Support session is confirmed: {session_date} at {session_time}", f"Hi {student_name},\n\nYour Career Support session is confirmed.\n\nSession: {session_type}\nDate: {session_date}\nTime: {session_time}\n\nYou can see it under My Requests in APU NEXT. If you can no longer make it, please let the Career Centre know.\n\nAPU Career Centre"),
        recipient_email=student_email,
        recipient_is_demo=recipient_is_demo,
    )


def notify_student_match(db: Session, student_id: str, opportunity: dict[str, Any], score: int) -> str:
    event_id = f"match-email:{student_id}:{opportunity.get('id')}"
    if db.get(ApprovalEvent, event_id):
        return "already_sent"
    account = db.get(Account, student_id)
    if not account:
        return "no_account"
    if account.is_demo or notifications.is_demo_email(account.email):
        return "skipped_demo"  # demo students match like real ones but are never emailed
    link = f"{app_base_url()}/?page=opportunities&opportunity={opportunity.get('id')}"
    status = notifications.notify(
        "strong_match",
        event_id,
        {"student_name": account.name, "student_email": account.email, "internship_title": opportunity.get("title", "Internship"), "company_name": opportunity.get("company", "the listed company"), "match_score": score, "portal_url": link},
        recipient_email=account.email,
        fallback=lambda: send_email(account.email, f"APU NEXT | Strong internship match: {opportunity.get('title', 'Opportunity')}", f"Hi {account.name},\n\nAn approved internship opportunity has a {score}% profile fit.\n\n{opportunity.get('title', 'Internship')} at {opportunity.get('company', 'the listed company')}\nOpen your APU NEXT matches: {link}\n\nReview the listing and apply directly through the company’s official page. This is a profile relevance suggestion, not a guarantee of selection."),
    )
    if status in ("sent", "n8n"):
        db.add(ApprovalEvent(id=event_id, opportunity_id=str(opportunity.get("id")), action="match_email_sent", actor=student_id))
    return status


NO_MATCH_COMPONENTS = {"skills": 0, "programme": 0, "location": 0, "timing": 0}


def _set_match(row: "Match", score: int, components: dict[str, Any], reasons: list[str]) -> None:
    # Only touch a row whose values change, so an unchanged match writes nothing.
    if row.score != score:
        row.score = score
    if row.components != components:
        row.components = components
    if row.reasons != reasons:
        row.reasons = reasons


def recompute(db: Session, student_id: str, approved: list["OpportunityRecord"] | None = None, existing_rows: list["Match"] | None = None) -> None:
    student = db.get(Student, student_id)
    if not student:
        return
    if existing_rows is None:
        existing_rows = db.scalars(select(Match).where(Match.student_id == student_id)).all()
    existing = {row.opportunity_id: row for row in existing_rows}
    if approved is None:
        approved = db.scalars(select(OpportunityRecord).where(OpportunityRecord.status == "Approved")).all()
    approved_ids: set[str] = set()
    for opp in approved:
        approved_ids.add(opp.id)
        result = match_score(student.data, opp.data)
        row = existing.get(opp.id)
        if result and result["score"] >= 80:
            if row is None:
                row = Match(id=f"{student_id}:{opp.id}", student_id=student_id, opportunity_id=opp.id, response=None, is_demo=bool(student.is_demo or opp.is_demo))
                db.add(row)
                existing[opp.id] = row
            _set_match(row, result["score"], result["components"], result["reasons"])
        elif row:
            _set_match(row, 0, dict(NO_MATCH_COMPONENTS), ["No longer meets current matching criteria"])
    for opportunity_id, row in existing.items():
        if opportunity_id not in approved_ids:
            _set_match(row, 0, dict(NO_MATCH_COMPONENTS), ["Opportunity is no longer published"])


def refresh_all_matches(db: Session) -> None:
    """Work out every student's matches again, as a student's own Matches page does.

    Staff pages count matches from the stored rows; refreshing them first means a
    listing whose deadline passed, or a profile that changed, gives the same count
    on the staff pages as on the student's own pages. Students, listings and
    matches are each read once, and only changed rows are written.
    """
    students = db.scalars(select(Student)).all()
    approved = db.scalars(select(OpportunityRecord).where(OpportunityRecord.status == "Approved")).all()
    rows_by_student: dict[str, list[Match]] = {}
    for row in db.scalars(select(Match)).all():
        rows_by_student.setdefault(row.student_id, []).append(row)
    for student in students:
        recompute(db, student.id, approved, rows_by_student.get(student.id, []))
    db.flush()


DEMO_FLAG_TABLES = (
    "accounts", "students", "opportunities", "matches", "student_applications", "career_support_slots", "career_support_bookings", "learning_resources",
    "approval_history", "internship_reports", "internship_report_files", "community_posts", "community_messages",
)


@app.on_event("startup")
def initialize_database() -> None:
    refresh_careerjet_ip_status()
    ensure_database_columns()


def ensure_database_columns() -> None:
    """Create missing tables and, on SQLite, add columns older local databases lack."""
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(students)").fetchall()} if DATABASE_URL.startswith("sqlite") else set()
        if DATABASE_URL.startswith("sqlite"):
            if "cv_file_name" not in columns:
                connection.exec_driver_sql("ALTER TABLE students ADD COLUMN cv_file_name VARCHAR(255)")
            if "cv_file_path" not in columns:
                connection.exec_driver_sql("ALTER TABLE students ADD COLUMN cv_file_path TEXT")
        if DATABASE_URL.startswith("sqlite"):
            account_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(accounts)").fetchall()}
            if "employer_profile" not in account_columns:
                connection.exec_driver_sql("ALTER TABLE accounts ADD COLUMN employer_profile JSON")
            if "approval_status" not in account_columns:
                connection.exec_driver_sql("ALTER TABLE accounts ADD COLUMN approval_status VARCHAR(20) DEFAULT 'Approved'")
            report_file_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(internship_report_files)").fetchall()}
            if "status" not in report_file_columns:
                connection.exec_driver_sql("ALTER TABLE internship_report_files ADD COLUMN status VARCHAR(30) DEFAULT 'Draft'")
            if "reviewer_comment" not in report_file_columns:
                connection.exec_driver_sql("ALTER TABLE internship_report_files ADD COLUMN reviewer_comment TEXT DEFAULT ''")
    with engine.begin() as connection:
        # Sample (demo) records are kept apart from real ones with an is_demo flag.
        # Only the seed scripts set it; real ids are random UUIDs and never start with "demo-".
        if DATABASE_URL.startswith("sqlite"):
            for table in DEMO_FLAG_TABLES:
                table_columns = {row[1] for row in connection.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()}
                if "is_demo" not in table_columns:
                    connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN is_demo BOOLEAN NOT NULL DEFAULT 0")
                    connection.exec_driver_sql(f"UPDATE {table} SET is_demo = 1 WHERE id LIKE 'demo-%'")
    with Session(engine) as db:
        for student in db.scalars(select(Student)).all():
            if student.data.get("programmeId"):
                continue
            programme_id = infer_programme_id(str(student.data.get("degree") or ""), str(student.data.get("major") or ""))
            if programme_id:
                student.data = {**student.data, "programmeId": programme_id}
        db.commit()


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    with engine.connect() as connection:
        connection.exec_driver_sql("SELECT 1")
    return {"status": "ok", "database": "connected"}


@app.get("/api/v1/programmes")
def list_programmes() -> list[dict[str, Any]]:
    return [dict(programme) for programme in PROGRAMMES if programme["active"]]


@app.post("/api/v1/auth/register", status_code=201)
def register(payload: AuthPayload, background_tasks: BackgroundTasks = None) -> dict[str, Any]:  # type: ignore[assignment]
    role = payload.role or "student"
    if role not in {"student", "employer", "admin"}:
        raise HTTPException(422, "Choose a valid account type")
    programme = get_programme(payload.programme_id)
    if role == "student" and not programme:
        raise HTTPException(422, "Choose a programme from the APU programme catalogue")
    if role != "student" and payload.programme_id:
        raise HTTPException(422, "Only student registration accepts an academic programme")
    if role == "admin":
        expected_code = os.getenv("CAREER_STAFF_INVITE_CODE", "")
        if expected_code == "choose-a-private-career-centre-invite-code":
            expected_code = ""
        if not expected_code or not hmac.compare_digest(payload.staff_code or "", expected_code):
            raise HTTPException(403, "Career Centre staff registration requires the configured invite code")
    email = payload.email.strip().lower()
    if "@" not in email:
        raise HTTPException(422, "Enter a valid email address")
    with Session(engine) as db:
        if db.scalar(select(Account).where(Account.email == email)):
            raise HTTPException(409, "An account already exists for this email")
        salt = secrets.token_bytes(16)
        account = Account(id=str(uuid.uuid4()), name=(payload.name or "").strip(), email=email, role=role, approval_status="Pending" if role == "employer" else "Approved", password_salt=salt.hex(), password_hash=hashlib.pbkdf2_hmac("sha256", payload.password.encode(), salt, 310_000).hex())
        if not account.name:
            raise HTTPException(422, "Enter your name")
        db.add(account)
        if role == "student":
            profile = {"name": account.name, "studentId": account.id, "email": account.email, "degree": programme["name"], "programmeId": programme["id"], "major": "", "yearOfStudy": "", "graduationStatus": "", "cgpa": "", "bio": "", "skills": [], "careerInterests": [], "preferredIndustries": [], "preferredLocations": [], "internshipAvailability": "", "internshipStartDate": "", "internshipEndDate": "", "openToMatches": True, "cvFileName": None, "cvUpdatedDate": None, "projects": [], "certifications": [], "education": [], "workExperience": []}
            db.add(Student(id=account.id, data=profile))
        db.commit()
        db.refresh(account)
        if role == "employer":
            run_later(background_tasks, notify_company_signup, account.id, account.name, account.email, account.name)
            return {"token": "", "user": {"id": account.id, "name": account.name, "email": account.email, "role": account.role, "subtitle": "Employer", "initials": "".join(part[0] for part in account.name.split()[:2]).upper(), "verifiedEmail": False}, "approvalStatus": "Pending", "message": "Company registration submitted. Career Centre approval is required before sign in."}
        return account_result(account)


@app.post("/api/v1/auth/login")
def login(payload: AuthPayload) -> dict[str, Any]:
    email = payload.email.strip().lower()
    with Session(engine) as db:
        account = db.scalar(select(Account).where(Account.email == email))
        if not account:
            raise HTTPException(401, "Email or password is incorrect")
        salt = bytes.fromhex(account.password_salt)
        supplied = hashlib.pbkdf2_hmac("sha256", payload.password.encode(), salt, 310_000).hex()
        if not hmac.compare_digest(supplied, account.password_hash):
            raise HTTPException(401, "Email or password is incorrect")
        if account.role == "employer" and account.approval_status != "Approved":
            message = "Your company registration is awaiting Career Centre approval." if account.approval_status == "Pending" else "Your company registration was rejected by the Career Centre."
            raise HTTPException(403, message)
        return account_result(account)


@app.get("/api/v1/employer/profile")
def get_employer_profile(account: Account = Depends(require_role("employer"))) -> dict[str, Any]:
    profile = account.employer_profile or {
        "companyName": account.name,
        "employerCount": 1,
        "location": "Kuala Lumpur",
        "website": "",
        "description": "",
    }
    return {**profile, "approvalStatus": account.approval_status, "createdAt": account.created_at.isoformat(), "isDemo": bool(account.is_demo)}


@app.get("/api/v1/admin/employers/pending")
def list_pending_employers(account: Account = Depends(require_role("admin"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        employers = db.scalars(select(Account).where(Account.role == "employer", Account.approval_status == "Pending").order_by(Account.created_at)).all()
        return [{"id": item.id, "companyName": item.name, "email": item.email, "profile": item.employer_profile or {}, "createdAt": item.created_at.isoformat(), "isDemo": bool(item.is_demo)} for item in employers]


@app.get("/api/v1/admin/employers")
def list_employers(account: Account = Depends(require_role("admin"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        employers = db.scalars(select(Account).where(Account.role == "employer").order_by(Account.created_at.desc())).all()
        opportunities = db.scalars(select(OpportunityRecord)).all()
        return [
            {
                "id": item.id,
                "companyName": item.name,
                "email": item.email,
                "profile": item.employer_profile or {},
                "approvalStatus": item.approval_status,
                "createdAt": item.created_at.isoformat(),
                "isDemo": bool(item.is_demo),
                "listings": [
                    opportunity.data
                    for opportunity in opportunities
                    if opportunity.data.get("sourceLabel") == f"Employer listing · {item.id}"
                ],
            }
            for item in employers
        ]


@app.get("/api/v1/admin/employers/{employer_id}")
def get_admin_employer_detail(employer_id: str, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    with Session(engine) as db:
        employer = db.get(Account, employer_id)
        if not employer or employer.role != "employer":
            raise HTTPException(404, "Company not found")
        listings = [
            {"opportunity": item.data, "status": item.status, "submittedAt": item.created_at.isoformat()}
            for item in db.scalars(select(OpportunityRecord)).all()
            if item.data.get("sourceLabel") == f"Employer listing · {employer.id}"
        ]
        return {
            "id": employer.id,
            "companyName": employer.name,
            "email": employer.email,
            "profile": employer.employer_profile or {},
            "approvalStatus": employer.approval_status,
            "createdAt": employer.created_at.isoformat(),
            "approvalReviewedAt": None,
            "reviewNotes": None,
            "isDemo": bool(employer.is_demo),
            "listings": listings,
        }


@app.put("/api/v1/admin/employers/{employer_id}/decision")
def decide_employer(employer_id: str, payload: EmployerDecisionPayload, account: Account = Depends(require_role("admin")), background_tasks: BackgroundTasks = None) -> dict[str, str]:  # type: ignore[assignment]
    with Session(engine) as db:
        employer = db.get(Account, employer_id)
        if not employer or employer.role != "employer":
            raise HTTPException(404, "Employer account not found")
        previous_status = employer.approval_status
        employer.approval_status = "Approved" if payload.decision == "approve" else "Rejected"
        db.commit()
        if employer.approval_status != previous_status:
            run_later(background_tasks, notify_company_decision, employer.id, employer.approval_status.lower(), employer_company_name(employer), employer.email, employer.name, bool(employer.is_demo))
        return {"id": employer.id, "approvalStatus": employer.approval_status}


@app.put("/api/v1/employer/profile")
def update_employer_profile(payload: EmployerProfilePayload, account: Account = Depends(require_role("employer"))) -> dict[str, Any]:
    profile = {
        "companyName": str(payload.profile.get("companyName", "")).strip(),
        "employerCount": max(1, int(payload.profile.get("employerCount", 1))),
        "location": str(payload.profile.get("location", "Kuala Lumpur")).strip() or "Kuala Lumpur",
        "website": str(payload.profile.get("website", "")).strip(),
        "description": str(payload.profile.get("description", "")).strip(),
    }
    if not profile["companyName"]:
        raise HTTPException(422, "Enter a company name")
    with Session(engine) as db:
        saved = db.get(Account, account.id)
        if not saved:
            raise HTTPException(404, "Employer account not found")
        previous_name = saved.name
        saved.name = profile["companyName"]
        saved.employer_profile = profile
        if previous_name != saved.name:
            listings = db.scalars(select(OpportunityRecord)).all()
            for listing in listings:
                if listing.data.get("sourceLabel") == f"Employer listing · {saved.id}":
                    listing.data = {**listing.data, "company": saved.name}
        db.commit()
        result = {**profile, "approvalStatus": saved.approval_status, "createdAt": saved.created_at.isoformat()}
    return result


@app.get("/api/v1/community/users")
def community_users(account: Account = Depends(current_account)) -> list[dict[str, str]]:
    if account.role not in ("student", "admin"):
        raise HTTPException(403, "Messaging is available to students and Career Centre staff only")
    with Session(engine) as db:
        query = select(Account).where(Account.id != account.id, Account.role.in_(("student", "admin")))
        rows = db.scalars(query.order_by(Account.name)).all()
        return [{"id": row.id, "name": row.name, "role": "Career Centre staff" if row.role == "admin" else row.role.title(), "email": row.email} for row in rows]


@app.get("/api/v1/community/messages/unread")
def unread_community_messages(account: Account = Depends(current_account)) -> dict[str, int]:
    if account.role not in ("student", "admin"):
        return {"count": 0}
    with Session(engine) as db:
        count = db.scalar(
            select(func.count(CommunityMessage.id))
            .join(Account, CommunityMessage.sender_id == Account.id)
            .where(
                CommunityMessage.recipient_id == account.id,
                CommunityMessage.read_at.is_(None),
                Account.role.in_(("student", "admin")),
            )
        ) or 0
        return {"count": int(count)}


@app.get("/api/v1/community/messages/{other_id}")
def community_messages(other_id: str, account: Account = Depends(current_account)) -> list[dict[str, Any]]:
    if account.role not in ("student", "admin"):
        raise HTTPException(403, "Messaging is available to students and Career Centre staff only")
    with Session(engine) as db:
        other = db.get(Account, other_id)
        if not other or other.id == account.id:
            raise HTTPException(404, "Conversation participant not found")
        if other.role not in ("student", "admin"):
            raise HTTPException(403, "You can message students and Career Centre staff only")
        rows = db.scalars(select(CommunityMessage).where(
            ((CommunityMessage.sender_id == account.id) & (CommunityMessage.recipient_id == other_id))
            | ((CommunityMessage.sender_id == other_id) & (CommunityMessage.recipient_id == account.id))
        ).order_by(CommunityMessage.created_at)).all()
        for row in rows:
            if row.recipient_id == account.id and row.read_at is None:
                row.read_at = datetime.utcnow()
        db.commit()
        return [{"id": row.id, "senderId": row.sender_id, "recipientId": row.recipient_id, "body": row.body, "createdAt": row.created_at.isoformat(), "read": row.read_at is not None} for row in rows]


@app.post("/api/v1/community/messages", status_code=201)
def send_community_message(payload: CommunityMessagePayload, account: Account = Depends(current_account)) -> dict[str, Any]:
    if account.role not in ("student", "admin"):
        raise HTTPException(403, "Messaging is available to students and Career Centre staff only")
    with Session(engine) as db:
        recipient = db.get(Account, payload.recipient_id)
        if not recipient or recipient.id == account.id:
            raise HTTPException(404, "Recipient not found")
        if recipient.role not in ("student", "admin"):
            raise HTTPException(403, "You can message students and Career Centre staff only")
        message = CommunityMessage(id=str(uuid.uuid4()), sender_id=account.id, recipient_id=recipient.id, body=payload.body.strip())
        db.add(message)
        db.commit()
        db.refresh(message)
        return {"id": message.id, "senderId": message.sender_id, "recipientId": message.recipient_id, "body": message.body, "createdAt": message.created_at.isoformat(), "read": False}


def post_result(post: CommunityPost, author: Account) -> dict[str, Any]:
    return {
        "id": post.id,
        "author": author.name,
        "authorId": author.id,
        "role": "Career Centre staff" if author.role == "admin" else author.role.title(),
        "title": post.title,
        "body": post.body,
        "createdAt": post.created_at.isoformat(),
        "likes": post.likes,
        "replies": post.replies or [],
    }


@app.get("/api/v1/community/posts")
def community_posts(account: Account = Depends(current_account)) -> list[dict[str, Any]]:
    with Session(engine) as db:
        posts = db.scalars(select(CommunityPost).order_by(CommunityPost.created_at.desc())).all()
        authors = {author.id: author for author in db.scalars(select(Account)).all()}
        return [post_result(post, authors[post.author_id]) for post in posts if post.author_id in authors]


@app.post("/api/v1/community/posts", status_code=201)
def create_community_post(payload: CommunityPostPayload, account: Account = Depends(current_account)) -> dict[str, Any]:
    with Session(engine) as db:
        post = CommunityPost(id=str(uuid.uuid4()), author_id=account.id, title=payload.title.strip(), body=payload.body.strip(), likes=0, replies=[])
        db.add(post)
        db.commit()
        db.refresh(post)
        return post_result(post, account)


@app.post("/api/v1/community/posts/{post_id}/like")
def like_community_post(post_id: str, account: Account = Depends(current_account)) -> dict[str, int]:
    with Session(engine) as db:
        post = db.get(CommunityPost, post_id)
        if not post:
            raise HTTPException(404, "Post not found")
        post.likes += 1
        db.commit()
        return {"likes": post.likes}


@app.post("/api/v1/community/posts/{post_id}/replies")
def reply_to_community_post(post_id: str, payload: CommunityReplyPayload, account: Account = Depends(current_account)) -> dict[str, Any]:
    with Session(engine) as db:
        post = db.get(CommunityPost, post_id)
        if not post:
            raise HTTPException(404, "Post not found")
        replies = list(post.replies or [])
        replies.append({"id": str(uuid.uuid4()), "author": account.name, "role": "Career Centre staff" if account.role == "admin" else account.role.title(), "body": payload.body.strip(), "createdAt": datetime.utcnow().isoformat()})
        post.replies = replies
        db.commit()
        return {"replies": replies}


def _assistant_response(
    payload: AssistantQuestionPayload,
    attachment_text: str | None = None,
    attachment_name: str | None = None,
) -> dict[str, Any]:
    history = [item.model_dump() for item in payload.history]
    query = assistant_service.retrieval_question(payload.question, history)
    if attachment_text:
        query = f"{query}\n{attachment_name or ''}\n{attachment_text[:2000]}"
    try:
        contexts = (
            assistant_service.retrieve_context(query)
            if assistant_service.should_retrieve_context(payload.question, attachment_text)
            else []
        )
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(503, "I’m unable to access internship guidance right now. Please try again shortly.") from error
    try:
        answer, mode = assistant_service.answer_question(
            payload.question,
            contexts,
            history,
            attachment_text,
            attachment_name,
        )
    except RuntimeError as error:
        raise HTTPException(503, "I couldn’t prepare an answer just now. Please try again.") from error

    sources = []
    seen_sources: set[tuple[str, str]] = set()
    for item in assistant_service.sources_for_answer(payload.question, contexts, mode):
        reference = (item["source"], item["location"])
        if reference in seen_sources:
            continue
        seen_sources.add(reference)
        sources.append({
            "title": item["title"],
            "document": Path(item["source"]).name,
            "location": item["location"],
            "version": None,
        })
    return {"answer": answer, "sources": sources, "mode": mode}


@app.post("/api/v1/assistant/ask")
def ask_internship_assistant(payload: AssistantQuestionPayload, account: Account = Depends(current_account)) -> dict[str, Any]:
    if account.role != "student":
        raise HTTPException(403, "APU NEXT is available to student accounts only")
    return _assistant_response(payload)


def _extract_assistant_attachment(upload: UploadFile) -> tuple[str, str]:
    from io import BytesIO
    from zipfile import BadZipFile

    from docx.opc.exceptions import PackageNotFoundError
    from docx.oxml.exceptions import InvalidXmlError
    from lxml.etree import XMLSyntaxError
    from pypdf.errors import PyPdfError

    file_name = Path(upload.filename or "attachment").name
    extension = Path(file_name).suffix.lower()
    if extension not in {".pdf", ".docx", ".txt"}:
        raise HTTPException(415, "Attach a text-based PDF, DOCX, or TXT file. Legacy DOC and image files are not supported here.")

    raw = upload.file.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(413, "Attachments must be 5 MB or smaller.")
    if not raw:
        raise HTTPException(422, "The attached file is empty.")

    try:
        if extension == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(BytesIO(raw))
            text = "\n".join(page.extract_text() or "" for page in reader.pages[:40])
        elif extension == ".docx":
            from docx import Document

            document = Document(BytesIO(raw))
            parts = [paragraph.text for paragraph in document.paragraphs]
            for table in document.tables:
                parts.extend(" | ".join(cell.text for cell in row.cells) for row in table.rows)
            text = "\n".join(parts)
        else:
            text = raw.decode("utf-8-sig", errors="replace")
    except (
        BadZipFile,
        InvalidXmlError,
        KeyError,
        OSError,
        PackageNotFoundError,
        PyPdfError,
        ValueError,
        XMLSyntaxError,
    ) as error:
        raise HTTPException(422, "The attachment could not be read. Try a text-based PDF, DOCX, or UTF-8 TXT file.") from error

    text = re.sub(r"\x00", " ", text).strip()
    if not text:
        raise HTTPException(422, "No readable text was found. Scanned PDFs and image-only documents are not supported.")
    return file_name, text[:16000]


@app.post("/api/v1/assistant/ask-with-file")
def ask_with_attachment(
    question: str = Form(default="Please review this file.", min_length=2, max_length=1000),
    history: str = Form(default="[]", max_length=24000),
    file: UploadFile = File(...),
    account: Account = Depends(current_account),
) -> dict[str, Any]:
    if account.role != "student":
        raise HTTPException(403, "APU NEXT is available to student accounts only")
    try:
        history_items = json.loads(history)
        payload = AssistantQuestionPayload.model_validate({"question": question, "history": history_items})
    except (json.JSONDecodeError, ValidationError) as error:
        raise HTTPException(422, "The conversation history is invalid. Please reset the conversation and retry.") from error
    attachment_name, attachment_text = _extract_assistant_attachment(file)
    return _assistant_response(payload, attachment_text, attachment_name)


def internship_report_result(db: Session, report: InternshipReport, student: Account | None = None) -> dict[str, Any]:
    files = db.scalars(select(InternshipReportFile).where(InternshipReportFile.report_id == report.id).order_by(InternshipReportFile.uploaded_at)).all()
    return {
        "id": report.id,
        "studentId": report.student_id,
        "studentName": student.name if student else None,
        "studentEmail": student.email if student else None,
        "phase": report.phase,
        "status": report.status,
        "note": report.note,
        "reviewerComment": report.reviewer_comment,
        "createdAt": report.created_at.isoformat(),
        "updatedAt": report.updated_at.isoformat(),
        "submittedAt": report.submitted_at.isoformat() if report.submitted_at else None,
        "reviewedAt": report.reviewed_at.isoformat() if report.reviewed_at else None,
        "files": [{"id": item.id, "requirementId": item.requirement_id, "fileName": item.file_name, "uploadedAt": item.uploaded_at.isoformat(), "status": item.status, "reviewerComment": item.reviewer_comment, "isDemo": bool(item.is_demo)} for item in files],
        "isDemo": bool(report.is_demo),
    }


@app.get("/api/v1/internship-reports")
def get_internship_reports(account: Account = Depends(current_account)) -> list[dict[str, Any]]:
    if account.role != "student":
        raise HTTPException(403, "Only students can view their internship reports")
    with Session(engine) as db:
        return [internship_report_result(db, report) for report in db.scalars(select(InternshipReport).where(InternshipReport.student_id == account.id).order_by(InternshipReport.phase)).all()]


@app.post("/api/v1/internship-reports/files", status_code=201)
async def upload_internship_report_file(
    phase: str = Form(...),
    requirement_id: str = Form(...),
    file: UploadFile = File(...),
    account: Account = Depends(current_account),
) -> dict[str, Any]:
    if account.role != "student":
        raise HTTPException(403, "Only students can upload internship reports")
    if phase not in {"part1", "part2"}:
        raise HTTPException(422, "Choose Part 1 or Part 2")
    if file.size and file.size > 15_000_000:
        raise HTTPException(413, "Each internship file must be 15 MB or smaller")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".pdf", ".doc", ".docx", ".xlsx", ".xls", ".png", ".jpg", ".jpeg"}:
        raise HTTPException(415, "Unsupported internship document format")
    with Session(engine) as db:
        report = db.scalar(select(InternshipReport).where(InternshipReport.student_id == account.id, InternshipReport.phase == phase))
        if not report:
            report = InternshipReport(id=str(uuid.uuid4()), student_id=account.id, phase=phase)
            db.add(report)
            db.flush()
        existing = db.scalar(select(InternshipReportFile).where(InternshipReportFile.report_id == report.id, InternshipReportFile.requirement_id == requirement_id))
        content = await file.read()
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        stored_path = UPLOAD_DIR / f"internship-{report.id}-{requirement_id}-{uuid.uuid4().hex}{suffix}"
        stored_path.write_bytes(content)
        if existing:
            Path(existing.file_path).unlink(missing_ok=True)
            existing.file_name, existing.file_path, existing.uploaded_at = file.filename or stored_path.name, str(stored_path), datetime.utcnow()
        else:
            db.add(InternshipReportFile(id=str(uuid.uuid4()), report_id=report.id, requirement_id=requirement_id, file_name=file.filename or stored_path.name, file_path=str(stored_path)))
        report.status = "Draft"
        report.reviewer_comment = ""
        db.commit()
        db.refresh(report)
        return internship_report_result(db, report)


@app.put("/api/v1/internship-reports/{report_id}/files/{file_id}/submit")
def submit_internship_report_file(report_id: str, file_id: str, note: str = Form(default=""), account: Account = Depends(current_account)) -> dict[str, Any]:
    if account.role != "student":
        raise HTTPException(403, "Only students can submit internship documents")
    with Session(engine) as db:
        report = db.get(InternshipReport, report_id)
        item = db.get(InternshipReportFile, file_id)
        if not report or report.student_id != account.id or not item or item.report_id != report_id:
            raise HTTPException(404, "Internship document not found")
        item.status = "Submitted"
        item.reviewer_comment = note.strip()
        report.status = "Submitted"
        report.submitted_at = datetime.utcnow()
        db.commit()
        db.refresh(report)
        return internship_report_result(db, report)


@app.put("/api/v1/internship-reports/{report_id}/submit")
def submit_internship_report(report_id: str, note: str = Form(default=""), account: Account = Depends(current_account)) -> dict[str, Any]:
    if account.role != "student":
        raise HTTPException(403, "Only students can submit internship reports")
    with Session(engine) as db:
        report = db.get(InternshipReport, report_id)
        if not report or report.student_id != account.id:
            raise HTTPException(404, "Internship report not found")
        if not db.scalar(select(InternshipReportFile).where(InternshipReportFile.report_id == report.id)):
            raise HTTPException(422, "Upload at least one required document before submitting")
        report.note = note.strip()
        report.status = "Submitted"
        report.submitted_at = datetime.utcnow()
        report.reviewer_comment = ""
        db.commit()
        db.refresh(report)
        return internship_report_result(db, report)


@app.get("/api/v1/admin/internship-reports")
def admin_internship_reports(account: Account = Depends(require_role("admin"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        reports = db.scalars(select(InternshipReport).order_by(InternshipReport.updated_at.desc())).all()
        students = {item.id: item for item in db.scalars(select(Account)).all()}
        return [internship_report_result(db, report, students.get(report.student_id)) for report in reports]


@app.put("/api/v1/admin/internship-reports/{report_id}/review")
def review_internship_report(report_id: str, payload: InternshipReportReviewPayload, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    with Session(engine) as db:
        report = db.get(InternshipReport, report_id)
        if not report:
            raise HTTPException(404, "Internship report not found")
        report.status = payload.status
        report.reviewer_comment = payload.comment.strip()
        report.reviewed_at = datetime.utcnow()
        db.commit()
        db.refresh(report)
        return internship_report_result(db, report, db.get(Account, report.student_id))


@app.put("/api/v1/admin/internship-reports/{report_id}/files/{file_id}/review")
def review_internship_report_file(report_id: str, file_id: str, payload: InternshipReportReviewPayload, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    with Session(engine) as db:
        report = db.get(InternshipReport, report_id)
        item = db.get(InternshipReportFile, file_id)
        if not report or not item or item.report_id != report_id:
            raise HTTPException(404, "Internship document not found")
        item.status = payload.status
        item.reviewer_comment = payload.comment.strip()
        item.uploaded_at = item.uploaded_at
        report.reviewed_at = datetime.utcnow()
        db.commit()
        db.refresh(report)
        return internship_report_result(db, report, db.get(Account, report.student_id))


@app.get("/api/v1/internship-reports/{report_id}/files/{file_id}")
def download_internship_report_file(report_id: str, file_id: str, account: Account = Depends(current_account)) -> FileResponse:
    with Session(engine) as db:
        report = db.get(InternshipReport, report_id)
        item = db.get(InternshipReportFile, file_id)
        if not report or not item or item.report_id != report_id:
            raise HTTPException(404, "Internship document not found")
        if account.role != "admin" and (account.role != "student" or report.student_id != account.id):
            raise HTTPException(403, "You cannot access this internship document")
        path = Path(item.file_path)
        if not path.is_file():
            raise HTTPException(404, "Stored internship document not found")
        return FileResponse(path, filename=item.file_name)


@app.get("/api/v1/students/{student_id}/profile")
def get_profile(student_id: str, account: Account = Depends(current_account)) -> dict[str, Any]:
    if account.role != "admin" and (account.role != "student" or account.id != student_id):
        raise HTTPException(403, "You can only view your own student profile")
    with Session(engine) as db:
        item = db.get(Student, student_id)
        if not item:
            raise HTTPException(404, "Student profile not found")
        data = dict(item.data)
        data["programmeId"] = data.get("programmeId") or infer_programme_id(str(data.get("degree") or ""), str(data.get("major") or "")) or ""
        return data


@app.get("/api/v1/admin/students/{student_id}")
def get_admin_student_detail(student_id: str, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    with Session(engine) as db:
        student_account = db.get(Account, student_id)
        student = db.get(Student, student_id)
        if not student_account or student_account.role != "student" or not student:
            raise HTTPException(404, "Student profile not found")
        applications = db.scalars(select(StudentApplication).where(StudentApplication.student_id == student_id).order_by(StudentApplication.applied_at.desc())).all()
        reports = db.scalars(select(InternshipReport).where(InternshipReport.student_id == student_id).order_by(InternshipReport.updated_at.desc())).all()
        return {
            "account": {
                "id": student_account.id,
                "name": student_account.name,
                "email": student_account.email,
                "createdAt": student_account.created_at.isoformat(),
                "status": "Active",
                "isDemo": bool(student_account.is_demo),
            },
            "profile": {
                **student.data,
                "programmeId": student.data.get("programmeId") or infer_programme_id(str(student.data.get("degree") or ""), str(student.data.get("major") or "")) or "",
            },
            "resume": {
                "fileName": student.cv_file_name,
                "uploadedAt": student.data.get("cvUpdatedDate"),
                "available": bool(student.cv_file_path and Path(student.cv_file_path).is_file()),
            },
            "applications": [
                {
                    "id": application.id,
                    "opportunityId": application.opportunity_id,
                    "title": (opportunity.data.get("title") if (opportunity := db.get(OpportunityRecord, application.opportunity_id)) else "Vacancy no longer available"),
                    "company": opportunity.data.get("company", "") if opportunity else "",
                    "status": application.status,
                    "appliedAt": application.applied_at.isoformat(),
                    "resumeShared": application.cv_share_consent,
                }
                for application in applications
            ],
            "reports": [internship_report_result(db, report, student_account) for report in reports],
        }


@app.put("/api/v1/students/{student_id}/profile")
def save_profile(student_id: str, payload: ProfilePayload, account: Account = Depends(current_account)) -> dict[str, Any]:
    if account.role != "admin" and (account.role != "student" or account.id != student_id):
        raise HTTPException(403, "You can only update your own student profile")
    with Session(engine) as db:
        item = db.get(Student, student_id)
        data = dict(payload.profile)
        programme_id = str(data.get("programmeId") or "").strip()
        if programme_id:
            programme = get_programme(programme_id)
            if not programme:
                raise HTTPException(422, "Choose a programme from the APU catalogue")
            data["degree"] = programme["name"]
            data["programmeId"] = programme_id
        if account.role == "student":
            data.update({"studentId": account.id, "name": account.name, "email": account.email})
        if item:
            previous_cv_path = item.cv_file_path
            item.data = data
        else:
            previous_cv_path = None
            item = Student(id=student_id, data=data)
            db.add(item)
        if data.get("cvFileName") is None:
            item.cv_file_name = None
            item.cv_file_path = None
        db.flush()
        recompute(db, student_id)
        for match in db.scalars(select(Match).where(Match.student_id == student_id, Match.score >= 80)).all():
            opportunity = db.get(OpportunityRecord, match.opportunity_id)
            if opportunity and opportunity.status == "Approved":
                notify_student_match(db, student_id, opportunity.data, match.score)
        db.commit()
        if previous_cv_path and data.get("cvFileName") is None:
            Path(previous_cv_path).unlink(missing_ok=True)
        return {"profile": item.data, "matchesUpdated": True}


@app.post("/api/v1/students/{student_id}/cv/parse")
async def parse_cv(student_id: str, file: UploadFile = File(...), account: Account = Depends(current_account)) -> dict[str, Any]:
    if account.role != "student" or account.id != student_id:
        raise HTTPException(403, "CV parsing is available to the signed-in student")
    if file.size and file.size > 5_000_000:
        raise HTTPException(413, "CV must be 5 MB or smaller")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        raise HTTPException(415, "Upload a text-based PDF or DOCX")
    raw = await file.read()
    try:
        if file.filename and file.filename.lower().endswith(".pdf"):
            from pypdf import PdfReader
            import io
            text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(raw)).pages)
        elif file.filename and file.filename.lower().endswith(".docx"):
            from docx import Document
            import io
            text = "\n".join(paragraph.text for paragraph in Document(io.BytesIO(raw)).paragraphs)
        else:
            raise HTTPException(415, "Upload a text-based PDF or DOCX")
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(400, "Could not read this CV") from error
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_path = UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    stored_path.write_bytes(raw)
    old_path: str | None = None
    with Session(engine) as db:
        student = db.get(Student, student_id)
        if student:
            old_path = student.cv_file_path
            student.cv_file_name = file.filename
            student.cv_file_path = str(stored_path)
            db.commit()
    if old_path:
        Path(old_path).unlink(missing_ok=True)
    parsed = parse_resume_profile(text, student_id, account.name, account.email)
    return {"fileName": file.filename, "proposedProfile": parsed, "requiresStudentConfirmation": True, "notes": ["Text-based extraction can miss or misclassify resume details. Review every field before saving."]}


@app.get("/api/v1/students/{student_id}/cv")
def download_cv(student_id: str, account: Account = Depends(current_account)) -> FileResponse:
    if account.role != "admin" and (account.role != "student" or account.id != student_id):
        raise HTTPException(403, "You can only access your own CV")
    with Session(engine) as db:
        student = db.get(Student, student_id)
        if not student or not student.cv_file_path or not Path(student.cv_file_path).is_file():
            raise HTTPException(404, "Stored CV not found")
        path = Path(student.cv_file_path)
        return FileResponse(path, filename=student.cv_file_name or path.name)


RESUME_DATE_TOKEN = (
    r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]{3,9},?\s+(?:19|20)\d{2}|"
    r"[A-Za-z]{3,9}\s+\d{1,2},?\s+(?:19|20)\d{2}|"
    r"[A-Za-z]{3,9}\s+(?:19|20)\d{2}|(?:19|20)\d{2})"
)


def _parse_resume_date(value: str) -> str:
    clean = value.strip().replace(",", "")
    for date_format in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(clean, date_format).date().isoformat()
        except ValueError:
            continue
    return ""


def _extract_resume_dates(text: str) -> tuple[str, str, bool, str]:
    date_range = re.search(
        rf"(?<![\w/])(?P<start>{RESUME_DATE_TOKEN})(?!\w)\s*(?:-|–|—|to)\s*"
        rf"(?P<end>present|current|{RESUME_DATE_TOKEN})(?!\w)",
        text,
        re.I,
    )
    if date_range:
        start_raw = date_range.group("start").strip()
        end_raw = date_range.group("end").strip()
        current = end_raw.lower() in {"present", "current"}
        return (
            _parse_resume_date(start_raw),
            "" if current else _parse_resume_date(end_raw),
            current,
            f"{start_raw} – {end_raw}",
        )

    start_match = re.search(
        rf"(?:^|[·\n])\s*(?:start(?:ing)?(?:\s+date)?|from)\s*[:\-]\s*(?P<value>{RESUME_DATE_TOKEN})",
        text,
        re.I,
    )
    end_match = re.search(
        rf"(?:^|[·\n])\s*(?:end(?:ing)?(?:\s+date)?|to|graduation date)\s*[:\-]\s*"
        rf"(?P<value>present|current|{RESUME_DATE_TOKEN})",
        text,
        re.I,
    )
    start_raw = start_match.group("value").strip() if start_match else ""
    end_raw = end_match.group("value").strip() if end_match else ""
    end_is_current = end_raw.lower() in {"present", "current"}
    current = end_is_current or bool(
        re.search(r"(?:^|[·\n])\s*currently\s+(?:working|studying)\s*[:\-]\s*(?:yes|true|current|present)\b", text, re.I)
    )
    period = f"{start_raw} – {end_raw}" if start_raw and end_raw else start_raw or end_raw
    return (
        _parse_resume_date(start_raw),
        "" if end_is_current else _parse_resume_date(end_raw),
        current,
        period,
    )


def _resume_labeled_value(text: str, labels: tuple[str, ...]) -> str:
    label_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(rf"(?:^|[·\n])\s*(?:{label_pattern})\s*[:\-]\s*([^·\n]+)", text, re.I)
    return match.group(1).strip() if match else ""


def parse_resume_profile(text: str, student_id: str, account_name: str, account_email: str) -> dict[str, Any]:
    """Extract reviewable resume fields using section cues and conservative patterns."""
    lines = [re.sub(r"^[\s•*▪◦–—-]+", "", line).strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    normalized_text = "\n".join(lines)
    heading_aliases = {
        "summary": {"summary", "profile", "professional summary", "personal profile", "objective", "career objective", "about me"},
        "education": {"education", "academic background", "qualifications", "academic qualifications"},
        "experience": {"experience", "work experience", "employment history", "professional experience", "internships", "work history"},
        "projects": {"projects", "selected projects", "academic projects", "personal projects", "portfolio"},
        "certifications": {"certifications", "certificates", "licenses and certifications", "professional certifications"},
        "skills": {"skills", "technical skills", "core competencies", "skills and competencies", "tools and technologies"},
    }
    heading_lookup = {re.sub(r"[^a-z ]", "", alias.lower()).strip(): key for key, aliases in heading_aliases.items() for alias in aliases}
    sections: dict[str, list[str]] = {key: [] for key in heading_aliases}
    current = "intro"
    intro: list[str] = []
    for line in lines:
        candidate = re.sub(r"[^a-z ]", "", line.lower()).strip()
        candidate = re.sub(r"\s+", " ", candidate)
        if candidate in heading_lookup:
            current = heading_lookup[candidate]
            continue
        if current == "intro":
            intro.append(line)
        elif current in sections:
            sections[current].append(line)

    def blocks(items: list[str]) -> list[list[str]]:
        # pypdf often preserves blank lines as line breaks only; group using common
        # record starts as a fallback while preserving all source wording.
        result: list[list[str]] = []
        group: list[str] = []
        for line in items:
            date_line = bool(re.search(r"\b(?:19|20)\d{2}\b", line))
            labelled_date = bool(re.match(r"^(?:start(?:ing)?(?:\s+date)?|end(?:ing)?(?:\s+date)?|graduation date)\s*[:\-]", line, re.I))
            record_start = bool(re.match(
                r"^(?:qualification\s*[:\-]\s*)?(?:bachelor|master|diploma|phd|b\.?sc|b\.?eng|bba|mba|"
                r"intern|junior|senior|assistant|associate|software|data|business|marketing|research|project|"
                r"volunteer|student|graduate|[A-Z][a-z]+\s+(?:engineer|analyst|manager|developer|intern|assistant))",
                line,
                re.I,
            ))
            if group and (date_line and not labelled_date and any(re.search(r"\b(?:19|20)\d{2}\b", old) for old in group) or record_start and len(group) >= 3):
                result.append(group)
                group = []
            group.append(line)
        if group:
            result.append(group)
        return result

    name = account_name
    for line in intro[:10]:
        if "@" not in line and not re.search(r"https?://|\+?\d[\d\s()-]{7,}", line) and len(line.split()) in (2, 3, 4) and not re.search(r"\b(resume|curriculum vitae|cv)\b", line, re.I):
            name = line
            break
    email_match = re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", normalized_text, re.I)
    profile_email = email_match.group(0) if email_match else account_email

    place_names = ["Kuala Lumpur", "Petaling Jaya", "Cyberjaya", "Selangor", "Putrajaya", "Subang Jaya", "Johor Bahru", "Penang", "George Town", "Shah Alam", "Malaysia"]
    explicit_location = re.search(r"(?:location|address|based in|current city)\s*[:\-]\s*([^\n|]+)", normalized_text, re.I)
    location = explicit_location.group(1).strip() if explicit_location else next((place for place in place_names if re.search(rf"\b{re.escape(place)}\b", normalized_text, re.I)), "")

    programme_catalog = [
        ("Software Engineering", ["software engineering", "software engineer"]),
        ("Computer Science (Data Analytics)", ["data analytics", "data analytic", "data science"]),
        ("Computer Science", ["computer science", "computing"]),
        ("Cyber Security", ["cyber security", "cybersecurity", "information security"]),
        ("Information Technology", ["information technology", "information systems"]),
        ("Business Administration", ["business administration", "business management"]),
        ("International Business Management", ["international business management", "international business"]),
        ("Accounting and Finance", ["accounting and finance", "accounting", "finance"]),
        ("Psychology", ["psychology", "psychological"]),
        ("Engineering", ["engineering", "electrical engineering", "mechanical engineering", "robotics"]),
        ("Industrial Design", ["industrial design", "product design"]),
        ("Animation", ["animation", "visual effects", "vfx"]),
        ("Marketing", ["marketing", "digital marketing"]),
    ]
    major = next((label for label, aliases in programme_catalog if any(alias in normalized_text.lower() for alias in aliases)), "")
    degree_match = re.search(r"\b(?:Bachelor(?:'s)?|BSc|B\.Sc\.?|BA|B\.A\.?|BEng|B\.Eng\.?|BBA|B\.B\.A\.?|Master(?:'s)?|MSc|M\.Sc\.?|MBA|PhD|Diploma)\b[^\n]{0,120}", normalized_text, re.I)
    degree = degree_match.group(0).strip(" ,|-") if degree_match else ""

    education_rows: list[dict[str, Any]] = []
    education_text = sections["education"]
    edu_groups = blocks(education_text) if education_text else []
    if not edu_groups and degree:
        edu_groups = [[degree] + [line for line in lines if re.search(r"\b(?:university|college|institute|APU)\b", line, re.I)][:1]]
    for index, group in enumerate(edu_groups):
        block_text = " · ".join(group)
        qualification = _resume_labeled_value(block_text, ("qualification", "degree")) or next(
            (line for line in group if re.search(r"bachelor|master|diploma|phd|bsc|b\.sc|beng|bba|mba|degree", line, re.I)),
            "",
        )
        institution = _resume_labeled_value(block_text, ("institution", "university", "college"))
        if not institution:
            institution = next((line for line in group if re.search(r"university|college|institute|APU", line, re.I) and line != qualification), "")
        programme = _resume_labeled_value(
            block_text,
            ("programme", "program", "programme / major", "program / major", "programme/major", "program/major", "major", "specialisation", "specialization"),
        )
        if not programme and qualification:
            programme_match = re.search(
                r"\b(?:bachelor(?:'s)?|b\.?sc\.?|b\.?eng\.?|b\.?ba\.?|master(?:'s)?|m\.?sc\.?|m\.?ba\.?|diploma|phd)\b"
                r"\s+(?:of|in)\s+([^,;(]+)",
                qualification,
                re.I,
            )
            programme = programme_match.group(1).strip() if programme_match else ""
        start_date, end_date, currently_studying, period = _extract_resume_dates(block_text)
        location_value = _resume_labeled_value(block_text, ("location", "campus"))
        description_lines = [
            line for line in group
            if line != institution
            and line != qualification
            and not _extract_resume_dates(line)[3]
            and not re.match(r"^(?:institution|university|college|qualification|degree|programme(?:\s*/\s*major)?|program(?:\s*/\s*major)?|major|specialisation|specialization|location|campus|grade|cgpa|gpa|currently studying)\s*[:\-]", line, re.I)
        ]
        grade_match = re.search(r"(?:CGPA|GPA|grade)\s*[:\-]?\s*([0-9]+(?:\.[0-9]+)?(?:\s*/\s*[0-9]+(?:\.[0-9]+)?)?)", block_text, re.I)
        description = " ".join(
            re.sub(r"^description\s*[:\-]\s*", "", line, flags=re.I)
            for line in description_lines
        ).strip()
        education_rows.append({
            "id": f"edu-cv-{index+1}",
            "institution": institution,
            "qualification": qualification,
            "programme": programme,
            "location": location_value,
            "startDate": start_date,
            "endDate": end_date,
            "currentlyStudying": currently_studying,
            "description": description,
            "period": period,
            "grade": grade_match.group(1) if grade_match else "",
        })

    current_year = date.today().year
    year_of_study = ""
    start_year_match = re.search(r"(?:19|20)\d{2}\s*(?:-|–|to|—)\s*(?:19|20)\d{2}", " ".join(education_text), re.I)
    graduation_years = [int(year) for year in re.findall(r"\b(?:19|20)\d{2}\b", " ".join(education_text))]
    if start_year_match:
        start_year = int(re.search(r"(?:19|20)\d{2}", start_year_match.group(0)).group(0))
        year_of_study = f"Year {max(1, min(3, current_year - start_year + 1))}"
    elif graduation_years:
        remaining = max(0, max(graduation_years) - current_year)
        year_of_study = f"Year {max(1, min(3, 3 - remaining))}"

    placement_start = placement_end = placement_period = ""
    for line in lines:
        explicit_placement_period = re.search(
            r"\b(?:internship\s+(?:placement\s+)?(?:period|dates|window|start(?:\s+date)?|end(?:\s+date)?)|"
            r"placement\s+(?:period|dates|window|start(?:\s+date)?|end(?:\s+date)?)|"
            r"industrial\s+training\s+(?:period|dates|window|start(?:\s+date)?|end(?:\s+date)?)|"
            r"internship\s+placement(?=\s*[:\-])|placement(?=\s*[:\-]))\b",
            line,
            re.I,
        )
        if explicit_placement_period:
            placement_start, placement_end, _, detected_period = _extract_resume_dates(line)
            placement_period = detected_period if not placement_start and not placement_end else ""
            if detected_period:
                break

    catalog = ["Python", "Java", "JavaScript", "TypeScript", "React", "SQL", "Power BI", "Excel", "C++", "C#", "AWS", "Azure", "Machine Learning", "Git", "Linux", "Figma", "Communication", "Data Analytics", "UI/UX", "HTML", "CSS", "Node.js", "Docker", "Tableau", "AutoCAD", "Adobe Photoshop", "Illustrator", "Project Management", "Research", "SPSS", "MySQL", "PostgreSQL"]
    skills = sorted({skill for skill in catalog if re.search(rf"(?<!\w){re.escape(skill)}(?!\w)", normalized_text, re.I)})
    for line in sections["skills"]:
        for item in re.split(r"[,;|•·]", line):
            clean = item.strip()
            if 1 < len(clean) < 48 and clean.lower() not in {skill.lower() for skill in skills}:
                skills.append(clean)

    def extract_records(items: list[str], kind: str) -> list[dict[str, Any]]:
        groups = blocks(items)
        output = []
        for index, group in enumerate(groups):
            if not group:
                continue
            joined = " · ".join(group)
            start_date, end_date, current, period = _extract_resume_dates(joined)
            if kind == "experience":
                role = _resume_labeled_value(joined, ("job title", "role", "position")) or group[0]
                organization = _resume_labeled_value(joined, ("company", "employer", "organization", "organisation"))
                if not organization:
                    organization = next((line for line in group[1:] if re.search(r"\b(?:Sdn\.? Bhd\.?|Ltd\.?|Inc\.?|University|College|Company|Organization|Bank|Technologies|Solutions)\b", line, re.I)), group[1] if len(group) > 1 else "")
                metadata_labels = re.compile(
                    r"^(?:job title|role|position|company|employer|organization|organisation|employment type|type|"
                    r"location|work arrangement|work mode|start(?:ing)?(?: date)?|end(?:ing)?(?: date)?|"
                    r"currently working)\s*[:\-]",
                    re.I,
                )
                summary_lines = [
                    re.sub(r"^description\s*[:\-]\s*", "", line, flags=re.I)
                    for line in group
                    if line not in {role, organization}
                    and not _extract_resume_dates(line)[3]
                    and not metadata_labels.match(line)
                ]
                output.append({
                    "id": f"exp-cv-{index+1}",
                    "role": role.removeprefix("Job Title: ").strip(),
                    "organization": organization,
                    "period": period,
                    "summary": " ".join(summary_lines).strip(),
                    "employmentType": _resume_labeled_value(joined, ("employment type", "type")),
                    "location": _resume_labeled_value(joined, ("location",)),
                    "workArrangement": _resume_labeled_value(joined, ("work arrangement", "work mode")),
                    "startDate": start_date,
                    "endDate": end_date,
                    "currentlyWorking": current,
                })
            elif kind == "project":
                summary = " ".join(group[1:])
                stack = [skill for skill in skills if skill.lower() in joined.lower()]
                output.append({"id": f"prj-cv-{index+1}", "title": first, "role": "Student", "techStack": stack, "summary": summary or joined})
            else:
                issuer = group[1] if len(group) > 1 else ""
                date_value = next((re.search(r"\b(?:19|20)\d{2}\b", line).group(0) for line in group if re.search(r"\b(?:19|20)\d{2}\b", line)), "")
                output.append({"id": f"cert-cv-{index+1}", "name": first, "issuer": issuer, "date": date_value})
        return output

    summary = " ".join(sections["summary"]).strip()
    if not summary:
        skill_phrase = ", ".join(skills[:6]) if skills else "a developing set of professional and academic skills"
        experience_phrase = "work and project experience" if sections["experience"] or sections["projects"] else "coursework and academic projects"
        summary = f"{name} is a {year_of_study.lower() + ' ' if year_of_study else ''}{major or 'university'} student with experience in {experience_phrase}. Skills include {skill_phrase}. Ready to contribute these strengths to an internship while continuing to develop professionally."

    return {
        "name": name, "studentId": student_id, "email": profile_email, "degree": degree, "major": major,
        "yearOfStudy": year_of_study, "graduationStatus": "Current Student", "bio": summary, "skills": skills,
        "careerInterests": [], "preferredIndustries": [], "preferredLocations": [location] if location else [],
        "internshipAvailability": "", "internshipStartDate": placement_start, "internshipEndDate": placement_end,
        "internshipPlacementPeriod": placement_period,
        "openToMatches": True, "cvFileName": None, "cvUpdatedDate": None, "projects": extract_records(sections["projects"], "project"),
        "certifications": extract_records(sections["certifications"], "certification"), "education": education_rows,
        "workExperience": extract_records(sections["experience"], "experience"),
    }


@app.post("/api/v1/career-guidance/requests", status_code=201)
async def create_career_request(
    request_type: str = Form(...),
    name: str = Form(...),
    email: str = Form(...),
    programme: str = Form(...),
    details: str = Form(""),
    interviewer_type: str = Form(""),
    interviewer_name: str = Form(""),
    interviewer_email: str = Form(""),
    preferred_time: str = Form(""),
    upload: UploadFile | None = File(None),
    account: Account = Depends(require_role("student")),
) -> dict[str, Any]:
    if request_type not in {"cv_review", "mock_interview", "event_interest"}:
        raise HTTPException(422, "Choose a valid request type")
    if email.strip().lower() != account.email:
        raise HTTPException(422, "Use the email address on your signed-in account")
    if request_type == "cv_review" and not upload:
        raise HTTPException(422, "Attach your CV")
    if request_type == "mock_interview" and interviewer_type in {"Student peer", "Professor"}:
        if not interviewer_name.strip() or "@" not in interviewer_email:
            raise HTTPException(422, "Enter the chosen interviewer’s name and email")
    stored_name = stored_path = None
    if upload:
        if upload.size and upload.size > 5_000_000:
            raise HTTPException(413, "Attachment must be 5 MB or smaller")
        suffix = Path(upload.filename or "").suffix.lower()
        if request_type == "cv_review" and suffix not in {".pdf", ".doc", ".docx"}:
            raise HTTPException(415, "Upload a PDF, DOC, or DOCX CV")
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        stored_name = f"{uuid.uuid4().hex}{suffix}"
        target = UPLOAD_DIR / stored_name
        target.write_bytes(await upload.read())
        stored_path = str(target)
    request_id = str(uuid.uuid4())
    created_at = datetime.utcnow()
    request = CareerRequest(id=request_id, student_id=account.id, request_type=request_type, created_at=created_at,
        data={"name": name.strip(), "email": account.email, "programme": programme.strip(), "details": details.strip(), "interviewerType": interviewer_type, "interviewerName": interviewer_name.strip(), "preferredTime": preferred_time.strip()},
        uploaded_file_name=upload.filename if upload else None, uploaded_file_path=stored_path)
    if request_type == "mock_interview" and interviewer_type in {"Student peer", "Professor"}:
        return {
            "id": request_id,
            "requestType": request_type,
            "createdAt": created_at.isoformat(),
            "status": "email_sent",
            "delivery": "direct_email",
            "emailRecipient": interviewer_email.strip(),
            "emailRecipientName": interviewer_name.strip(),
            "emailSubject": f"APU NEXT | Mock interview request from {account.name}",
            "emailBody": f"Hi {interviewer_name.strip()},\n\n{account.name} would like to arrange a mock interview.\nPreferred time: {preferred_time.strip() or 'To be arranged'}\n\nRegards\nAPU NEXT",
        }
    try:
        with Session(engine) as db:
            db.add(request)
            db.commit()
    except Exception:
        if stored_path:
            Path(stored_path).unlink(missing_ok=True)
        raise
    subject_label = {"cv_review": "CV review", "mock_interview": "Mock interview", "event_interest": "Event interest"}[request_type]
    email_recipient: str | None = None
    if request_type == "mock_interview" and interviewer_type in {"Student peer", "Professor"}:
        email_recipient = interviewer_email.strip()
        subject_label = f"Mock interview request for {interviewer_name.strip() or interviewer_type}"
    message = f"Request from {account.name} ({account.email})\nProgramme: {programme.strip()}\nType: {request_type}\nDetails: {details.strip()}\nPreferred time: {preferred_time.strip()}"
    with Session(engine) as db:
        saved = db.get(CareerRequest, request_id)
        if not saved:
            raise HTTPException(500, "The request was not saved")
        saved.data = {
            **saved.data,
            "delivery": "career_centre_portal",
            "emailRecipient": email_recipient,
        }
        db.commit()
    return {
        "id": request_id,
        "requestType": request_type,
        "createdAt": created_at.isoformat(),
        "status": "received",
        "delivery": "career_centre_portal",
        "emailRecipient": email_recipient,
        "emailSubject": f"APU NEXT Request | {subject_label}" if email_recipient else None,
        "emailBody": message if email_recipient else None,
    }


@app.get("/api/v1/career-guidance/requests")
def list_career_requests(account: Account = Depends(require_role("student"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        rows = db.scalars(select(CareerRequest).where(CareerRequest.student_id == account.id).order_by(CareerRequest.created_at.desc())).all()
        return [{"id": row.id, "requestType": row.request_type, "data": row.data, "fileName": row.uploaded_file_name, "createdAt": row.created_at.isoformat(), "status": row.data.get("emailStatus", "received")} for row in rows]


@app.get("/api/v1/admin/career-guidance/requests")
def list_admin_career_requests(account: Account = Depends(require_role("admin"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        rows = db.scalars(select(CareerRequest).where(CareerRequest.request_type != "event_interest").order_by(CareerRequest.created_at.desc())).all()
        return [
            {
                "id": row.id,
                "requestType": row.request_type,
                "data": row.data,
                "fileName": row.uploaded_file_name,
                "hasAttachment": bool(row.uploaded_file_path and Path(row.uploaded_file_path).is_file()),
                "createdAt": row.created_at.isoformat(),
                "status": row.data.get("emailStatus", "received"),
            }
            for row in rows
        ]


@app.get("/api/v1/admin/career-guidance/requests/{request_id}/cv")
def download_career_request_cv(request_id: str, account: Account = Depends(require_role("admin"))) -> FileResponse:
    with Session(engine) as db:
        request = db.get(CareerRequest, request_id)
        if not request or not request.uploaded_file_path or not Path(request.uploaded_file_path).is_file():
            raise HTTPException(404, "Attached CV not found")
        path = Path(request.uploaded_file_path)
        return FileResponse(path, filename=request.uploaded_file_name or path.name)


@app.post("/api/v1/admin/career-guidance/requests/{request_id}/email")
def email_career_request(
    request_id: str,
    payload: CareerRequestEmailPayload,
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    with Session(engine) as db:
        request = db.get(CareerRequest, request_id)
        if not request:
            raise HTTPException(404, "Career request not found")
        student_email = str(request.data.get("email", "")).strip()
        student_name = str(request.data.get("name", "student")).strip() or "student"
        if not student_email or "@" not in student_email:
            raise HTTPException(422, "The request does not contain a valid student email")

        if payload.action != request.request_type:
            raise HTTPException(422, "This email action does not match the request type")

        event_details = os.getenv(
            "EVENT_DETAILS",
            "18 November 2026, 8:00 AM–3:30 PM, Auditorium 5, Level 3. Bring the QR confirmation to the entrance.",
        )
        if payload.action == "event_interest":
            subject = "APU NEXT | Event registration confirmation"
            body = f"Hi {student_name},\n\nYour interest in the SD Guthrie Industry Visit has been received.\n\nEvent details:\n{event_details}\n\nYour QR confirmation is attached. Please show it at the entrance.\n\nRegards,\nAPU NEXT Career Centre"
            status = send_email(student_email, subject, body, attachment_path=str(EVENT_QR_PATH))
        elif payload.action == "mock_interview":
            link = os.getenv("MOCK_INTERVIEW_SCHEDULING_URL", "https://docs.google.com/forms/d/e/1FAIpQLScPAPORcTC9u0JMkn5DEf8DYUvGA2axDPrCAzrZSTilLJDfXA/viewform")
            subject = "APU NEXT | Choose your mock interview date"
            body = f"Hi {student_name},\n\nPlease choose a date through the link attached for your mock interview with the career admin. {link}\n\nRegards\nAPU NEXT Career Centre"
            status = send_email(student_email, subject, body)
        else:
            review = os.getenv(
                "CV_REVIEW_MESSAGE",
                "Your CV review is complete.\nYour experience is clearly presented.\nConsider adding more measurable achievements.\nPlease review your profile for further career guidance.",
            )
            subject = "APU NEXT | Your CV review"
            status = send_email(student_email, subject, f"Hi {student_name},\n\n{review}\n\nRegards,\nAPU NEXT Career Centre")

        if status != "sent":
            detail = "Email delivery is not configured" if status == "not_configured" else "The email provider rejected or could not deliver the message"
            raise HTTPException(503, detail)
        request.data = {**request.data, "emailStatus": "sent", "emailAction": payload.action, "emailSentAt": datetime.utcnow().isoformat()}
        db.commit()
        return {"status": "sent", "requestId": request_id, "recipient": student_email}


# ---------------------------------------------------------------------------
# Career Support: staff time slots, the staff booking queue and peer requests
# ---------------------------------------------------------------------------


def _student_summary(db: Session, account_id: str | None) -> dict[str, Any] | None:
    if not account_id:
        return None
    account = db.get(Account, account_id)
    if not account:
        return None
    student = db.get(Student, account_id)
    profile = student.data if student else {}
    locations = profile.get("preferredLocations") or []
    return {
        "id": account.id,
        "name": account.name,
        "email": account.email,
        "programme": str(profile.get("degree") or ""),
        "location": str(locations[0]) if locations else "",
        "initials": "".join(part[0] for part in account.name.split()[:2]).upper(),
    }


def _slot_taken_count(db: Session, slot_id: str, exclude_booking_id: str | None = None) -> int:
    query = select(func.count()).select_from(CareerSupportBooking).where(
        CareerSupportBooking.slot_id == slot_id,
        CareerSupportBooking.status.in_(career_support.SLOT_HOLDING_STATUSES),
    )
    if exclude_booking_id:
        query = query.where(CareerSupportBooking.id != exclude_booking_id)
    return int(db.scalar(query) or 0)


def _slot_result(db: Session, slot: CareerSupportSlot) -> dict[str, Any]:
    staff = db.get(Account, slot.staff_id)
    taken = _slot_taken_count(db, slot.id)
    return {
        "id": slot.id,
        "service": slot.service,
        "startsAt": career_support.iso_utc(slot.starts_at),
        "durationMinutes": slot.duration_minutes,
        "mode": slot.mode,
        "location": slot.location,
        "capacity": slot.capacity,
        "booked": taken,
        "remaining": max(slot.capacity - taken, 0),
        "status": slot.status,
        "staffName": staff.name if staff else "Career Centre",
    }


def _usable_slot(db: Session, slot_id: str, service: str, exclude_booking_id: str | None = None) -> CareerSupportSlot:
    slot = db.get(CareerSupportSlot, slot_id)
    if not slot or slot.status != "open" or not career_support.slot_matches_service(slot.service, service):
        raise HTTPException(404, "That time slot is no longer available")
    if slot.starts_at <= career_support.utc_now():
        raise HTTPException(409, "That time slot has already started")
    if _slot_taken_count(db, slot.id, exclude_booking_id) >= slot.capacity:
        raise HTTPException(409, "That time slot was just taken. Choose another or join the queue")
    return slot


def _booking_viewer_side(booking: CareerSupportBooking, account: Account) -> str:
    if account.role == "admin" and booking.provider == "staff":
        return "staff"
    if account.id == booking.requester_id:
        return "requester"
    if booking.provider == "peer" and account.id == booking.recipient_id:
        return "recipient"
    raise HTTPException(403, "This request belongs to someone else")


def _booking_result(db: Session, booking: CareerSupportBooking, viewer_side: str) -> dict[str, Any]:
    data = booking.data or {}
    slot = db.get(CareerSupportSlot, booking.slot_id) if booking.slot_id else None
    staff = db.get(Account, booking.staff_id) if booking.staff_id else None
    requester = data.get("requester") or _student_summary(db, booking.requester_id) or {}
    recipient = _student_summary(db, booking.recipient_id) if booking.provider == "peer" else None
    if recipient and booking.status not in ("accepted", "completed"):
        recipient.pop("email", None)
    cv_visible = bool(data.get("cvFileName")) and (viewer_side in ("requester", "staff") or bool(data.get("details", {}).get("shareCv")))
    return {
        "id": booking.id,
        "kind": booking.kind,
        "provider": booking.provider,
        "status": booking.status,
        "awaiting": data.get("awaiting", ""),
        "scheduledAt": career_support.iso_utc(booking.scheduled_at),
        "durationMinutes": slot.duration_minutes if slot else int(data.get("durationMinutes") or 45),
        "mode": slot.mode if slot else data.get("mode", ""),
        "location": slot.location if slot else data.get("location", ""),
        "slotId": booking.slot_id,
        "availability": data.get("availability", ""),
        "details": data.get("details", {}),
        "requester": requester,
        "recipient": recipient,
        "staffName": staff.name if staff else (_slot_result(db, slot)["staffName"] if slot else ""),
        "cvFileName": data.get("cvFileName") if cv_visible else None,
        "feedback": data.get("feedback", ""),
        "history": booking.history or [],
        "createdAt": career_support.iso_utc(booking.created_at),
        "updatedAt": career_support.iso_utc(booking.updated_at),
        "viewerSide": viewer_side,
        "isDemo": bool(booking.is_demo),
        "actions": career_support.available_actions(booking.status, str(data.get("awaiting") or ""), booking.provider, viewer_side),
    }


@app.get("/api/v1/career-support/slots")
def list_open_support_slots(service: str = Query("cv_review", pattern="^(cv_review|mock_interview)$"), account: Account = Depends(require_role("student"))) -> list[dict[str, Any]]:
    now = career_support.utc_now()
    with Session(engine) as db:
        slots = db.scalars(
            select(CareerSupportSlot)
            .where(CareerSupportSlot.status == "open", CareerSupportSlot.starts_at > now, CareerSupportSlot.service.in_((service, "both")))
            .order_by(CareerSupportSlot.starts_at)
            .limit(200)
        ).all()
        return [result for slot in slots if (result := _slot_result(db, slot))["remaining"] > 0]


@app.get("/api/v1/career-support/peers")
def search_support_peers(q: str = Query("", max_length=80), account: Account = Depends(require_role("student"))) -> list[dict[str, Any]]:
    term = " ".join(q.split())
    with Session(engine) as db:
        query = select(Account).where(Account.role == "student", Account.id != account.id)
        if term:
            query = query.where(func.lower(Account.name).contains(term.lower()))
        rows = db.scalars(query.order_by(Account.name).limit(8)).all()
        peers = []
        for row in rows:
            summary = _student_summary(db, row.id) or {}
            summary.pop("email", None)
            student = db.get(Student, row.id)
            summary["skills"] = [str(skill) for skill in (student.data.get("skills") or [])[:3]] if student else []
            summary["isDemo"] = bool(row.is_demo)
            peers.append(summary)
        return peers


@app.post("/api/v1/career-support/bookings", status_code=201)
def create_support_booking(payload: CareerSupportBookingPayload, account: Account = Depends(require_role("student"))) -> dict[str, Any]:
    try:
        details = career_support.validate_request_details(payload.kind, payload.details)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    if payload.kind == "cv_review" and payload.provider != "staff":
        raise HTTPException(422, "CV reviews are done by the Career Centre")
    now = career_support.utc_now()
    with Session(engine) as db:
        student = db.get(Student, account.id)
        has_cv = bool(student and student.cv_file_path and Path(student.cv_file_path).is_file())
        if payload.kind == "cv_review" and not has_cv:
            raise HTTPException(422, "Upload your CV in My Profile first")
        requester = _student_summary(db, account.id)
        open_same_query = select(func.count()).select_from(CareerSupportBooking).where(
            CareerSupportBooking.requester_id == account.id,
            CareerSupportBooking.kind == payload.kind,
            CareerSupportBooking.provider == payload.provider,
            CareerSupportBooking.status.in_(career_support.OPEN_STATUSES),
        )
        if payload.provider == "peer":
            open_same_query = open_same_query.where(CareerSupportBooking.recipient_id == payload.peer_id)
        open_same = int(db.scalar(open_same_query) or 0)
        if open_same >= (1 if payload.provider == "peer" else 2):
            raise HTTPException(409, "You already have an open request like this one. You can find it in My Requests")
        data: dict[str, Any] = {
            "details": details,
            "requester": requester,
            "cvFileName": student.cv_file_name if has_cv and (payload.kind == "cv_review" or details.get("shareCv")) else None,
            "availability": payload.availability.strip(),
        }
        booking = CareerSupportBooking(id=str(uuid.uuid4()), kind=payload.kind, provider=payload.provider, requester_id=account.id, data=data, created_at=now, updated_at=now)
        if payload.provider == "staff":
            if payload.slot_id:
                slot = _usable_slot(db, payload.slot_id, payload.kind)
                booking.slot_id, booking.scheduled_at, booking.staff_id = slot.id, slot.starts_at, slot.staff_id
                booking.status = "pending"
                data["awaiting"] = "staff"
                booking.history = [career_support.history_entry("pending", account.name, "", now, slot.starts_at)]
            elif payload.join_queue:
                if not payload.availability.strip():
                    raise HTTPException(422, "Tell the Career Centre when you are usually free")
                booking.status = "queued"
                data["awaiting"] = "staff"
                booking.history = [career_support.history_entry("queued", account.name, "", now)]
            else:
                raise HTTPException(422, "Choose a time slot or join the queue")
        else:
            peer = db.get(Account, payload.peer_id or "")
            if not peer or peer.role != "student" or peer.id == account.id:
                raise HTTPException(422, "Choose another registered student")
            try:
                proposed = career_support.parse_client_time(payload.proposed_time)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            if proposed <= now:
                raise HTTPException(422, "Propose a time in the future")
            booking.recipient_id, booking.scheduled_at = peer.id, proposed
            booking.status = "pending"
            data["awaiting"] = "recipient"
            data["durationMinutes"] = 45
            booking.history = [career_support.history_entry("pending", account.name, "", now, proposed)]
        booking.data = data
        db.add(booking)
        db.commit()
        db.refresh(booking)
        return _booking_result(db, booking, "requester")


@app.get("/api/v1/career-support/bookings")
def list_support_bookings(account: Account = Depends(require_role("student"))) -> dict[str, list[dict[str, Any]]]:
    with Session(engine) as db:
        sent = db.scalars(select(CareerSupportBooking).where(CareerSupportBooking.requester_id == account.id).order_by(CareerSupportBooking.created_at.desc())).all()
        received = db.scalars(select(CareerSupportBooking).where(CareerSupportBooking.provider == "peer", CareerSupportBooking.recipient_id == account.id).order_by(CareerSupportBooking.created_at.desc())).all()
        return {
            "sent": [_booking_result(db, item, "requester") for item in sent],
            "received": [_booking_result(db, item, "recipient") for item in received],
        }


def _act_on_booking(booking_id: str, payload: CareerSupportActionPayload, account: Account, staff_route: bool, background_tasks: BackgroundTasks | None = None) -> dict[str, Any]:
    with Session(engine) as db:
        booking = db.get(CareerSupportBooking, booking_id)
        if not booking:
            raise HTTPException(404, "Request not found")
        side = _booking_viewer_side(booking, account)
        if staff_route != (side == "staff"):
            raise HTTPException(403, "Use the matching page for this request")
        new_time: datetime | None = None
        if payload.slot_id and side == "staff" and payload.action in ("accept", "reschedule"):
            slot = _usable_slot(db, payload.slot_id, booking.kind, exclude_booking_id=booking.id)
            booking.slot_id, booking.staff_id, new_time = slot.id, slot.staff_id, slot.starts_at
        elif payload.proposed_time and payload.action in ("accept", "reschedule"):
            try:
                new_time = career_support.parse_client_time(payload.proposed_time)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            if side == "staff" and new_time != booking.scheduled_at:
                booking.slot_id = None
        if side == "staff" and payload.action == "accept" and booking.status == "pending" and booking.slot_id and new_time is None:
            _usable_slot(db, booking.slot_id, booking.kind, exclude_booking_id=booking.id)
        try:
            career_support.apply_transition(booking, side, payload.action, actor_name=account.name, new_time=new_time, note=payload.note, feedback=payload.feedback)
        except career_support.TransitionError as error:
            raise HTTPException(409, str(error)) from error
        if side == "staff" and not booking.staff_id:
            booking.staff_id = account.id
        booking.updated_at = career_support.utc_now()
        db.commit()
        db.refresh(booking)
        if side == "staff" and payload.action == "accept" and booking.status == "accepted":
            student = db.get(Account, booking.requester_id)
            if student:
                run_later(background_tasks, notify_session_confirmed, booking.id, student.name, student.email, career_support.SERVICE_LABELS.get(booking.kind, "Career Support session"), booking.scheduled_at, bool(student.is_demo))
        return _booking_result(db, booking, side)


@app.post("/api/v1/career-support/bookings/{booking_id}/actions")
def act_on_support_booking(booking_id: str, payload: CareerSupportActionPayload, account: Account = Depends(require_role("student"))) -> dict[str, Any]:
    return _act_on_booking(booking_id, payload, account, staff_route=False)


@app.get("/api/v1/career-support/bookings/{booking_id}/cv")
def download_support_booking_cv(booking_id: str, account: Account = Depends(require_role("student", "admin"))) -> FileResponse:
    with Session(engine) as db:
        booking = db.get(CareerSupportBooking, booking_id)
        if not booking:
            raise HTTPException(404, "Request not found")
        side = _booking_viewer_side(booking, account)
        details = (booking.data or {}).get("details", {})
        if side == "recipient" and not details.get("shareCv"):
            raise HTTPException(403, "The student did not share their CV")
        student = db.get(Student, booking.requester_id)
        if not (booking.data or {}).get("cvFileName") or not student or not student.cv_file_path or not Path(student.cv_file_path).is_file():
            raise HTTPException(404, "The CV is no longer on the student's profile")
        path = Path(student.cv_file_path)
        return FileResponse(path, filename=student.cv_file_name or path.name)


@app.get("/api/v1/admin/career-support/slots")
def list_staff_support_slots(account: Account = Depends(require_role("admin"))) -> list[dict[str, Any]]:
    since = career_support.utc_now() - timedelta(days=1)
    with Session(engine) as db:
        slots = db.scalars(select(CareerSupportSlot).where(CareerSupportSlot.status == "open", CareerSupportSlot.starts_at > since).order_by(CareerSupportSlot.starts_at).limit(500)).all()
        return [_slot_result(db, slot) for slot in slots]


@app.post("/api/v1/admin/career-support/slots", status_code=201)
def create_staff_support_slots(payload: CareerSupportSlotPayload, account: Account = Depends(require_role("admin"))) -> list[dict[str, Any]]:
    try:
        first = career_support.parse_client_time(payload.starts_at)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    if first <= career_support.utc_now():
        raise HTTPException(422, "Choose a time in the future")
    location = " ".join(payload.location.split())
    if not location:
        raise HTTPException(422, "Add a room or a meeting link")
    created = []
    with Session(engine) as db:
        for week in range(payload.repeat_weeks + 1):
            slot = CareerSupportSlot(id=str(uuid.uuid4()), staff_id=account.id, service=payload.service, starts_at=first + timedelta(weeks=week), duration_minutes=payload.duration_minutes, mode=payload.mode, location=location, capacity=payload.capacity, status="open")
            db.add(slot)
            created.append(slot)
        db.commit()
        return [_slot_result(db, slot) for slot in created]


@app.delete("/api/v1/admin/career-support/slots/{slot_id}")
def remove_staff_support_slot(slot_id: str, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    with Session(engine) as db:
        slot = db.get(CareerSupportSlot, slot_id)
        if not slot or slot.status != "open":
            raise HTTPException(404, "Time slot not found")
        slot.status = "removed"
        moved = 0
        for booking in db.scalars(select(CareerSupportBooking).where(CareerSupportBooking.slot_id == slot_id, CareerSupportBooking.status.in_(career_support.SLOT_HOLDING_STATUSES))).all():
            booking.status, booking.slot_id, booking.scheduled_at = "queued", None, None
            booking.data = {**(booking.data or {}), "awaiting": "staff"}
            booking.history = [*(booking.history or []), career_support.history_entry("queued", account.name, "The Career Centre removed this time slot, so the request is back in the queue")]
            moved += 1
        db.commit()
        return {"removed": slot_id, "requestsMovedToQueue": moved}


@app.get("/api/v1/admin/career-support/bookings")
def list_staff_support_bookings(account: Account = Depends(require_role("admin"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        rows = db.scalars(select(CareerSupportBooking).where(CareerSupportBooking.provider == "staff").order_by(CareerSupportBooking.created_at.desc()).limit(500)).all()
        return [_booking_result(db, row, "staff") for row in rows]


@app.post("/api/v1/admin/career-support/bookings/{booking_id}/actions")
def act_on_staff_support_booking(booking_id: str, payload: CareerSupportActionPayload, account: Account = Depends(require_role("admin")), background_tasks: BackgroundTasks = None) -> dict[str, Any]:  # type: ignore[assignment]
    return _act_on_booking(booking_id, payload, account, staff_route=True, background_tasks=background_tasks)


@app.get("/api/v1/opportunities")
def list_opportunities(status: str = "Approved", account: Account = Depends(current_account)) -> list[dict[str, Any]]:
    if status != "Approved" and account.role != "admin":
        raise HTTPException(403, "Only Career Centre staff can view unpublished opportunities")
    with Session(engine) as db:
        items = db.scalars(select(OpportunityRecord).where(OpportunityRecord.status == status)).all()
        return [student_opportunity_view(item.data) if account.role == "student" else item.data for item in items]


_STUDENT_HIDDEN_OPPORTUNITY_FIELDS = {
    "sourceLabel", "sourceType", "careerjetListingId", "careerjetFingerprint", "careerjetOriginalUrl",
    "careerjetDate", "careerjetSite", "careerjetSearchProgrammeId",
    "importedAt", "lastCheckedAt", "reviewStatus", "reviewReason",
    "publishedAt", "availabilityStatus", "availabilityCheckMessage",
}


def student_opportunity_view(data: dict[str, Any]) -> dict[str, Any]:
    visible = {key: value for key, value in data.items() if key not in _STUDENT_HIDDEN_OPPORTUNITY_FIELDS}
    if data.get("sourceType") == "careerjet":
        visible.pop("sourceUrl", None)
    return visible


def careerjet_search(request: Request, keywords: str, location: str, page: int) -> dict[str, Any]:
    refresh_careerjet_ip_status()
    api_key = os.getenv("CAREERJET_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(503, "Careerjet search is not configured. Add CAREERJET_API_KEY to backend/.env.")

    user_ip = request.client.host if request.client else ""
    if user_ip in ("127.0.0.1", "::1", "localhost"):
        user_ip = os.getenv("CAREERJET_USER_IP", "").strip()
    if not user_ip:
        raise HTTPException(
            503,
            "Careerjet requires the searcher's IP address. For local testing, set CAREERJET_USER_IP in backend/.env to your public IP, or test from the configured public site.",
        )

    user_agent = request.headers.get("user-agent", "").strip()
    referer = os.getenv("CAREERJET_PUBLISHER_URL", "").strip() or request.headers.get("referer", "").strip()
    parsed_referer = urlparse(referer)
    if not user_agent or parsed_referer.scheme not in {"http", "https"} or not parsed_referer.netloc:
        raise HTTPException(400, "Careerjet requires a browser user-agent and publisher page URL.")

    params = urlencode({
        "locale_code": "en_MY",
        "keywords": keywords.strip(),
        "location": location.strip(),
        "user_ip": user_ip,
        "user_agent": user_agent,
        "page": page,
        "pagesize": 10,
    })
    credentials = base64.b64encode(f"{api_key}:".encode()).decode("ascii")
    upstream_request = urllib_request.Request(
        f"{CAREERJET_API_URL}?{params}",
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/json",
            "Referer": referer,
        },
        method="GET",
    )
    try:
        with urllib_request.urlopen(upstream_request, timeout=10) as response:
            data = json.loads(response.read())
    except urllib_error.HTTPError as error:
        try:
            response_body = json.loads(error.read(2048))
        except (json.JSONDecodeError, UnicodeDecodeError):
            response_body = {}
        upstream_message = response_body.get("error", "") if isinstance(response_body, dict) else ""
        if error.code == 403:
            denied_ip = re.fullmatch(
                r"Unauthorized access from IP\s+([0-9a-fA-F:.]+)",
                upstream_message.strip(),
                re.IGNORECASE,
            )
            if denied_ip:
                raise HTTPException(
                    502,
                    f"Careerjet rejected the requester IP sent in user_ip ({denied_ip.group(1)}). Check that CAREERJET_USER_IP is the searcher's current public IP; if it is correct, ask Careerjet whether this IP is authorized for the publisher API key.",
                ) from error
            raise HTTPException(
                502,
                "Careerjet denied the request (HTTP 403). Verify that the API key is active and CAREERJET_PUBLISHER_URL exactly matches a page on the publisher website registered to that key.",
            ) from error
        raise HTTPException(502, f"Careerjet search failed (HTTP {error.code}). Please try again later.") from error
    except urllib_error.URLError as error:
        raise HTTPException(502, "Careerjet could not be reached. Check the backend's internet connection and try again.") from error
    except (TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise HTTPException(502, "Careerjet returned an invalid response or timed out. Please try again.") from error

    if not isinstance(data, dict):
        raise HTTPException(502, "Careerjet returned an unexpected response.")
    jobs = data.get("jobs", [])
    if not isinstance(jobs, list):
        jobs = []
    return {
        "type": data.get("type", ""),
        "hits": data.get("hits", 0),
        "message": data.get("message", ""),
        "pages": data.get("pages", 0),
        "page": page,
        "jobs": [job for job in jobs if isinstance(job, dict)],
        "locations": data.get("locations", []),
    }


@app.get("/api/v1/admin/careerjet/ip-status")
def careerjet_ip_status(account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    return refresh_careerjet_ip_status()


@app.post("/api/v1/admin/careerjet/discover")
def discover_careerjet_opportunities(
    payload: CareerjetDiscoveryPayload,
    request: Request,
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    programme = get_programme(payload.programme_id)
    if not programme or not programme["active"]:
        raise HTTPException(422, "Choose an active programme from the APU catalogue")
    selected_skills = list(dict.fromkeys(payload.skills))
    invalid_skills = [skill for skill in selected_skills if skill not in programme["skills"]]
    if invalid_skills:
        raise HTTPException(422, "Choose suggested skills from the selected programme")

    terms: list[str] = []
    if selected_skills:
        terms = [f"{keyword} internship {skill}" for keyword in programme["searchKeywords"][:2] for skill in selected_skills[:2]]
    else:
        terms = [f"{keyword} internship" for keyword in programme["searchKeywords"][:3]]
    queries = list(dict.fromkeys(term.strip() for term in terms if term.strip()))[:3]

    jobs: list[dict[str, Any]] = []
    locations: list[str] = []
    total_hits = 0
    pages = 0
    seen: set[str] = set()
    for query in queries:
        result = careerjet_search(request, query, payload.location, payload.page)
        total_hits += int(result.get("hits") or 0)
        pages = max(pages, int(result.get("pages") or 0))
        locations.extend(value for value in result.get("locations", []) if isinstance(value, str))
        for job in result["jobs"]:
            url = str(job.get("url") or "").strip().lower().rstrip("/")
            title_key = re.sub(r"\W+", " ", str(job.get("title") or "").lower()).strip()
            company_key = re.sub(r"\W+", " ", str(job.get("company") or "").lower()).strip()
            key = url or f"{title_key}|{company_key}"
            if key and key not in seen:
                seen.add(key)
                jobs.append(job)

    return {
        "type": "JOBS",
        "hits": len(jobs),
        "totalHits": total_hits,
        "message": f"{len(jobs)} distinct listings found across {len(queries)} programme searches",
        "pages": pages,
        "page": payload.page,
        "hasMore": pages > payload.page,
        "queries": queries,
        "jobs": jobs,
        "locations": list(dict.fromkeys(locations)),
    }


@app.get("/api/v1/admin/careerjet/opportunities")
def list_careerjet_opportunities(
    status: str = Query(default="all", pattern="^(all|Pending Review|Approved|Rejected|Archived)$"),
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    with Session(engine) as db:
        items = [
            item for item in db.scalars(select(OpportunityRecord)).all()
            if item.data.get("sourceType") == "careerjet"
            and (status == "all" or item.status == status)
        ]
        return {
            "stats": {
                "imported": len(items),
                "pending": sum(item.status == "Pending Review" for item in items),
                "published": sum(item.status == "Approved" for item in items),
            },
            "opportunities": [
                {"opportunity": item.data, "status": item.status, "importedAt": item.data.get("importedAt"), "lastCheckedAt": item.data.get("lastCheckedAt")}
                for item in sorted(items, key=lambda row: row.created_at, reverse=True)
            ],
        }


def _plain_listing_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", value))).strip()


def _normalised_duplicate_text(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


@app.post("/api/v1/admin/careerjet/import")
def import_careerjet_opportunity(
    payload: CareerjetImportPayload,
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    programme = get_programme(payload.programme_id)
    if not programme:
        raise HTTPException(422, "Choose a programme from the APU catalogue")
    job = payload.job
    original_url = str(job.get("url") or "").strip()
    parsed_url = urlparse(original_url)
    if parsed_url.scheme != "https" or not parsed_url.netloc:
        raise HTTPException(422, "This listing does not include a valid secure application URL")

    title = _plain_listing_text(job.get("title"))
    company = _plain_listing_text(job.get("company"))
    location = _plain_listing_text(job.get("locations"))
    description = _plain_listing_text(job.get("description"))
    fingerprint = hashlib.sha256(original_url.rstrip("/").lower().encode()).hexdigest()
    external_id = str(job.get("id") or "").strip() or None
    title_key, company_key, location_key = map(_normalised_duplicate_text, (title, company, location))
    with Session(engine) as db:
        existing_items = db.scalars(select(OpportunityRecord)).all()
        duplicate = next((item for item in existing_items if
            external_id is not None and item.data.get("careerjetListingId") == external_id
            or str(item.data.get("careerjetOriginalUrl", item.data.get("applicationUrl", ""))).rstrip("/").lower() == original_url.rstrip("/").lower()
            or (
                title_key and company_key and location_key
                and _normalised_duplicate_text(item.data.get("title")) == title_key
                and _normalised_duplicate_text(item.data.get("company")) == company_key
                and _normalised_duplicate_text(item.data.get("location")) == location_key
            )
        ), None)
        if duplicate:
            return {"duplicate": True, "opportunity": duplicate.data, "status": duplicate.status}

        opportunity_id = f"careerjet-{fingerprint[:20]}"
        found_skills = [skill for skill in programme["skills"] if skill.lower() in description.lower()]
        imported_at = datetime.utcnow().isoformat()
        data = {
            "id": opportunity_id,
            "title": title,
            "company": company,
            "logoKey": "",
            "industry": "",
            "location": location,
            "workMode": "Not specified",
            "roleType": "Internship",
            "degreeTarget": programme["name"],
            "experienceLevel": "",
            "duration": "",
            "allowance": _plain_listing_text(job.get("salary")),
            "deadline": "",
            "matchScore": 0,
            "matchExplanation": "",
            "skills": found_skills,
            "summary": description,
            "responsibilities": [],
            "requirements": [],
            "isDemoListing": False,
            "approvalStatus": "Pending Review",
            "postedByEmployer": False,
            "sourceType": "careerjet",
            "sourceLabel": "Careerjet import",
            "sourceUrl": original_url,
            "applicationUrl": original_url,
            "applicationMode": "external",
            "eligibleMajors": [programme["name"]],
            "careerjetListingId": external_id,
            "careerjetFingerprint": fingerprint,
            "careerjetOriginalUrl": original_url,
            "careerjetDate": _plain_listing_text(job.get("date")),
            "careerjetSite": _plain_listing_text(job.get("site")),
            "careerjetSearchProgrammeId": programme["id"],
            "importedAt": imported_at,
            "lastCheckedAt": imported_at,
            "reviewStatus": "Pending Review",
            "reviewReason": "",
            "availabilityStatus": "Found in Careerjet search",
            "availabilityCheckMessage": "",
        }
        db.add(OpportunityRecord(id=opportunity_id, status="Pending Review", data=data))
        db.add(ApprovalEvent(id=f"{opportunity_id}:imported", opportunity_id=opportunity_id, action="imported_from_careerjet", actor=account.id))
        db.commit()
        return {"duplicate": False, "opportunity": data, "status": "Pending Review"}


@app.put("/api/v1/admin/careerjet/opportunities/{opportunity_id}/decision")
def decide_careerjet_opportunity(
    opportunity_id: str,
    payload: CareerjetDecisionPayload,
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    with Session(engine) as db:
        item = db.get(OpportunityRecord, opportunity_id)
        if not item or item.data.get("sourceType") != "careerjet":
            raise HTTPException(404, "Careerjet opportunity not found")
        if payload.action == "archive":
            if item.status == "Archived":
                raise HTTPException(409, "Opportunity is already archived")
            item.status = "Archived"
            item.data = {**item.data, "approvalStatus": "Archived", "reviewStatus": "Archived"}
            event_action = "careerjet_archived"
        else:
            if item.status != "Pending Review":
                raise HTTPException(409, "Only pending opportunities can be approved or rejected")
            if payload.action == "approve":
                item.status = "Approved"
                item.data = {**item.data, "approvalStatus": "Approved", "reviewStatus": "Approved", "publishedAt": datetime.utcnow().isoformat()}
                event_action = "careerjet_approved"
            else:
                item.status = "Rejected"
                item.data = {**item.data, "approvalStatus": "Rejected", "reviewStatus": "Rejected", "reviewReason": payload.reason.strip()}
                event_action = "careerjet_rejected"

        db.add(ApprovalEvent(id=f"{opportunity_id}:{event_action}:{uuid.uuid4().hex[:8]}", opportunity_id=opportunity_id, action=event_action, actor=account.id))
        matches = []
        if payload.action == "approve":
            for student in db.scalars(select(Student)).all():
                recompute(db, student.id)
            rows = db.scalars(select(Match).where(Match.opportunity_id == opportunity_id, Match.score >= 80)).all()
            for row in rows:
                notify_student_match(db, row.student_id, item.data, row.score)
                matches.append({"studentId": row.student_id, "score": row.score, "reasons": row.reasons})
        db.commit()
        return {"opportunity": item.data, "status": item.status, "matches": matches}


@app.post("/api/v1/admin/careerjet/opportunities/{opportunity_id}/refresh")
def refresh_careerjet_opportunity(
    opportunity_id: str,
    request: Request,
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    with Session(engine) as db:
        item = db.get(OpportunityRecord, opportunity_id)
        if not item or item.data.get("sourceType") != "careerjet":
            raise HTTPException(404, "Careerjet opportunity not found")
        query = str(item.data.get("title") or "").strip()[:100]
        location = str(item.data.get("location") or "").strip()[:100]
        if len(query) < 2 or len(location) < 2:
            raise HTTPException(422, "The listing needs a title and location to be checked")
        result = careerjet_search(request, query, location, 1)
        original_url = str(item.data.get("careerjetOriginalUrl") or "").rstrip("/").lower()
        found = any(str(job.get("url") or "").rstrip("/").lower() == original_url for job in result["jobs"])
        checked_at = datetime.utcnow().isoformat()
        availability = "Found in recent Careerjet search" if found else "Needs manual review"
        message = "" if found else "The listing was not found in this exact-title search; Careerjet search results cannot confirm that it has expired."
        item.data = {**item.data, "lastCheckedAt": checked_at, "availabilityStatus": availability, "availabilityCheckMessage": message}
        db.add(ApprovalEvent(id=f"{opportunity_id}:refreshed:{uuid.uuid4().hex[:8]}", opportunity_id=opportunity_id, action="careerjet_refreshed", actor=account.id))
        db.commit()
        return {"opportunity": item.data, "availabilityStatus": availability}


def _validate_web_search_payload(payload: WebSearchDiscoveryPayload) -> None:
    if payload.program not in web_search_discovery.PROGRAMS or payload.location not in web_search_discovery.LOCATIONS:
        raise HTTPException(422, "Choose a supported program and location")


def _create_web_search_run(payload: WebSearchDiscoveryPayload, account: Account) -> tuple[str, datetime]:
    now = datetime.utcnow()
    with Session(engine) as db:
        run = WebSearchRun(
            id=f"web-search-{uuid.uuid4().hex}",
            actor_id=account.id,
            program=payload.program,
            location=payload.location,
            skills=payload.skills,
            queries=[],
            results=[],
            provider="exa",
            raw_results=[],
            errors=[],
            stage="queued",
            progress_events=[],
            started_at=now,
        )
        run_id = run.id
        db.add(run)
        db.commit()
    return run_id, now


def _execute_web_search_run(run_id: str, program: str, location: str, skills: list[str]) -> dict[str, Any]:
    def record_stage(stage: str) -> None:
        with Session(engine) as db:
            run = db.get(WebSearchRun, run_id)
            if not run:
                return
            events = list(run.progress_events or [])
            events.append({"stage": stage, "at": datetime.utcnow().isoformat()})
            run.stage = stage
            run.progress_events = events[-64:]
            db.commit()

    try:
        with Session(engine) as db:
            existing = [item.data for item in db.scalars(select(OpportunityRecord)).all()]
        result = web_search_discovery.discover(
            program,
            location,
            existing,
            skills=skills,
            progress_callback=record_stage,
        )
    except web_search_discovery.DiscoveryConfigurationError as error:
        message = str(error)
        completed_at = datetime.utcnow()
        with Session(engine) as db:
            run = db.get(WebSearchRun, run_id)
            if run:
                run.errors = [message]
                run.stage = "failed"
                run.completed_at = completed_at
                db.commit()
        return {"ok": False, "statusCode": 503, "message": message}
    except (web_search_discovery.DiscoveryError, ValidationError, ValueError) as error:
        message = str(error) if isinstance(error, web_search_discovery.DiscoveryError) else "Search providers returned invalid structured data."
        completed_at = datetime.utcnow()
        with Session(engine) as db:
            run = db.get(WebSearchRun, run_id)
            if run:
                run.errors = [message]
                run.stage = "failed"
                run.completed_at = completed_at
                db.commit()
        return {"ok": False, "statusCode": 502, "message": message}

    completed_at = datetime.utcnow()
    with Session(engine) as db:
        run = db.get(WebSearchRun, run_id)
        if not run:
            return {"ok": False, "statusCode": 500, "message": "The discovery run could not be recorded"}
        run.queries = result["queries"]
        run.results = result["results"]
        run.filtered_out = result["filteredOut"]
        run.fallback_used = result["fallbackUsed"]
        run.limit_reached = result["limitReached"]
        run.date_window = result["dateWindow"]
        run.provider = result["provider"]
        run.estimated_cost = result["estimatedCost"]
        run.raw_results = result["rawResults"]
        run.content_fetches_used = result["contentFetchesUsed"]
        run.processed_result_count = result["processedResultCount"]
        run.search_result_count = result["totalSearchResults"]
        run.valid_result_count = result["validCount"]
        run.errors = result["errors"]
        run.stage = "complete"
        events = list(run.progress_events or [])
        events.append({"stage": "complete", "at": completed_at.isoformat()})
        run.progress_events = events[-64:]
        run.completed_at = completed_at
        started_at = run.started_at
        db.commit()
    return {
        "ok": True,
        "data": {
            "runId": run_id,
            "startedAt": started_at.isoformat(),
            "completedAt": completed_at.isoformat(),
            **result,
        },
    }


@app.post("/api/v1/admin/web-search/discover")
def discover_web_opportunities(
    payload: WebSearchDiscoveryPayload,
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    _validate_web_search_payload(payload)
    run_id, _ = _create_web_search_run(payload, account)
    execution = _execute_web_search_run(run_id, payload.program, payload.location, payload.skills)
    if not execution["ok"]:
        raise HTTPException(execution["statusCode"], execution["message"])
    return execution["data"]


@app.post("/api/v1/admin/web-search/discover/start", status_code=202)
def start_web_search_discovery(
    payload: WebSearchDiscoveryPayload,
    background_tasks: BackgroundTasks,
    account: Account = Depends(require_role("admin")),
) -> dict[str, str]:
    _validate_web_search_payload(payload)
    run_id, started_at = _create_web_search_run(payload, account)
    background_tasks.add_task(_execute_web_search_run, run_id, payload.program, payload.location, payload.skills)
    return {"runId": run_id, "startedAt": started_at.isoformat()}


def _web_search_run_status(run: WebSearchRun) -> dict[str, Any]:
    status = "failed" if run.stage == "failed" else "complete" if run.stage == "complete" else "queued" if run.stage == "queued" else "running"
    prefilter_counts: dict[str, int] = {}
    for item in run.filtered_out or []:
        if item.get("prefilter"):
            key = str(item.get("reasonCode") or "other")
            prefilter_counts[key] = prefilter_counts.get(key, 0) + 1
    result_limit_count = sum(item.get("reasonCode") == "result_limit" for item in (run.filtered_out or []))
    queries = list(run.queries or [])
    fallback_query = queries[-1] if run.fallback_used and queries else None
    planned_queries = queries[:-1] if run.fallback_used else queries
    return {
        "runId": run.id,
        "status": status,
        "stage": run.stage,
        "progressEvents": run.progress_events or [],
        "queries": queries,
        "plannedQueries": planned_queries,
        "fallbackQuery": fallback_query,
        "fallbackReason": (
            f"Open fallback ran after {len(planned_queries)} planned searches returned fewer than {web_search_discovery.MIN_SHOW_RESULTS_BEFORE_FALLBACK} validated listings."
            if run.fallback_used else
            "Open fallback was not run because a search or cost cap was reached."
            if run.limit_reached else
            f"Open fallback was skipped because at least {web_search_discovery.MIN_SHOW_RESULTS_BEFORE_FALLBACK} validated listings were found."
            if run.valid_result_count >= web_search_discovery.MIN_SHOW_RESULTS_BEFORE_FALLBACK else
            "Open fallback was not recorded; inspect run errors for provider failures."
        ),
        "searchesUsed": len(queries),
        "searchLimit": web_search_discovery.EXA_MAX_SEARCHES_PER_RUN,
        "provider": run.provider or "exa",
        "estimatedCost": run.estimated_cost,
        "rawResults": run.raw_results or [],
        "uniqueUrlCount": len({web_search_discovery._normalise_url(str(item.get("url") or "")) for item in (run.raw_results or []) if item.get("url")}),
        "processedResultCount": run.processed_result_count or 0,
        "resultProcessingLimit": web_search_discovery.MAX_RESULTS_PER_RUN,
        "resultLimitCount": result_limit_count,
        "contentFetchesUsed": run.content_fetches_used or 0,
        "contentFetchLimit": web_search_discovery.EXA_MAX_CONTENT_FETCHES_PER_RUN,
        "contentFetchLimitReached": any("page-content fetch limit reached" in str(error).lower() for error in (run.errors or [])),
        "reviewLeadCount": sum(bool(item.get("potentialLead")) for item in (run.results or [])),
        "dateUnknownReviewCount": sum(bool(item.get("dateUnknownReview")) for item in (run.results or [])),
        "totalSearchResults": run.search_result_count,
        "validCount": run.valid_result_count,
        "results": run.results or [],
        "filteredOut": run.filtered_out or [],
        "filteredCount": len(run.filtered_out or []),
        "preFilterRemovedCount": sum(prefilter_counts.values()),
        "preFilterCounts": prefilter_counts,
        "shownCount": run.valid_result_count,
        "fallbackUsed": run.fallback_used,
        "limitReached": run.limit_reached,
        "dateWindow": run.date_window,
        "errors": run.errors or [],
        "startedAt": run.started_at.isoformat(),
        "completedAt": run.completed_at.isoformat() if run.completed_at else None,
    }


@app.get("/api/v1/admin/web-search/runs/latest")
def latest_web_search_run(account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    with Session(engine) as db:
        run = db.scalar(
            select(WebSearchRun)
            .where(WebSearchRun.actor_id == account.id)
            .order_by(WebSearchRun.started_at.desc())
            .limit(1)
        )
        if not run:
            return {"run": None, "activeProvider": "exa"}
        status = _web_search_run_status(run)
        return {
            "run": {
                "runId": status["runId"],
                "startedAt": status["startedAt"],
                "completedAt": status["completedAt"],
                "resultsFound": status["validCount"],
                "errorCount": len(status["errors"]),
                "errors": status["errors"],
                "provider": status["provider"],
                "estimatedCost": status["estimatedCost"],
            }
        }


@app.get("/api/v1/admin/web-search/runs/{run_id}")
def get_web_search_run(run_id: str, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    with Session(engine) as db:
        run = db.get(WebSearchRun, run_id)
        if not run or run.actor_id != account.id:
            raise HTTPException(404, "Web Search run not found")
        return _web_search_run_status(run)


@app.get("/api/v1/admin/web-search/opportunities")
def list_web_search_opportunities(
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    with Session(engine) as db:
        items = [
            item for item in db.scalars(select(OpportunityRecord)).all()
            if item.data.get("sourceType") == "web_search"
        ]
        run_providers = {
            run.id: run.provider
            for run in db.scalars(select(WebSearchRun)).all()
        }
        opportunities = []
        for item in sorted(items, key=lambda row: row.created_at, reverse=True):
            opportunity = dict(item.data)
            opportunity.setdefault(
                "webSearchProvider",
                run_providers.get(str(opportunity.get("webSearchRunId") or ""), "web_search"),
            )
            opportunities.append({"opportunity": opportunity, "status": item.status})
        return {
            "opportunities": opportunities
        }


@app.post("/api/v1/admin/web-search/import")
def import_web_search_opportunity(
    payload: WebSearchImportPayload,
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    with Session(engine) as db:
        run = db.get(WebSearchRun, payload.run_id)
        if not run or run.actor_id != account.id:
            raise HTTPException(404, "Web Search result run not found")
        if payload.result_index >= len(run.results):
            raise HTTPException(404, "Web Search result not found")
        candidate = run.results[payload.result_index]
        source_url = str(candidate.get("sourceUrl") or "")
        if not web_search_discovery.is_public_http_url(source_url):
            raise HTTPException(422, "This result does not have a safe public web page")

        existing_items = db.scalars(select(OpportunityRecord)).all()
        existing_data = [item.data for item in existing_items]
        already_imported, possible_duplicate = web_search_discovery.detect_duplicates(candidate, existing_data)
        if already_imported:
            duplicate = next(
                item for item in existing_items
                if web_search_discovery.detect_duplicates(candidate, [item.data])[0]
            )
            return {"duplicate": True, "opportunity": duplicate.data, "status": duplicate.status}

        application_url = str(candidate.get("applicationUrl") or source_url)
        if not web_search_discovery.is_public_http_url(application_url):
            application_url = source_url
        opportunity_id = f"web-search-{uuid.uuid4().hex[:20]}"
        imported_at = datetime.utcnow().isoformat()
        is_internship = bool(candidate.get("isInternshipPosting"))
        skills = [str(value) for value in candidate.get("requiredSkills", []) if isinstance(value, str)]
        data = {
            "id": opportunity_id,
            "title": str(candidate.get("title") or "Untitled opportunity"),
            "company": str(candidate.get("company") or ""),
            "logoKey": "",
            "industry": str(candidate.get("academicDiscipline") or ""),
            "location": str(candidate.get("location") or run.location),
            "workMode": "Not specified",
            "roleType": "Internship" if is_internship else "Unverified opportunity type",
            "degreeTarget": run.program,
            "experienceLevel": "",
            "duration": str(candidate.get("duration") or ""),
            "allowance": "",
            "deadline": str(candidate.get("applicationDeadline") or ""),
            "matchScore": 0,
            "matchExplanation": "",
            "skills": skills,
            "summary": str(candidate.get("description") or ""),
            "responsibilities": [],
            "requirements": [str(candidate["eligibility"])] if candidate.get("eligibility") else [],
            "isDemoListing": False,
            "approvalStatus": "Pending Review",
            "postedByEmployer": False,
            "sourceType": "web_search",
            "sourceLabel": "Exa import" if str(candidate.get("provider") or "").lower() == "exa" else "Web Search import",
            "webSearchProvider": str(candidate.get("provider") or "web_search").lower(),
            "sourceUrl": source_url,
            "webSearchSourceUrl": source_url,
            "webSearchSourceDomain": str(candidate.get("sourceDomain") or ""),
            "applicationUrl": application_url,
            "applicationMode": "external",
            "eligibleMajors": [run.program],
            "webSearchRunId": run.id,
            "importedAt": imported_at,
            "reviewStatus": "Pending Review",
            "reviewReason": "",
            "possibleDuplicate": possible_duplicate,
            "linkUnverified": bool(candidate.get("linkUnverified")),
            "mayNotBeInternship": not is_internship,
            "isInternshipPosting": is_internship,
            "confidence": candidate.get("confidence"),
        }
        db.add(OpportunityRecord(id=opportunity_id, status="Pending Review", data=data))
        db.add(ApprovalEvent(
            id=f"{opportunity_id}:imported",
            opportunity_id=opportunity_id,
            action="imported_from_web_search",
            actor=account.id,
        ))
        run.imported_count += 1
        candidate["alreadyImported"] = True
        run.results = list(run.results)
        run.results[payload.result_index] = candidate
        db.commit()
        return {"duplicate": False, "opportunity": data, "status": "Pending Review"}


@app.post("/api/v1/opportunities", status_code=201)
def create_opportunity(payload: OpportunityPayload, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    data = dict(payload.opportunity)
    data.update({"approvalStatus": "Approved", "postedByEmployer": False, "isDemoListing": False})
    data.setdefault("sourceLabel", "Career Centre listing")
    data.setdefault("id", f"staff-{uuid.uuid4().hex[:12]}")
    with Session(engine) as db:
        item = OpportunityRecord(id=data["id"], status="Approved", data=data)
        db.add(item)
        db.add(ApprovalEvent(id=f"{data['id']}:published", opportunity_id=data["id"], action="published_by_career_centre", actor=account.id))
        db.flush()
        matched = []
        for student in db.scalars(select(Student)).all():
            result = match_score(student.data, data)
            if result and result["score"] >= 80:
                db.merge(Match(id=f"{student.id}:{data['id']}", student_id=student.id, opportunity_id=data["id"], score=result["score"], components=result["components"], reasons=result["reasons"], is_demo=bool(student.is_demo)))
                matched.append({"studentId": student.id, **result})
                notify_student_match(db, student.id, data, result["score"])
        db.commit()
        return {"opportunity": data, "matches": matched}


@app.post("/api/v1/employer/opportunities", status_code=201)
def submit_employer_opportunity(payload: OpportunityPayload, account: Account = Depends(require_role("employer"))) -> dict[str, Any]:
    data = dict(payload.opportunity)
    profile = account.employer_profile or {}
    data["company"] = str(profile.get("companyName") or account.name)
    data.update({"id": f"employer-{uuid.uuid4().hex[:12]}", "approvalStatus": "Pending Review", "postedByEmployer": True, "isDemoListing": False, "sourceLabel": f"Employer listing · {account.id}"})
    with Session(engine) as db:
        db.add(OpportunityRecord(id=data["id"], status="Pending Review", data=data))
        db.add(ApprovalEvent(id=f"{data['id']}:submitted", opportunity_id=data["id"], action="submitted_by_employer", actor=account.id))
        db.commit()
    return {"opportunity": data, "status": "Pending Review"}


@app.get("/api/v1/employer/opportunities")
def list_own_employer_opportunities(account: Account = Depends(require_role("employer"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        return [item.data for item in db.scalars(select(OpportunityRecord)).all() if item.data.get("sourceLabel") == f"Employer listing · {account.id}"]


def employer_owned_opportunity(db: Session, account: Account, opportunity_id: str) -> OpportunityRecord:
    opportunity = db.get(OpportunityRecord, opportunity_id)
    if not opportunity or opportunity.data.get("sourceLabel") != f"Employer listing · {account.id}":
        raise HTTPException(404, "Company listing not found")
    return opportunity


@app.get("/api/v1/employer/opportunities/{opportunity_id}/applications")
def employer_applications(opportunity_id: str, account: Account = Depends(require_role("employer"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        employer_owned_opportunity(db, account, opportunity_id)
        applications = db.scalars(select(StudentApplication).where(StudentApplication.opportunity_id == opportunity_id).order_by(StudentApplication.applied_at.desc())).all()
        result = []
        for application in applications:
            student_account = db.get(Account, application.student_id)
            student = db.get(Student, application.student_id)
            if not student_account or not student or student_account.role != "student":
                continue
            profile = student.data
            result.append({
                "id": application.id,
                "status": application.status,
                "note": application.note,
                "appliedAt": application.applied_at.isoformat(),
                "resumeShared": application.cv_share_consent,
                "resumeAvailable": bool(application.cv_share_consent and student.cv_file_path and Path(student.cv_file_path).is_file()),
                "isDemo": bool(application.is_demo or student_account.is_demo),
                "student": {
                    "name": student_account.name,
                    "isDemo": bool(student_account.is_demo),
                    "degree": profile.get("degree", ""),
                    "major": profile.get("major", ""),
                    "yearOfStudy": profile.get("yearOfStudy", ""),
                    "bio": profile.get("bio", ""),
                    "skills": profile.get("skills", []),
                    "careerInterests": profile.get("careerInterests") or [],
                    "languages": profile.get("languages") or [],
                    "internshipAvailability": profile.get("internshipAvailability", ""),
                    "projects": profile.get("projects") or [],
                    "certifications": profile.get("certifications") or [],
                    "workExperience": profile.get("workExperience") or [],
                },
            })
        return result


@app.put("/api/v1/employer/applications/{application_id}/status")
def update_employer_application_status(application_id: str, payload: ApplicationStatusPayload, account: Account = Depends(require_role("employer"))) -> dict[str, str]:
    with Session(engine) as db:
        application = db.get(StudentApplication, application_id)
        if not application:
            raise HTTPException(404, "Application not found")
        employer_owned_opportunity(db, account, application.opportunity_id)
        application.status = payload.status
        db.commit()
        return {"id": application.id, "status": application.status}


@app.get("/api/v1/employer/applications/{application_id}/cv")
def employer_application_cv(application_id: str, account: Account = Depends(require_role("employer"))) -> FileResponse:
    with Session(engine) as db:
        application = db.get(StudentApplication, application_id)
        if not application:
            raise HTTPException(404, "Application not found")
        employer_owned_opportunity(db, account, application.opportunity_id)
        if not application.cv_share_consent:
            raise HTTPException(403, "The student has not consented to share their CV")
        student = db.get(Student, application.student_id)
        if not student or not student.cv_file_path or not Path(student.cv_file_path).is_file():
            raise HTTPException(404, "Shared CV is not available")
        return FileResponse(student.cv_file_path, filename=student.cv_file_name or Path(student.cv_file_path).name)


@app.get("/api/v1/admin/opportunities/pending")
def pending_employer_opportunities(account: Account = Depends(require_role("admin"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        return [item.data for item in db.scalars(select(OpportunityRecord).where(OpportunityRecord.status == "Pending Review")).all()]


@app.get("/api/v1/admin/opportunities/summary")
def admin_summary(account: Account = Depends(require_role("admin"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        refresh_all_matches(db)
        db.commit()
        strong_by_opportunity: dict[str, list[Match]] = {}
        for match in db.scalars(select(Match).where(Match.score >= 80)).all():
            strong_by_opportunity.setdefault(match.opportunity_id, []).append(match)
        result = []
        for opp in db.scalars(select(OpportunityRecord)).all():
            if opp.status != "Approved":
                continue
            matches = strong_by_opportunity.get(opp.id, [])
            details = []
            for row in matches:
                student = db.get(Student, row.student_id)
                if student:
                    skills = {str(value).lower() for value in student.data.get("skills", [])}
                    matched_skills = [value for value in opp.data.get("skills", []) if str(value).lower() in skills]
                    details.append({"studentId": student.id, "studentName": student.data.get("name", student.id), "programme": f"{student.data.get('degree', '')} · {student.data.get('major', '')}", "matchedSkills": matched_skills, "score": row.score, "components": row.components, "reasons": row.reasons, "response": row.response})
            # Count only the matches listed, so the number and the list always agree.
            result.append({"opportunity": opp.data, "strongMatches": len(details), "interested": sum(x["response"] == "interested" for x in details), "passed": sum(x["response"] == "passed" for x in details), "matches": details})
        return result


@app.get("/api/v1/admin/opportunities/{opportunity_id}")
def admin_opportunity_detail(opportunity_id: str, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    with Session(engine) as db:
        opportunity = db.get(OpportunityRecord, opportunity_id)
        if not opportunity:
            raise HTTPException(404, "Vacancy not found")
        source_label = str(opportunity.data.get("sourceLabel", ""))
        employer_id = source_label.removeprefix("Employer listing · ")
        employer = db.get(Account, employer_id) if source_label.startswith("Employer listing") else None
        events = db.scalars(select(ApprovalEvent).where(ApprovalEvent.opportunity_id == opportunity_id).order_by(ApprovalEvent.created_at)).all()
        applications = db.scalars(select(StudentApplication).where(StudentApplication.opportunity_id == opportunity_id)).all()
        applicant_rows = []
        for application in applications:
            student_account = db.get(Account, application.student_id)
            if student_account and student_account.role == "student":
                applicant_rows.append({
                    "applicationId": application.id,
                    "studentId": student_account.id,
                    "name": student_account.name,
                    "isDemo": bool(application.is_demo or student_account.is_demo),
                    "status": application.status,
                    "appliedAt": application.applied_at.isoformat(),
                    "resumeShared": application.cv_share_consent,
                })
        return {
            "opportunity": opportunity.data,
            "status": opportunity.status,
            "submittedAt": opportunity.created_at.isoformat(),
            "company": ({
                "id": employer.id,
                "name": employer.name,
                "email": employer.email,
                "profile": employer.employer_profile or {},
                "approvalStatus": employer.approval_status,
            } if employer else None),
            "applicationCount": len(applicant_rows),
            "applicants": applicant_rows,
            "approvalHistory": [{"action": event.action, "actor": event.actor, "createdAt": event.created_at.isoformat()} for event in events],
        }


@app.put("/api/v1/admin/opportunities/{opportunity_id}/decision")
def decide_employer_opportunity(opportunity_id: str, payload: OpportunityDecisionPayload, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    with Session(engine) as db:
        item = db.get(OpportunityRecord, opportunity_id)
        if not item or item.status != "Pending Review":
            raise HTTPException(404, "Pending employer listing not found")
        approved = payload.decision == "approve"
        item.status = "Approved" if approved else "Rejected"
        item.data = {**item.data, "approvalStatus": item.status}
        db.add(ApprovalEvent(id=f"{opportunity_id}:decision:{uuid.uuid4().hex[:8]}", opportunity_id=opportunity_id, action=f"employer_listing_{payload.decision}d", actor=account.id))
        matched = []
        if approved:
            for student in db.scalars(select(Student)).all():
                result = match_score(student.data, item.data)
                if result and result["score"] >= 80:
                    db.merge(Match(id=f"{student.id}:{item.id}", student_id=student.id, opportunity_id=item.id, score=result["score"], components=result["components"], reasons=result["reasons"], is_demo=bool(student.is_demo or item.is_demo)))
                    matched.append({"studentId": student.id, "score": result["score"]})
                    notify_student_match(db, student.id, item.data, result["score"])
        db.commit()
        return {"opportunity": item.data, "matches": matched}


@app.put("/api/v1/opportunities/{opportunity_id}")
def update_opportunity(opportunity_id: str, payload: OpportunityPayload, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    data = dict(payload.opportunity)
    data.update({"id": opportunity_id, "approvalStatus": "Approved", "postedByEmployer": False, "isDemoListing": False})
    data.setdefault("sourceLabel", "Career Centre listing")
    with Session(engine) as db:
        item = db.get(OpportunityRecord, opportunity_id)
        if not item:
            raise HTTPException(404, "Opportunity not found")
        item.data, item.status = data, "Approved"
        db.add(ApprovalEvent(id=f"{opportunity_id}:updated:{uuid.uuid4().hex[:8]}", opportunity_id=opportunity_id, action="career_centre_updated", actor=account.id))
        db.flush()
        for student in db.scalars(select(Student)).all():
            recompute(db, student.id)
        rows = db.scalars(select(Match).where(Match.opportunity_id == opportunity_id, Match.score >= 80)).all()
        matches = [{"studentId": row.student_id, "score": row.score, "components": row.components, "reasons": row.reasons} for row in rows]
        db.commit()
        return {"opportunity": item.data, "matches": matches}


@app.get("/api/v1/students/{student_id}/matches")
def get_matches(student_id: str, account: Account = Depends(current_account)) -> list[dict[str, Any]]:
    if account.role != "admin" and account.id != student_id:
        raise HTTPException(403, "You can only view your own matches")
    with Session(engine) as db:
        recompute(db, student_id)
        db.commit()
        rows = db.scalars(select(Match).where(Match.student_id == student_id, Match.score >= 80)).all()
        return [
            {
                "opportunity": student_opportunity_view(opportunity.data) if account.role == "student" else opportunity.data,
                "score": row.score,
                "components": row.components,
                "reasons": row.reasons,
                "response": row.response,
            }
            for row in rows
            if (opportunity := db.get(OpportunityRecord, row.opportunity_id))
        ]


@app.get("/api/v1/students/{student_id}/applications")
def student_applications(student_id: str, account: Account = Depends(current_account)) -> list[dict[str, Any]]:
    if account.role != "student" or account.id != student_id:
        raise HTTPException(403, "You can only view your own applications")
    with Session(engine) as db:
        applications = db.scalars(select(StudentApplication).where(StudentApplication.student_id == student_id).order_by(StudentApplication.applied_at.desc())).all()
        result = []
        for application in applications:
            opportunity = db.get(OpportunityRecord, application.opportunity_id)
            result.append({
                "id": application.id,
                "opportunityId": application.opportunity_id,
                "title": opportunity.data.get("title", "") if opportunity else "Vacancy no longer available",
                "company": opportunity.data.get("company", "") if opportunity else "",
                "status": application.status,
                "note": application.note,
                "appliedAt": application.applied_at.isoformat(),
                "resumeShared": application.cv_share_consent,
                "applicationMode": opportunity.data.get("applicationMode", "internal") if opportunity else "internal",
            })
        return result


@app.post("/api/v1/applications/{opportunity_id}", status_code=201)
def create_student_application(opportunity_id: str, payload: StudentApplicationPayload, account: Account = Depends(require_role("student"))) -> dict[str, Any]:
    with Session(engine) as db:
        opportunity = db.get(OpportunityRecord, opportunity_id)
        if not opportunity or opportunity.status != "Approved":
            raise HTTPException(404, "Approved vacancy not found")
        application_mode = "external" if opportunity.data.get("applicationMode") == "external" else "internal"
        existing = db.scalar(select(StudentApplication).where(StudentApplication.student_id == account.id, StudentApplication.opportunity_id == opportunity_id))
        match = db.get(Match, f"{account.id}:{opportunity_id}")
        if match:
            match.response = None
        if existing:
            if application_mode == "external":
                db.commit()
                return {
                    "id": existing.id,
                    "opportunityId": opportunity_id,
                    "title": opportunity.data.get("title", ""),
                    "company": opportunity.data.get("company", ""),
                    "status": existing.status,
                    "note": existing.note,
                    "appliedAt": existing.applied_at.isoformat(),
                    "resumeShared": existing.cv_share_consent,
                    "applicationMode": application_mode,
                }
            raise HTTPException(409, "You have already applied to this vacancy")
        application = StudentApplication(
            id=str(uuid.uuid4()),
            student_id=account.id,
            opportunity_id=opportunity_id,
            status="External Application Started" if application_mode == "external" else "Submitted",
            note=(
                "External application website opened from APU NEXT; completion is not confirmed."
                if application_mode == "external"
                else payload.note.strip()
            ),
            cv_share_consent=payload.share_cv if application_mode == "internal" else False,
        )
        db.add(application)
        db.commit()
        return {
            "id": application.id,
            "opportunityId": opportunity_id,
            "title": opportunity.data.get("title", ""),
            "company": opportunity.data.get("company", ""),
            "status": application.status,
            "note": application.note,
            "appliedAt": application.applied_at.isoformat(),
            "resumeShared": application.cv_share_consent,
            "applicationMode": application_mode,
        }


@app.post("/api/v1/students/{student_id}/matches/{opportunity_id}/response")
def respond(student_id: str, opportunity_id: str, payload: ResponsePayload, account: Account = Depends(current_account)) -> dict[str, Any]:
    if account.role != "admin" and account.id != student_id:
        raise HTTPException(403, "You can only respond to your own matches")
    with Session(engine) as db:
        item = db.get(Match, f"{student_id}:{opportunity_id}")
        if not item or item.score < 80:
            raise HTTPException(404, "Strong match not found")
        item.response = payload.response
        db.commit()
        return {"saved": True, "response": item.response}


LEARNING_PROGRAMMES = (
    "Software Engineering",
    "Artificial Intelligence",
    "Information Technology",
    "Data Science/Analytics",
    "Cyber Security",
    "Accounting & Finance (FinTech)",
)
LEARNING_LOCATIONS = ("Kuala Lumpur", "Singapore", "Riyadh", "Dubai", "Doha", "Jakarta")
LEARNING_CATEGORIES = ("videos", "news", "events", "guides", "skills")
LEARNING_EVENT_TYPES = ("apu_in_person", "city_in_person", "online_live", "online_self_paced")
LEARNING_APU_VENUE_TYPES = ("auditorium", "classroom", "computer_lab", "other")
LEARNING_FOCUSES = ("", "cv", "interview", "skills")


def _clean_learning_resource(resource: dict[str, Any]) -> dict[str, Any]:
    title = str(resource.get("title") or "").strip()
    category = str(resource.get("category") or "").strip()
    if not title or len(title) > 180:
        raise HTTPException(422, "Add a title up to 180 characters")
    if category not in LEARNING_CATEGORIES:
        raise HTTPException(422, "Choose a supported resource category")

    programmes = resource.get("programmes", [])
    locations = resource.get("locations", [])
    skills = resource.get("skills", [])
    if not isinstance(programmes, list) or not programmes or any(value not in LEARNING_PROGRAMMES for value in programmes):
        raise HTTPException(422, "Choose at least one valid programme")
    if not isinstance(locations, list) or not locations or any(value not in LEARNING_LOCATIONS for value in locations):
        raise HTTPException(422, "Choose at least one valid location")
    if not isinstance(skills, list) or len(skills) > 30 or any(not isinstance(value, str) for value in skills):
        raise HTTPException(422, "Enter up to 30 skill tags")

    cleaned = {
        "title": title,
        "category": category,
        "description": str(resource.get("description") or "").strip()[:5000],
        "sourceDescription": str(resource.get("sourceDescription") or "").strip()[:2000],
        "sourceName": str(resource.get("sourceName") or "APU Career Centre").strip()[:200],
        "sourceUrl": str(resource.get("sourceUrl") or "").strip()[:2048],
        "imageUrl": str(resource.get("imageUrl") or "").strip()[:2048],
        "imageAlt": str(resource.get("imageAlt") or "").strip()[:200],
        "programmes": list(dict.fromkeys(programmes)),
        "locations": list(dict.fromkeys(locations)),
        "skills": list(dict.fromkeys(value.strip() for value in skills if value.strip()))[:30],
        "eventType": str(resource.get("eventType") or "").strip(),
        "eventCity": str(resource.get("eventCity") or "").strip(),
        "venueType": str(resource.get("venueType") or "").strip(),
        "eventDate": str(resource.get("eventDate") or "").strip(),
        "eventEndDate": str(resource.get("eventEndDate") or "").strip(),
        "startTime": str(resource.get("startTime") or "").strip(),
        "endTime": str(resource.get("endTime") or "").strip(),
        "timezone": str(resource.get("timezone") or "Asia/Kuala_Lumpur").strip()[:80],
        "venueName": str(resource.get("venueName") or "").strip()[:200],
        "building": str(resource.get("building") or "").strip()[:160],
        "room": str(resource.get("room") or "").strip()[:160],
        "address": str(resource.get("address") or "").strip()[:500],
        "onlineUrl": str(resource.get("onlineUrl") or "").strip()[:2048],
        "organizer": str(resource.get("organizer") or "").strip()[:200],
        "registrationUrl": str(resource.get("registrationUrl") or "").strip()[:2048],
        "evergreen": bool(resource.get("evergreen", False)),
        "focus": str(resource.get("focus") or "").strip(),
    }
    if cleaned["focus"] not in LEARNING_FOCUSES:
        raise HTTPException(422, "Choose CV, interview, or skills as the guide focus")
    if category not in {"guides", "skills"}:
        cleaned["focus"] = ""
    elif category == "skills":
        cleaned["focus"] = "skills"
    for key in ("sourceUrl", "onlineUrl", "registrationUrl"):
        value = cleaned[key]
        if value and urlparse(value).scheme not in {"http", "https"}:
            raise HTTPException(422, f"{key} must use an http or https URL")
    if cleaned["imageUrl"] and not (
        re.fullmatch(r"/learning-resource-images/[a-f0-9]{32}\.(?:png|jpg|webp)", cleaned["imageUrl"], re.IGNORECASE)
        or urlparse(cleaned["imageUrl"]).scheme in {"http", "https"}
    ):
        raise HTTPException(422, "Choose a supported uploaded image or a valid https image URL")
    if category == "events":
        if cleaned["eventType"] not in LEARNING_EVENT_TYPES:
            raise HTTPException(422, "Choose an event or course format")
        if cleaned["eventType"] in {"apu_in_person", "city_in_person", "online_live"} and not cleaned["eventDate"]:
            raise HTTPException(422, "Add the event date")
        if cleaned["eventType"] == "apu_in_person" and (cleaned["venueType"] not in LEARNING_APU_VENUE_TYPES or not cleaned["room"]):
            raise HTTPException(422, "Choose an APU venue type and enter its room or venue number")
        if cleaned["eventType"] == "apu_in_person":
            if cleaned["eventCity"] not in LEARNING_LOCATIONS or cleaned["venueType"] not in LEARNING_APU_VENUE_TYPES or not cleaned["room"]:
                raise HTTPException(422, "Choose an APU campus city, venue type, and room or venue number")
            if set(cleaned["locations"]) != {cleaned["eventCity"]}:
                raise HTTPException(422, "An APU campus event should target the selected campus city only")
        if cleaned["eventType"] == "city_in_person" and (cleaned["eventCity"] not in LEARNING_LOCATIONS or not (cleaned["address"] or cleaned["venueName"])):
            raise HTTPException(422, "Add the city venue or address")
        if cleaned["eventType"] == "city_in_person" and set(cleaned["locations"]) != {cleaned["eventCity"]}:
            raise HTTPException(422, "A city event should target the selected event city only")
        if cleaned["eventType"] in {"online_live", "online_self_paced"} and not cleaned["onlineUrl"]:
            raise HTTPException(422, "Add the online course or joining link")
    return cleaned


def _learning_resource_result(item: LearningResource) -> dict[str, Any]:
    return {
        "id": item.id,
        "status": item.status,
        "createdBy": item.created_by,
        "createdAt": item.created_at.isoformat(),
        "updatedAt": item.updated_at.isoformat(),
        "isDemo": bool(item.is_demo),
        **item.data,
    }


@app.post("/api/v1/admin/learning-resources/discover/youtube")
def discover_youtube_learning_resources(
    payload: YouTubeResourceSearchPayload,
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    """Search public YouTube videos and return candidates for staff review."""
    if payload.programme not in LEARNING_PROGRAMMES:
        raise HTTPException(422, "Choose one of the supported programmes")
    if payload.location not in LEARNING_LOCATIONS:
        raise HTTPException(422, "Choose one of the supported locations")
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(503, "YouTube search is not configured. Add YOUTUBE_API_KEY to backend/.env and restart the backend.")

    topic = re.sub(r"\s+", " ", payload.topic).strip()
    query = " ".join(part for part in (payload.programme, payload.location, topic, "tutorial OR career skills") if part)
    params = urlencode({
        "part": "snippet",
        "type": "video",
        "q": query,
        "maxResults": 8,
        "order": "relevance",
        "safeSearch": "strict",
        "key": api_key,
    })
    request = urllib_request.Request(
        f"https://www.googleapis.com/youtube/v3/search?{params}",
        headers={"Accept": "application/json", "User-Agent": "APU-NEXT-Learning-Resources/1.0"},
        method="GET",
    )
    try:
        with urllib_request.urlopen(request, timeout=12) as response:
            data = json.loads(response.read(1_000_000))
    except urllib_error.HTTPError as error:
        try:
            error_data = json.loads(error.read(4096))
            message = error_data.get("error", {}).get("message", "") if isinstance(error_data, dict) else ""
        except (json.JSONDecodeError, UnicodeDecodeError):
            message = ""
        LOGGER.warning("YouTube resource search failed with HTTP %s.", error.code)
        raise HTTPException(502, message or f"YouTube returned HTTP {error.code}.") from error
    except (urllib_error.URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        LOGGER.warning("YouTube resource search could not reach the provider: %s", type(error).__name__)
        raise HTTPException(502, "YouTube could not be reached. Try again shortly.") from error

    candidates = []
    for item in data.get("items", []):
        snippet = item.get("snippet") or {}
        video_id = (item.get("id") or {}).get("videoId")
        if not video_id:
            continue
        thumbnails = snippet.get("thumbnails") or {}
        thumbnail = (thumbnails.get("high") or thumbnails.get("medium") or thumbnails.get("default") or {}).get("url", "")
        candidates.append({
            "videoId": video_id,
            "title": str(snippet.get("title") or "")[:180],
            "description": str(snippet.get("description") or "")[:1000],
            "channelTitle": str(snippet.get("channelTitle") or "")[:200],
            "publishedAt": snippet.get("publishedAt"),
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "thumbnailUrl": thumbnail,
        })
    summary_error = None
    summaries_by_id: dict[str, str] = {}
    if candidates:
        summary_schema = {
            "type": "OBJECT",
            "properties": {
                "summaries": {
                    "type": "ARRAY",
                    "items": {
                        "type": "OBJECT",
                        "properties": {
                            "videoId": {"type": "STRING"},
                            "sentence": {"type": "STRING"},
                        },
                        "required": ["videoId", "sentence"],
                    },
                },
            },
            "required": ["summaries"],
        }
        prompt = (
            "Write exactly one clear, student-facing sentence for each YouTube video. "
            "Use only the supplied title and description. Describe what a student may learn, "
            "without claiming to have watched the video or inventing details. Keep each sentence "
            "under 30 words. Preserve every videoId exactly and return one summary per input. "
            "If the source details are too vague, say only what the title supports.\n\n"
            + json.dumps([
                {"videoId": item["videoId"], "title": item["title"], "description": item["description"]}
                for item in candidates
            ], ensure_ascii=False)
        )
        try:
            generated = web_search_discovery._gemini_json(prompt, summary_schema)
            parsed = YouTubeSummaryBatch.model_validate(generated)
            candidate_ids = {item["videoId"] for item in candidates}
            for item in parsed.summaries:
                if item.videoId not in candidate_ids:
                    continue
                sentence = re.sub(r"\s+", " ", item.sentence).strip()
                boundary = re.search(r"[.!?](?:\s|$)", sentence)
                if boundary:
                    sentence = sentence[:boundary.start() + 1].strip()
                elif sentence:
                    sentence += "."
                summaries_by_id[item.videoId] = sentence[:320]
            if len(summaries_by_id) != len(candidates):
                summary_error = "Gemini summarized some videos only; original descriptions remain available."
        except (web_search_discovery.DiscoveryError, ValidationError) as error:
            LOGGER.warning("Gemini video summary generation failed: %s", type(error).__name__)
            summary_error = "Gemini summaries are unavailable right now; original descriptions are shown instead."

    for item in candidates:
        item["summary"] = summaries_by_id.get(item["videoId"], "")

    return {
        "provider": "YouTube Data API v3",
        "programme": payload.programme,
        "location": payload.location,
        "query": query,
        "summaryError": summary_error,
        "results": candidates,
    }


@app.post("/api/v1/admin/learning-resources/discover/news")
def discover_news_learning_resources(
    payload: NewsResourceSearchPayload,
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    """Search every internal relevance track locally, then use global sources to fill gaps."""
    if payload.programme not in LEARNING_PROGRAMMES:
        raise HTTPException(422, "Choose one of the supported programmes")
    if payload.location not in LEARNING_LOCATIONS:
        raise HTTPException(422, "Choose one of the supported locations")

    location_config = {
        "Kuala Lumpur": ("Malaysia", (
            "mdec.my", "digital.gov.my", "mydigital.gov.my", "gov.my", "talentcorp.com.my",
            "digitalnewsasia.com", "theedgemalaysia.com", "bernama.com", "e27.co", "techinasia.com",
        )),
        "Singapore": ("Singapore", (
            "tech.gov.sg", "imda.gov.sg", "gov.sg", "sginnovate.com", "sgtech.org.sg",
            "channelnewsasia.com", "straitstimes.com", "e27.co", "techinasia.com",
        )),
        "Riyadh": ("Saudi Arabia", (
            "mcit.gov.sa", "sdaia.gov.sa", "spa.gov.sa", "vision2030.gov.sa", "monshaat.gov.sa",
            "arabnews.com", "saudigazette.com.sa", "magnitt.com", "techinasia.com",
        )),
        "Dubai": ("United Arab Emirates", (
            "digitaldubai.ae", "ai.gov.ae", "wam.ae", "dubaifuture.ae", "u.ae", "mohre.gov.ae",
            "thenationalnews.com", "gulfnews.com", "arabianbusiness.com", "magnitt.com",
        )),
        "Doha": ("Qatar", (
            "mcit.gov.qa", "qstp.org.qa", "qna.org.qa", "qf.org.qa",
            "thepeninsulaqatar.com", "gulf-times.com", "dohanews.co", "magnitt.com",
        )),
        "Jakarta": ("Indonesia", (
            "komdigi.go.id", "antaranews.com", "thejakartapost.com", "dailysocial.id",
            "techinasia.com", "e27.co",
        )),
    }
    country, country_domains = location_config[payload.location]
    # Global list includes official research/company updates and newsletters with public web editions.
    global_domains = (
        "tldr.tech", "lastweekin.ai", "importai.substack.com", "jack-clark.net", "ben-evans.com", "a16z.com",
        "openai.com", "deepmind.google", "ai.google", "microsoft.com", "nvidia.com",
        "anthropic.com", "technologyreview.com", "theverge.com", "techcrunch.com", "hbr.org",
    )
    category_terms = (
        ("Hiring & internships", "internship co-op hiring early career recruitment graduate hiring trends"),
        ("Skills & technology trends", "technology skills trends tools emerging technology skills in demand"),
        ("Local industry updates", "local technology industry digital economy market update employers"),
        ("Career advice", "career advice student job applications CV interview early career guidance"),
    )
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=3)
    start_date, end_date = cutoff.date().isoformat(), now.date().isoformat()
    topic = re.sub(r"\s+", " ", payload.topic).strip()
    provider = web_search_discovery.ExaProvider()
    run_id = f"learn-search-{uuid.uuid4().hex[:24]}"
    queries: list[dict[str, Any]] = []
    category_attempts: list[dict[str, Any]] = []
    raw_results: list[dict[str, Any]] = []
    filtered_out: list[dict[str, Any]] = []
    errors: list[str] = []
    configuration_failed = False
    kept_by_category: dict[str, list[dict[str, Any]]] = {category: [] for category, _ in category_terms}
    seen_urls: set[str] = set()

    def within_window(raw_date: Any) -> bool:
        if not raw_date:
            return False
        if isinstance(raw_date, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date.strip()):
            try:
                return cutoff.date() <= date.fromisoformat(raw_date.strip()) <= now.date()
            except ValueError:
                return False
        try:
            parsed = datetime.fromisoformat(str(raw_date).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return cutoff <= parsed.astimezone(timezone.utc) <= now
        except (TypeError, ValueError):
            return False

    relevance_schema = {
        "type": "OBJECT",
        "properties": {"items": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "index": {"type": "INTEGER"}, "relevant": {"type": "BOOLEAN"},
            "reason": {"type": "STRING"}, "sentence": {"type": "STRING"},
        }, "required": ["index", "relevant", "reason", "sentence"]}}},
        "required": ["items"],
    }

    def search_track(category: str, terms: str, scope: str) -> list[dict[str, Any]]:
        domains = country_domains if scope == "country" else global_domains
        selected_country = country.lower() if scope == "country" else None
        search_location = payload.location if scope == "country" else "global"
        query = " ".join(part for part in (payload.programme, search_location, topic, terms) if part)
        if scope == "global":
            query += " newsletter industry insights"
        queries.append({"query": query, "scope": scope, "category": category})
        found = provider.search(query, include_domains=domains, start_date=start_date, end_date=end_date, country=selected_country)
        dated: list[dict[str, Any]] = []
        for item in found:
            if not item.get("url"):
                continue
            compact = {
                "title": str(item.get("title") or "")[:240],
                "snippet": str(item.get("snippet") or "")[:1200],
                "url": str(item.get("url") or ""),
                "publishedDate": item.get("published_date"),
                "provider": "Exa",
                "scope": scope,
                "category": category,
            }
            raw_results.append(compact)
            if not item.get("published_date"):
                filtered_out.append({**compact, "reason": "Publication date is missing."})
            elif not within_window(item.get("published_date")):
                filtered_out.append({**compact, "reason": "Published outside the last three days."})
            else:
                dated.append(item)
        if len(dated) > 8:
            for item in dated[8:]:
                filtered_out.append({
                    "title": str(item.get("title") or "")[:240],
                    "snippet": str(item.get("snippet") or "")[:1200],
                    "url": str(item.get("url") or ""),
                    "publishedDate": item.get("published_date"),
                    "category": category,
                    "scope": scope,
                    "reason": "The per-category review cap was reached.",
                })
        dated = dated[:8]
        if not dated:
            category_attempts.append({"category": category, "scope": scope, "rawCount": len(found), "datedCount": 0, "keptCount": 0})
            return []

        metadata, _ = provider.fetch_resource_metadata([str(item["url"]) for item in dated if item.get("url")])
        records: list[dict[str, Any]] = []
        for item in dated:
            url = str(item.get("url") or "")
            page = metadata.get(url, {})
            published = item.get("published_date") or page.get("published_date")
            if not within_window(published):
                filtered_out.append({"title": str(item.get("title") or ""), "snippet": str(item.get("snippet") or "")[:1200], "url": url, "publishedDate": published, "category": category, "scope": scope, "reason": "Publication date could not be confirmed within the last three days."})
                continue
            title = str(item.get("title") or "")[:180]
            records.append({
                "title": title, "description": "",
                "sourceDescription": str(page.get("text") or item.get("snippet") or "")[:2000],
                "sourceName": urlparse(url).netloc.removeprefix("www."), "sourceUrl": url,
                "imageUrl": str(page.get("image") or ""), "imageAlt": title,
                "publishedAt": published, "author": page.get("author") or "",
                "snippet": str(item.get("snippet") or "")[:500], "provider": "Exa", "sourceScope": scope,
            })
        if not records:
            category_attempts.append({"category": category, "scope": scope, "rawCount": len(found), "datedCount": len(dated), "keptCount": 0})
            return []

        prompt = (
            f"Evaluate items for internal relevance track {category}. Programme={payload.programme}; selected city={payload.location}; source search scope={scope}. "
            "Keep results only when their main subject fits this track and offers a concrete, useful takeaway for students or interns. "
            "Exclude routine company partnerships, promotional releases, and corporate announcements without a student benefit. "
            "Write a short reason and one factual student-facing sentence under 30 words for each item. Use only supplied title and page text. "
            "Return each index exactly once, marking relevant true or false; do not invent facts.\n\n"
            + json.dumps([{"index": index, "title": item["title"], "text": item["sourceDescription"][:1200]} for index, item in enumerate(records)], ensure_ascii=False)
        )
        parsed = NewsRelevanceBatch.model_validate(web_search_discovery._gemini_json(prompt, relevance_schema))
        decisions = {item.index: item for item in parsed.items}
        kept: list[dict[str, Any]] = []
        for index, item in enumerate(records):
            decision = decisions.get(index)
            if not decision or not decision.relevant:
                filtered_out.append({"title": item["title"], "snippet": item["snippet"], "url": item["sourceUrl"], "publishedDate": item["publishedAt"], "category": category, "scope": scope, "reason": decision.reason if decision else "Gemini did not confirm category relevance."})
                continue
            canonical_url = web_search_discovery._normalise_url(item["sourceUrl"])
            if canonical_url in seen_urls:
                filtered_out.append({"title": item["title"], "snippet": item["snippet"], "url": item["sourceUrl"], "publishedDate": item["publishedAt"], "category": category, "scope": scope, "reason": "Duplicate URL already found in another category search."})
                continue
            seen_urls.add(canonical_url)
            sentence = re.sub(r"\s+", " ", decision.sentence).strip()
            boundary = re.search(r"[.!?](?:\s|$)", sentence)
            if boundary:
                sentence = sentence[:boundary.start() + 1].strip()
            elif sentence:
                sentence += "."
            item["description"] = sentence[:320]
            kept.append(item)
        category_attempts.append({"category": category, "scope": scope, "rawCount": len(found), "datedCount": len(dated), "keptCount": len(kept)})
        return kept

    # Local matches from every track are combined. Global search runs only for tracks that
    # returned no locally qualified results, keeping regional content as the priority.
    for category, terms in category_terms:
        try:
            kept_by_category[category] = search_track(category, terms, "country")
        except web_search_discovery.DiscoveryConfigurationError as error:
            errors.append(str(error))
            configuration_failed = True
            break
        except (web_search_discovery.DiscoveryError, ValidationError) as error:
            errors.append(f"Country {category} search failed: {str(error)[:220]}")
            category_attempts.append({"category": category, "scope": "country", "error": type(error).__name__})

    if not configuration_failed:
        for category, terms in category_terms:
            if kept_by_category[category]:
                continue
            try:
                kept_by_category[category] = search_track(category, terms, "global_fallback")
            except web_search_discovery.DiscoveryConfigurationError as error:
                errors.append(str(error))
                configuration_failed = True
                break
            except (web_search_discovery.DiscoveryError, ValidationError) as error:
                errors.append(f"Global {category} search failed: {str(error)[:220]}")
                category_attempts.append({"category": category, "scope": "global_fallback", "error": type(error).__name__})

    results = [item for category, _ in category_terms for item in kept_by_category[category]]
    source_scopes = {item.get("sourceScope") for item in results}
    source_scope = "mixed" if source_scopes == {"country", "global_fallback"} else ("global_fallback" if source_scopes == {"global_fallback"} else "country")
    run = LearningResourceDiscoveryRun(
        id=run_id, actor_id=account.id, programme=payload.programme, location=payload.location, topic=topic,
        queries=queries, category_attempts=category_attempts, raw_results=raw_results,
        filtered_out=filtered_out, results=results, errors=errors,
        started_at=now.replace(tzinfo=None), completed_at=datetime.utcnow(),
    )
    with Session(engine) as db:
        db.add(run)
        db.commit()
    return {
        "runId": run_id, "provider": "Exa", "programme": payload.programme,
        "location": payload.location, "sourceScope": source_scope, "searchesUsed": len(queries),
        "cutoff": cutoff.isoformat(), "results": results,
        "error": errors[0] if errors and not results else None,
    }


def _run_learning_discovery(kind: str, payload: "NewsResourceSearchPayload", account: Account) -> dict[str, Any]:
    if payload.programme not in LEARNING_PROGRAMMES:
        raise HTTPException(422, "Choose one of the supported programmes")
    if payload.location not in LEARNING_LOCATIONS:
        raise HTTPException(422, "Choose one of the supported locations")
    started = datetime.now(timezone.utc)
    discover = learning_discovery.discover_events if kind == "events" else learning_discovery.discover_guides
    found = discover(
        web_search_discovery.ExaProvider(),
        web_search_discovery._gemini_json,
        programme=payload.programme,
        location=payload.location,
        topic=payload.topic,
        now=started,
    )
    run_id = f"learn-{kind}-{uuid.uuid4().hex[:24]}"
    with Session(engine) as db:
        db.add(LearningResourceDiscoveryRun(
            id=run_id, actor_id=account.id, programme=payload.programme, location=payload.location,
            topic=re.sub(r"\s+", " ", payload.topic).strip(),
            queries=[{**item, "kind": kind} for item in found["queries"]],
            category_attempts=found["attempts"], raw_results=found["rawResults"],
            filtered_out=found["filteredOut"], results=found["results"], errors=found["errors"],
            started_at=started.replace(tzinfo=None), completed_at=datetime.utcnow(),
        ))
        db.commit()
    return {
        "runId": run_id, "provider": "Exa", "programme": payload.programme, "location": payload.location,
        "searchesUsed": len(found["queries"]), "results": found["results"],
        "filteredCount": len(found["filteredOut"]),
        "errors": found["errors"],
        "error": found["errors"][0] if found["errors"] and not found["results"] else None,
    }


@app.post("/api/v1/admin/learning-resources/discover/events")
def discover_event_learning_resources(
    payload: NewsResourceSearchPayload,
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    """Find upcoming city events, online live sessions, and self-paced courses for staff review."""
    return _run_learning_discovery("events", payload, account)


@app.post("/api/v1/admin/learning-resources/discover/guides")
def discover_guide_learning_resources(
    payload: NewsResourceSearchPayload,
    account: Account = Depends(require_role("admin")),
) -> dict[str, Any]:
    """Find CV, interview, and in-demand-skills guidance for staff review."""
    return _run_learning_discovery("guides", payload, account)


@app.get("/api/v1/admin/learning-resources/discovery-runs")
def recent_learning_resource_discovery_runs(
    limit: int = Query(default=2, ge=1, le=20),
    account: Account = Depends(require_role("admin")),
) -> list[dict[str, Any]]:
    with Session(engine) as db:
        runs = db.scalars(
            select(LearningResourceDiscoveryRun)
            .where(LearningResourceDiscoveryRun.actor_id == account.id)
            .order_by(LearningResourceDiscoveryRun.started_at.desc())
            .limit(limit)
        ).all()
        return [{
            "id": run.id, "programme": run.programme, "location": run.location, "topic": run.topic,
            "queries": run.queries or [], "categoryAttempts": run.category_attempts or [],
            "rawResults": run.raw_results or [], "filteredOut": run.filtered_out or [],
            "results": run.results or [], "errors": run.errors or [],
            "startedAt": run.started_at.isoformat(), "completedAt": run.completed_at.isoformat() if run.completed_at else None,
        } for run in runs]


@app.get("/api/v1/admin/learning-resources")
def admin_learning_resources(account: Account = Depends(require_role("admin"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        items = db.scalars(select(LearningResource).order_by(LearningResource.updated_at.desc())).all()
        return [_learning_resource_result(item) for item in items]


@app.post("/api/v1/admin/learning-resources", status_code=201)
def create_learning_resource(payload: LearningResourcePayload, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    data = _clean_learning_resource(payload.resource)
    if payload.status == "Pending Review" and not data["imageUrl"]:
        raise HTTPException(422, "Add a cover image before submitting a resource for review")
    resource = LearningResource(
        id=f"learn-{uuid.uuid4().hex[:18]}",
        status=payload.status,
        data=data,
        created_by=account.id,
    )
    with Session(engine) as db:
        db.add(resource)
        db.commit()
        db.refresh(resource)
        return _learning_resource_result(resource)


@app.post("/api/v1/admin/learning-resources/images")
async def upload_learning_resource_image(file: UploadFile = File(...), account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    content = await file.read(5 * 1024 * 1024 + 1)
    if not content:
        raise HTTPException(422, "Choose an image file")
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, "Resource images must be 5 MB or smaller")
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        extension = "png"
    elif content.startswith(b"\xff\xd8\xff"):
        extension = "jpg"
    elif len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        extension = "webp"
    else:
        raise HTTPException(415, "Use a PNG, JPEG, or WebP image")
    filename = f"{uuid.uuid4().hex}.{extension}"
    (LEARNING_RESOURCE_IMAGE_DIR / filename).write_bytes(content)
    return {"imageUrl": f"/learning-resource-images/{filename}", "fileName": filename, "size": len(content)}


@app.put("/api/v1/admin/learning-resources/{resource_id}")
def update_learning_resource(resource_id: str, payload: LearningResourcePayload, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    data = _clean_learning_resource(payload.resource)
    if payload.status == "Pending Review" and not data["imageUrl"]:
        raise HTTPException(422, "Add a cover image before submitting a resource for review")
    with Session(engine) as db:
        resource = db.get(LearningResource, resource_id)
        if not resource:
            raise HTTPException(404, "Learning resource not found")
        resource.data = data
        resource.status = payload.status
        resource.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(resource)
        return _learning_resource_result(resource)


@app.put("/api/v1/admin/learning-resources/{resource_id}/status")
def update_learning_resource_status(resource_id: str, payload: LearningResourceStatusPayload, account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    with Session(engine) as db:
        resource = db.get(LearningResource, resource_id)
        if not resource:
            raise HTTPException(404, "Learning resource not found")
        allowed_transitions = {
            "Draft": {"Pending Review"},
            "Pending Review": {"Draft", "Published", "Hidden"},
            "Published": {"Draft", "Hidden"},
            "Hidden": {"Draft"},
        }
        if payload.status not in allowed_transitions.get(resource.status, set()):
            raise HTTPException(409, f"A resource in {resource.status} cannot be moved to {payload.status}")
        if payload.status in {"Pending Review", "Published"} and not resource.data.get("imageUrl"):
            raise HTTPException(422, "Add a cover image before submitting or publishing a resource")
        resource.status = payload.status
        resource.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(resource)
        return _learning_resource_result(resource)


@app.delete("/api/v1/admin/learning-resources/{resource_id}")
def delete_learning_resource(resource_id: str, account: Account = Depends(require_role("admin"))) -> dict[str, bool]:
    with Session(engine) as db:
        resource = db.get(LearningResource, resource_id)
        if not resource:
            raise HTTPException(404, "Learning resource not found")
        if resource.status != "Draft":
            raise HTTPException(409, "Only drafts can be permanently deleted. Move this resource to Draft first.")
        db.delete(resource)
        db.commit()
        return {"deleted": True}


@app.get("/api/v1/learning-resources")
def student_learning_resources(account: Account = Depends(require_role("student"))) -> list[dict[str, Any]]:
    with Session(engine) as db:
        items = db.scalars(
            select(LearningResource)
            .where(LearningResource.status == "Published")
            .order_by(LearningResource.updated_at.desc())
        ).all()
        # Dated events drop off the student feed after their last day; staff still see them.
        return [
            {"id": item.id, "status": item.status, "updatedAt": item.updated_at.isoformat(), "isDemo": bool(item.is_demo), **item.data}
            for item in items
            if not learning_discovery.event_has_ended(item.data)
        ]


@app.get("/api/v1/admin/dashboard/stats")
def admin_dashboard_stats(account: Account = Depends(require_role("admin"))) -> dict[str, int]:
    with Session(engine) as db:
        student_count = db.scalar(select(func.count(Student.id))) or 0
        employer_count = db.scalar(
            select(func.count(Account.id)).where(Account.role == "employer")
        ) or 0
        vacancies = db.scalar(
            select(func.count(OpportunityRecord.id)).where(OpportunityRecord.status == "Approved")
        ) or 0
        return {
            "students": int(student_count),
            "employers": int(employer_count),
            "vacancies": int(vacancies),
        }


def _iso(value: datetime | None) -> str | None:
    return value.replace(microsecond=0).isoformat() + "Z" if value else None


@app.get("/api/v1/admin/dashboard/overview")
def admin_dashboard_overview(account: Account = Depends(require_role("admin"))) -> dict[str, Any]:
    """Everything the Career Centre dashboard counts, filters and searches.

    The browser applies the date, location, programme, source and category
    filters, so one request feeds every number on the page. Read only.
    """
    with Session(engine) as db:
        refresh_all_matches(db)
        db.commit()
        accounts = {item.id: item for item in db.scalars(select(Account)).all()}
        students = db.scalars(select(Student)).all()
        opportunity_rows = db.scalars(select(OpportunityRecord)).all()
        opportunities = {item.id: item for item in opportunity_rows}
        strong = db.scalars(select(Match).where(Match.score >= dashboard.STRONG_MATCH_SCORE)).all()
        applications = db.scalars(select(StudentApplication)).all()
        bookings = db.scalars(select(CareerSupportBooking)).all()
        resources = db.scalars(select(LearningResource)).all()

        matches_by_student: dict[str, list[dict[str, Any]]] = {}
        for match in strong:
            opportunity = opportunities.get(match.opportunity_id)
            if not opportunity or opportunity.status != "Approved":
                continue
            matches_by_student.setdefault(match.student_id, []).append({
                "opportunityId": opportunity.id,
                "title": str(opportunity.data.get("title") or ""),
                "company": str(opportunity.data.get("company") or ""),
                "score": match.score,
                "response": match.response,
            })
        applications_by_student: dict[str, int] = {}
        for application in applications:
            applications_by_student[application.student_id] = applications_by_student.get(application.student_id, 0) + 1

        booking_rows = []
        for booking in bookings:
            booking_rows.append({
                "id": booking.id,
                "kind": booking.kind,
                "provider": booking.provider,
                "status": booking.status,
                "stage": dashboard.booking_stage(booking.status),
                "studentId": booking.requester_id,
                "recipientId": booking.recipient_id,
                "scheduledAt": _iso(booking.scheduled_at),
                "createdAt": _iso(booking.created_at),
                "interviewType": str((booking.data or {}).get("details", {}).get("interviewType") or ""),
                "isDemo": bool(booking.is_demo),
            })

        student_rows = []
        for student in students:
            owner = accounts.get(student.id)
            if owner and owner.role != "student":
                continue
            profile = student.data or {}
            programme_id = str(profile.get("programmeId") or "") or infer_programme_id(str(profile.get("degree") or ""), str(profile.get("major") or "")) or ""
            matches = sorted(matches_by_student.get(student.id, []), key=lambda item: -item["score"])
            student_rows.append({
                "id": student.id,
                "name": owner.name if owner else str(profile.get("name") or "Student"),
                "email": owner.email if owner else str(profile.get("email") or ""),
                "programme": str(profile.get("degree") or ""),
                "programmeId": programme_id,
                "major": str(profile.get("major") or ""),
                "yearOfStudy": str(profile.get("yearOfStudy") or ""),
                "homeCountry": dashboard.home_country(profile),
                "preferredLocations": [str(item) for item in (profile.get("preferredLocations") or [])][:6],
                "skills": [str(item) for item in (profile.get("skills") or [])][:12],
                "hasCv": bool(student.cv_file_name or profile.get("cvFileName")),
                "openToMatches": profile.get("openToMatches") is not False,
                "createdAt": _iso(owner.created_at if owner else student.updated_at),
                "matches": matches,
                "matchCount": len(matches),
                "applicationCount": applications_by_student.get(student.id, 0),
                "isDemo": bool(student.is_demo or (owner is not None and owner.is_demo)),
            })

        employer_rows = [
            {
                "id": item.id,
                "name": str((item.employer_profile or {}).get("companyName") or item.name),
                "status": item.approval_status,
                "location": dashboard.location_label((item.employer_profile or {}).get("location")),
                "createdAt": _iso(item.created_at),
                "isDemo": bool(item.is_demo),
            }
            for item in accounts.values() if item.role == "employer"
        ]

        opportunity_rows_out = [
            {
                "id": item.id,
                "title": str(item.data.get("title") or ""),
                "company": str(item.data.get("company") or ""),
                "status": item.status,
                "source": dashboard.opportunity_source(item.data),
                "location": dashboard.location_label(item.data.get("location")),
                "programmes": [str(value) for value in (item.data.get("eligibleMajors") or [])][:8],
                "createdAt": _iso(item.created_at),
                "isDemo": bool(item.is_demo),
            }
            for item in opportunity_rows
        ]

        resource_rows = [
            {
                "id": item.id,
                "title": str(item.data.get("title") or ""),
                "category": str(item.data.get("category") or ""),
                "group": dashboard.resource_group(item.data.get("category")),
                "status": item.status,
                "locations": [str(value) for value in (item.data.get("locations") or [])],
                "programmes": [str(value) for value in (item.data.get("programmes") or [])],
                "createdAt": _iso(item.created_at),
                "isDemo": bool(item.is_demo),
            }
            for item in resources
        ]

        return {
            "generatedAt": _iso(datetime.utcnow()),
            "programmes": [{"id": item["id"], "name": item["name"]} for item in PROGRAMMES],
            "students": student_rows,
            "employers": employer_rows,
            "opportunities": opportunity_rows_out,
            "resources": resource_rows,
            "bookings": booking_rows,
            "hasSampleData": any(item.is_demo for rows in (accounts.values(), students, opportunity_rows, bookings, resources) for item in rows),
        }
