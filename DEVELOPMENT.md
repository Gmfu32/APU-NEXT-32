# APU NEXT development setup

APU NEXT uses React + TypeScript + Vite in the browser and a FastAPI backend with SQLAlchemy and PostgreSQL-compatible database storage. Local setup defaults to SQLite so the application can be run before a hosted Supabase project exists. When Supabase is ready, set the backend `DATABASE_URL` to its PostgreSQL connection string; credentials must remain in backend environment variables.

## Start the API and local database

Use Python 3.11 or newer. From the `backend` directory:

```powershell
Copy-Item .env.example .env
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic -c alembic.ini upgrade head
uvicorn app.main:app --reload --port 8000
```

The default local database is `backend/apu_next.db`. Its SQLite URL is `sqlite:///./apu_next.db`. The API stores account records, profiles, approved opportunity listings, match scores and explanations, student responses, and Career Guide request records. CV attachments are stored in `backend/uploads` for local development. When `AUTH_SECRET` is blank or unset, the backend generates a random key for that run; local sign-ins will need to be repeated after a backend restart. Set a private, stable random value in `backend/.env` for any shared or hosted deployment.

To connect Supabase PostgreSQL, create a Supabase project and copy its connection string from **Project Settings → Database** into `backend/.env` as `DATABASE_URL`. For SQLAlchemy, use the `postgresql+psycopg://` driver form and require SSL for remote connections. Keep `AUTH_SECRET` private and set a long random value; set a private `CAREER_STAFF_INVITE_CODE` for staff account creation. Do not put database credentials, the auth secret, or service keys into `VITE_*` variables or commit `.env` files. The optional Docker Compose PostgreSQL service requires a `POSTGRES_PASSWORD` environment variable and binds to localhost only.

The SQLAlchemy/Alembic schema is compatible with PostgreSQL and SQLite. Run `alembic -c alembic.ini upgrade head` after changing databases or applying schema changes. `UPLOAD_DIR` may be set to a persistent private file volume. Local uploaded CVs are not automatically copied to Supabase Storage; configure durable private object storage before hosting CV uploads online. Career Centre staff registration stays disabled until a private `CAREER_STAFF_INVITE_CODE` is configured.

## Start the frontend

From the project root:

```powershell
Copy-Item .env.example .env.local
npm install
npm run dev
```

The frontend expects the API at `http://localhost:8000/api/v1`. `VITE_API_BASE_URL` may be changed in `.env.local` when the API is hosted elsewhere. Keep `VITE_USE_MOCK_DATA=false` so account, profile, listing, and match response data use the API.

## Accounts and matching

Sign-up creates an account in the database. Passwords are salted and hashed on the server; the browser receives a short-lived signed bearer token. Career Centre staff registration requires the private invite code configured in the backend. Account roles must still be administered carefully before public deployment.

Matching is deterministic NLP-style keyword matching: it normalizes common skill aliases and compares listing requirements to profile skills, interests, projects, work experience, and bio. Programme, location, and placement dates contribute to the score and reasons without silently rejecting a listing just because one field was left blank. A score is a relevance signal, not a probability of being hired. Each listing is checked again when a profile or listing changes; multiple students may match one listing.

## Career Support bookings

Career Centre staff open time slots on the **Requests** page (Schedule tab): service (CV review, mock interview, or either), date, start, length, in person or online, room or link, number of students, and an optional weekly repeat. Students book from **Career Guidance → Career Support** in four steps. A CV review uses the CV saved on the student's profile; a mock interview can be with staff or with another registered student found by name search. Name, email, programme and location come from the profile. Students say whether it is for a real interview (company and role) or practice, and pick the interview type: behavioural, technical, situational or case. When no staff slot suits them they join the queue with the times they are usually free.

Staff see every staff booking in the **Booking queue** tab and can confirm, offer another time or slot, decline, or mark it done with written feedback. A peer request goes to the other student's **My Requests → Received** tab, where they can accept, decline or propose another time; the sender then accepts the new time or cancels. Each request keeps a timeline (sent, new time proposed, confirmed, done). Removing a slot puts its bookings back in the queue. Slots and bookings live in `career_support_slots` and `career_support_bookings` (migration `0014`; the API also creates the tables on startup). Times are stored in UTC and shown in the browser's time zone. No emails are sent for these yet.

Demo slots, bookings and peer requests come from the demo world described under **Demo world** below.

## Career Centre dashboard

The Career Centre home page (**Dashboard**) shows live counts from `GET /api/v1/admin/dashboard/overview`, a read-only, staff-only endpoint that returns students, employers, listings, learning resources and Career Support bookings in one response. The browser applies the filters, so changing one updates every number at once, and the page refreshes itself every minute.

- **Filters:** date range (records created in that period), programme, location (listing, company and resource locations), internship source (CareerJet, Exa, Employer, Career Centre), resource category (the four Learning Resources categories; guides and skills count as one) and home country. Clicking a country on the map, a location, a category or a programme also filters.
- **Map:** an interactive world map (d3-geo with the bundled `world-atlas` 1:50m outlines, loaded only on this page). It shows how many students come from each country and never individual students. Students set **Home country** on My Profile; students who haven't are counted as "Not set".
- **Students:** search by name, email, student ID or country, then click a student for their programme, strong matches (score 80+), applications, and CV review and mock interview requests.
- **Download report (PDF):** builds an A4 PDF of the numbers, charts and map with the current filters listed at the top. The student list is left out of the report.

Sample records are flagged with an `is_demo` column (migrations `0015_demo_record_flag` and `0016_demo_flag_more_tables`; on SQLite the API also adds it on startup), so real students, companies and bookings are never mixed up with them. Real records keep `is_demo = false`. While any sample records exist, the Career Centre dashboard shows one small "Sample data" note at the bottom of the page.

## Demo world

One command fills all three portals with the same believable sample data, so every page tells one story:

```powershell
# backend/.env: DEMO_ACCOUNT_PASSWORD=<at least 8 characters>
python scripts/seed_demo_world.py                       # from backend, after alembic upgrade head
python scripts/seed_demo_world.py --student you@apu.edu  # also sends a demo peer request to your real student account
python scripts/seed_demo_world.py --remove              # takes every demo record out again
```

- **What it adds:** 32 students and 6 companies from Kuala Lumpur, Riyadh, Singapore, Dubai, Doha and Jakarta, across six programmes (Software Engineering, Intelligent Systems, Cloud Computing, Data Analytics, Cyber Security and Accounting & Finance (FinTech)); 23 listings from employers, the Career Centre, CareerJet and Exa in every review state; applications, Career Support slots and bookings in every status, peer mock interviews, internship reports with files, learning resources, community posts and a pending company registration. The logic is in `backend/app/demo_world.py`.
- **Logins:** every demo student and company is a real account with the one password in `DEMO_ACCOUNT_PASSWORD`. The list of logins is printed and written to `backend/DEMO_ACCOUNTS.md` (not committed). The password is never printed or stored in plain text.
- **No email:** demo addresses use `demo.apunext.invalid`, which cannot receive mail, and the n8n notify helper and the SMTP fallback skip any demo account. Real accounts keep getting real emails.
- **Live matching:** matches are worked out by the app's own matching, so a listing published later matches demo students exactly like real ones.
- **Safe removal:** every record has `is_demo = true` and an id starting `demo-world-`. `--remove` (and every new seed, which replaces the old demo world) deletes only those, plus anything that points at a demo account or listing, such as a real student's match with a demo listing. The older `seed_dashboard_demo.py` and `seed_career_support_demo.py` scripts now run this one.

## Career Guide requests

The older Career Guide request API (`/career-guidance/requests`) and its stored records remain in the backend but are not used by the Career Support pages. Event interest is handled only on the student's Career Guide page; after the student completes the form, the supplied QR image is shown immediately and the event is not sent to or listed in the Career Centre portal. Configure Gmail SMTP with an App Password in `backend/.env`; never use or commit a normal account password.

## APU NEXT AI assistant

The assistant uses a local BM25-style index to retrieve APU passages and local response templates to format grounded answers and practical general career guidance. It does not call an AI provider or perform live web searches. Official guidance is separated from general advice, and relevant document locations are shown with each answer.

The searchable index is generated at `backend/knowledge/assistant_corpus.json` from an authorized internship ZIP. Knowledge files are excluded from Git; provide the source archive locally and run `python backend/scripts/build_knowledge.py "path/to/2411 Internship.zip"` before using APU document answers. PDF, DOCX, PPTX and text files are extracted locally; legacy DOC files use Microsoft Word automation on Windows. Some briefing deadlines may refer to past intakes and must not be presented as current dates. Check with the academic mentor or Career Centre for current deadlines and policy changes.

The assistant keeps up to eight recent chat turns in the browser request and does not persist chat history. Student-selected PDF, DOCX and TXT attachments up to 5 MB are extracted in memory and checked locally; APU NEXT does not save those assistant attachments. Scanned PDFs and image-only files are not text-extracted. General career guidance is rule-based and cannot verify current vacancies or produce open-ended language-model reviews.

## Programme catalogue and Careerjet discovery

The central programme catalogue and programme-specific search suggestions live in `backend/app/programmes.py`; the public `/api/v1/programmes` endpoint feeds student registration, profile editing, and Career Centre discovery. Existing recognised profile records are assigned a programme ID at startup without replacing their degree or major text. The initial catalogue uses programme names already present in APU NEXT alumni and student-profile data; entries are explicitly marked unverified and must be checked against APU's current official catalogue before production.

Career Centre staff use **Internship Discovery** to search CareerJet and Exa together from one set of filters: the same six programmes and six cities as Learning Resources. CareerJet searches use its Malaysian site (`en_MY`) for every city, with the city as the location text; Exa uses each city's local job boards and country. The two providers keep separate result groups and source labels; their listings are not merged or ranked together. Exa uses Gemini for extraction and requires `EXA_API_KEY`, `GEMINI_API_KEY`, and `GEMINI_MODEL` only in `backend/.env`. Runs are recorded with filters, pipeline-stage events, raw and processed results, errors, counts, estimated cost, and timestamps in `web_search_runs`; the staff-only run-status endpoints power the progress display and latest-run strip. Imported listings enter the existing `opportunities` table as `Pending Review`, separate from employer submissions. Only staff approval publishes a listing to the student feed. Public destination links are screened against private/internal IP ranges and redirects before being used; web page text is treated as untrusted input.

CareerJet and Exa imports use their existing source-specific review controls inside **Internship Discovery**. No second vacancy database is created. Only approved listings appear in the existing student **Internship Opportunities** feed, where internal source and review metadata are removed. Clicking an imported listing's application link records an **External Application Started** item in the student's **Applications** section before opening the original destination. APU NEXT cannot verify whether the student completes or submits the external form; repeated clicks open the destination again without creating duplicate records.

Add the publisher API key to `backend/.env` as `CAREERJET_API_KEY`; never put it in frontend environment files. Set `CAREERJET_PUBLISHER_URL` to the publisher website/page actually registered with Careerjet—not the account-management URL. Careerjet also requires a requester IP and browser user-agent. Local development may use `CAREERJET_USER_IP`; a public deployment should supply the real requester IP through a trusted reverse proxy. Restart FastAPI after changing backend environment variables.

If Careerjet returns `Unauthorized access from IP ...` (HTTP 403), it identifies an IP Careerjet rejected; it does not by itself prove that the IP is the backend's outbound address. Locally, verify `CAREERJET_USER_IP` is the current public IP of the person searching (not a LAN address). If it is correct and is still rejected, ask Careerjet whether that requester IP is authorized for the publisher API key. For other HTTP 403 responses, verify that the key is active and the Referer is the exact publisher page registered to that key.

The event-interest form is a student-side confirmation flow and does not reserve an official event place. The SD Guthrie confirmation panel shows the supplied date/time and Auditorium 5, Level 3, together with the QR image stored in `public/assets/event-qr.webp`.

Resume parsing accepts text-based PDF or DOCX and returns suggested fields for a student review step. It is heuristic extraction, so students must correct fields before saving; scanned PDFs and complex layouts can be missed. The uploaded CV used for parsing is not persisted by the profile parser.

## Learning Resources discovery

Career Centre staff can search for content in every Learning Resources category from **Learning Resources**. YouTube uses `YOUTUBE_API_KEY`; news, events and courses, and CV, interview and skills guidance use Exa (`EXA_API_KEY`) with Gemini (`GEMINI_API_KEY`, `GEMINI_MODEL`). Each search takes one programme (Software Engineering, Artificial Intelligence, Information Technology, Data Science/Analytics, Cyber Security, or Accounting & Finance (FinTech)) and one city (Kuala Lumpur, Singapore, Riyadh, Dubai, Doha, or Jakarta), and returns suggestions only: staff open a suggestion in the resource form, check it against its source, then save, submit, and publish it as usual.

- **Events & courses** searches APU events first, then in-person events in the chosen city, online live sessions, and self-paced courses. Listing, group, social, and job pages are dropped before Gemini; Gemini reads the event date, time, and venue from the page, and events without a clear date, already over, or more than 120 days away are left out. APU events are listed first; on-campus APU events still need a venue type and room before saving.
- **CV, interview & skills** searches CV guides and template sites, interview preparation (tagged technical or behavioural), and the skills employers in the chosen country ask for. Country-specific guidance is listed first; personal CV files and job adverts are dropped.

Every search is logged in `learning_resource_discovery_runs` with its queries, filtered pages and reasons. Published events drop off the student Learn page after their last day. Searches run when staff press the button; there is no weekly schedule yet.

## Before public hosting

- Create a Supabase project and use its PostgreSQL connection string.
- Configure a durable private file store for CVs instead of ephemeral app-server disk.
- Set unique random `AUTH_SECRET`, `CAREER_STAFF_INVITE_CODE`, and restrictive `CORS_ORIGINS` values.
- Configure and verify the Gmail SMTP sender before using staff email actions outside local testing.
- Use HTTPS and restrict hosting/database access. Current account creation has no email verification, password reset, rate limiting, or administrator approval workflow for employer accounts.
