# APU NEXT — Project Documentation

## 1. Project at a glance

APU NEXT is a career and internship workspace for Asia Pacific University (APU) students, Career Centre staff, and employers. It brings student profiles, internship discovery, explainable matching, application tracking, career guidance, and internship administration into one web application.

The project is a full-stack prototype with a React and TypeScript frontend and a Python FastAPI backend. The backend uses SQLAlchemy for database access and Alembic for schema migrations. Local development uses SQLite; the documented setup can also connect to PostgreSQL, including a hosted Supabase database.

The product is intended to help a student move from “I need an internship” toward practical next steps: identify suitable opportunities, understand the reasons for a match, prepare application materials, and keep track of activity. Career Centre staff have tools for reviewing employers and listings and administering parts of the internship process.

> **Implementation status:** This document separates working backend-backed functions from interface areas that still use example or browser-local state. Agentic AI and RPA are described as proposed extensions; they are not currently implemented as autonomous agents or robots.

## 2. The problem and product goals

Students often need to bring together information from several places: their own skills and experience, internship listings, application requirements, university placement guidance, and feedback from the Career Centre. APU NEXT aims to provide a more coherent path through those tasks.

The project has four practical goals:

1. Give students a place to build and maintain a career profile.
2. Help students discover opportunities and understand how their profile relates to each listing.
3. Keep application, career-support, and internship-report workflows visible.
4. Give Career Centre staff a review workflow for listings, employers, and student requests.

APU NEXT is a decision-support and workflow tool. A match score is a relevance signal; it is not an assessment of a student's worth, a prediction of hiring success, or a substitute for a human hiring decision.

## 3. Users and roles

### Student

Students can register with a programme from the programme catalogue, maintain a profile, describe skills and interests, review approved opportunities, respond to strong matches, and track applications. The interface also contains career guidance, CV review and mock interview request flows, internship report screens, and additional career-development sections.

### Career Centre staff (admin)

The staff portal supports administration tasks such as reviewing employer registrations, reviewing and publishing opportunity listings, discovering listings through Careerjet, reviewing internship reports and Career Guide requests, and viewing dashboard counts. Staff account creation is guarded by a server-side invite code.

### Employer

The employer portal is intended for an employer to maintain company information, manage its opportunities, and review applications. Employer registration starts in a pending state and requires Career Centre approval before the account can sign in.

## 4. What is implemented today

| Area | Current implementation |
|---|---|
| Accounts | Server-side registration and sign-in; passwords are salted and hashed; the API issues a signed, expiring bearer token. |
| Student profile | A persisted profile with programme, skills, interests, location and placement dates, project and experience details, and CV metadata. |
| Opportunity catalogue | Approved listings are served through the API. Listings can be reviewed by Career Centre staff; employer-submitted listings have a pending approval workflow. |
| Matching | Deterministic keyword and profile matching with a score breakdown and human-readable reasons. Strong matches are persisted by the backend. |
| Applications | Internal application records and external-application-started records are stored by the API. External starts do not claim that the external form was completed. |
| Careerjet discovery | A staff workflow can query Careerjet and import/review discovered listings when publisher configuration is supplied. |
| Career Guide requests | CV-review, mock-interview, and event-interest request endpoints exist; CV review attachments can be stored locally. Email delivery depends on SMTP configuration. |
| Internship reports | API models and routes support report files, submissions, staff review, and comments. |
| Assistant | A local retrieval and answer-formatting service uses an indexed APU document corpus. It is rule-based and does not call a hosted language model or perform live web searches. |
| Community | The backend has community post, reply, like, and messaging routes. |
| Additional career pages | The frontend contains pages for workshops, alumni, mentoring, career fairs, scholarships, resources, and related topics. Some of these use example data or browser state and should not be assumed to be fully persisted through the API. |

The frontend is configured for API-backed mode in `.env.local` when `VITE_USE_MOCK_DATA` is `false`. Some interface state is still managed locally, so each screen should be checked before describing it as a complete, multi-user workflow.

## 5. Main student workflow

1. **Register and sign in.** A student selects a programme and creates an account. The API creates an initial profile record.
2. **Complete the profile.** The student adds skills, career interests, preferred locations, projects, work experience, and placement dates. A fuller profile gives the matcher more useful evidence.
3. **Review opportunities.** The frontend retrieves approved opportunities from the API. Expired opportunities and opportunities that are not approved are excluded from matching.
4. **Understand strong matches.** The backend calculates a score, component values, matched skills, missing skills, and explanation text. Strong matches currently use a score threshold of 80.
5. **Save a response or apply.** A student can respond to a strong match and can create an application record. For an external listing, APU NEXT records that the student started the external application and then directs the student to the original destination. It does not verify completion of that destination's form.
6. **Continue career support.** The wider interface provides career guidance and internship administration areas. The assistant can retrieve relevant passages from its supplied APU corpus and show source references.

## 6. Matching approach

Matching is intentionally explainable and deterministic. The implementation has corresponding logic in the frontend service and the backend API. The backend recomputes persisted match records when relevant profile or listing data changes.

### Inputs

The matcher considers listing skills and profile text, including profile skills, career interests, biography, projects, and work experience. It also considers programme eligibility language, preferred locations, placement dates, publication status, and listing deadline.

Common terms are canonicalized into skill concepts, for example `React.js` and `ReactJS`, or `PowerBI` and `Power BI`. This allows common spelling variants to compare as the same keyword.

### Score components

The score is capped at 100 and is built from four components:

- **Skills:** 35 base points for at least one matched required keyword, plus up to 35 points based on keyword coverage. If the listing has no required skills, the matcher uses a 25-point starter value.
- **Programme:** 15 points when the programme appears eligible, otherwise 5 points as a review signal. Programme mismatch is not automatically used as a hard rejection.
- **Location:** 10 points when the preference fits or is unspecified; 4 points when the listing differs from a stated preference.
- **Timing:** 5 points when known placement dates overlap; 1 point when known dates do not overlap; 3 points when dates are incomplete.

The exact behavior is implemented in the scoring functions, so these weights should be treated as current project behavior rather than a permanent policy. A score of 80 or more is used for the persisted strong-match list.

### Limitations to explain honestly

This is keyword and rules-based matching, not a learned ranking model. It can miss synonyms and context, and it can overvalue a keyword that appears without meaningful experience. Programme matching is a relevance cue rather than verified eligibility. The system should show its reasons and let the student inspect the original listing. It should not make hiring recommendations or eligibility decisions on behalf of APU.

## 7. Assistant and knowledge retrieval

The current assistant is a local retrieval system, not an agentic AI implementation. It loads `backend/knowledge/assistant_corpus.json`, expands some query terms, scores passages using a BM25-style retrieval method, and formats a response from local answer logic. Source titles and document locations can be returned with the answer.

Students can also submit a supported text-based PDF, DOCX, or TXT attachment to the file-review endpoint. The backend extracts text in memory, applies a size limit, and returns analysis without saving that assistant attachment. Scanned/image-only PDFs are not text-extracted. The assistant does not call an AI provider or browse the live web, even if a provider key is present in local environment configuration.

The knowledge corpus is generated from supplied internship documents. Those documents can include intake-specific dates or rules, so answers about current policies and deadlines need an up-to-date source and human confirmation. The assistant should identify its source and avoid presenting old dates as current facts.

## 8. Proposed agentic AI and RPA extensions

These are product recommendations for a future phase. They are **not currently implemented**.

### 8.1 Internship Copilot (agentic AI)

Add a student-facing copilot to the existing career assistant. Give it a narrow set of tools backed by the APU NEXT API:

1. Read the signed-in student's profile and preferences.
2. Search approved opportunities and retrieve the explainable match details.
3. Retrieve grounded APU guidance passages with source references.
4. Draft a CV summary, cover letter outline, or application answers using only the student's supplied experience and the selected listing.
5. Check a draft against listing requirements and show unanswered requirements or missing evidence.

The copilot should present drafts for review. It should not fabricate qualifications, change a student's profile, share a CV, send a message, submit an application, or make a hiring decision without explicit user approval. Keep an audit record of tool calls and user-approved actions. This would make the assistant more useful than a generic chatbot while preserving control over consequential steps.

### 8.2 Career Centre workflow automation (RPA)

Use RPA for repetitive, rule-based tasks, preferably through internal API calls rather than screen clicking:

- Check a submitted internship report against a published checklist and flag missing files for staff review.
- Prepare a deadline reminder queue for staff approval.
- Move an approved opportunity through a defined publish workflow and record who approved it.
- Summarize newly discovered listings into a review queue, without auto-publishing them.
- Prepare daily or weekly counts for pending employer, listing, and report reviews.

An automation should have clear trigger conditions, bounded permissions, retries, an audit trail, and a visible failure queue. If an action can email a student, disclose a CV, publish a listing, or change an application status, pause for a human to approve it. Avoid unattended browser automation on third-party job sites when a supported API is available.

### 8.3 Suggested combined demonstration

For an interview demo, a concise, credible scenario would be:

1. A student asks the copilot for internships that fit their profile.
2. The copilot searches approved listings and explains the score using the existing match breakdown.
3. The student selects a listing and asks for a tailored application draft.
4. The copilot produces a draft and a checklist tied to the listing and the student's actual profile.
5. The student reviews and approves the draft; the app records the application action.
6. A staff automation places the activity in the appropriate review queue and prepares any required reminder for staff approval.

This tells a clear story about the user problem, existing product logic, AI tool use, process automation, and human oversight. Build it as a small, reliable workflow before adding more autonomous behavior.

## 9. Architecture

```mermaid
flowchart LR
  Student[Student browser] --> UI[React + TypeScript + Vite]
  Staff[Career Centre browser] --> UI
  Employer[Employer browser] --> UI
  UI -->|JSON API + bearer token| API[FastAPI]
  API --> ORM[SQLAlchemy]
  ORM --> DB[(SQLite local / PostgreSQL hosted)]
  API --> Match[Explainable matching]
  API --> Knowledge[Local APU document retrieval]
  API --> Uploads[Local development file storage]
  API --> Careerjet[Careerjet publisher API, configured use]
  FutureAgent[Proposed scoped agent] -. future API tools .-> API
  FutureRPA[Proposed workflow automation] -. future approved tasks .-> API
```

### Frontend

The frontend lives under `src/`. `src/App.tsx` selects the role-specific workspace and page. `src/context/AppContext.tsx` holds shared session and UI state and loads API-backed profile, opportunity, match, and application data. `src/services/apiClient.ts` centralizes HTTP requests and bearer-token attachment. `src/services/authService.ts` handles registration, sign-in, and browser-side session representation. `src/services/matching.ts` contains the browser-side matching implementation. `src/pages/` groups the student, employer, admin, shared, and authentication views. `src/index.css` defines design tokens and shared primitive styles; `src/components/common/ui.tsx` exports reusable `Button`, `Card`, `Badge`, `TextField`, and `PageHeader` components.

### Backend

The API lives in `backend/app/main.py`. It defines SQLAlchemy models, Pydantic request schemas, authentication and role dependencies, and route handlers. `backend/app/programmes.py` defines the initial programme catalogue. `backend/app/assistant_service.py` implements local retrieval and answer behavior. Alembic migrations live in `backend/migrations/versions/`.

### Data and files

The core SQL tables include accounts, student profiles, opportunities, matches, student applications, approval events, Career Guide requests, internship reports and report files, community posts, and community messages. Some profile and opportunity details are stored as JSON payloads. Local development uses `backend/apu_next.db` by default. Uploaded career and internship files are stored on the local server under the configured upload directory; the assistant's file-review upload is extracted in memory.

## 10. API capability map

The API is versioned under `/api/v1`. FastAPI's interactive documentation is available at `/docs` while the backend is running.

| Route group | Purpose |
|---|---|
| `/health`, `/programmes` | Database health and active programme catalogue. |
| `/auth/register`, `/auth/login` | Account creation and sign-in. |
| `/students/.../profile`, `/students/.../cv` | Student profile and CV-related operations, including resume parsing. |
| `/opportunities`, `/students/.../matches`, `/applications/...` | Approved opportunities, match results, match responses, applications, and application tracking. |
| `/employer/...` | Employer profile, opportunity, application, and applicant file workflows. |
| `/admin/employers/...`, `/admin/opportunities/...` | Career Centre employer and listing review workflows. |
| `/admin/careerjet/...` | Careerjet discovery, import, refresh, and review workflow. |
| `/career-guidance/requests`, `/admin/career-guidance/requests/...` | Student requests and Career Centre request management. |
| `/internship-reports/...`, `/admin/internship-reports/...` | Student report submission and staff review. |
| `/assistant/ask`, `/assistant/ask-with-file` | Grounded local assistant and in-memory text extraction for supported files. |
| `/community/...` | Community posts, replies, likes, and messaging. |
| `/admin/dashboard/stats` | Career Centre dashboard counts. |

Check the route definitions and `/docs` for exact request and response schemas; this table is a functional map, not a complete API contract.

## 11. Security, privacy, and operational boundaries

- The API checks bearer tokens and role membership for protected actions. Student profile, match, and application routes include ownership checks in the backend.
- Passwords are stored as PBKDF2-HMAC-SHA256 hashes with per-account random salts. The API issues HMAC-signed tokens that expire after seven days.
- Staff registration requires `CAREER_STAFF_INVITE_CODE`. Employer registration is pending until staff approval.
- Keep secrets in `backend/.env`; never put database passwords, auth secrets, SMTP credentials, or publisher keys in frontend `VITE_*` variables or commit them.
- Local SQLite and local file storage are appropriate for development and demos, not durable public hosting. CVs and internship documents are sensitive personal data and need private durable storage, access controls, retention rules, and secure backups before a public launch.
- Configure CORS to the actual deployed frontend origin, use HTTPS, choose a strong unique `AUTH_SECRET`, and restrict staff account creation in a production deployment.
- Email is optional and depends on SMTP settings. The repository does not include a mail provider account. Careerjet access depends on a valid publisher API key, registered publisher URL, and requester-IP configuration.
- Do not claim that external application completion is confirmed: APU NEXT records that the external application was started and opens the external destination.
- The initial programme catalogue is marked unverified in the development notes and should be checked against APU's current official catalogue before production use.

This documentation is not a security audit. Perform a dedicated authorization, upload, deployment, and privacy review before exposing real student records or CVs.

## 12. Local development setup

### Prerequisites

- Node.js and npm compatible with the checked-in lockfile.
- Python 3.11 or later, as stated in `DEVELOPMENT.md`.
- The checked-in dependencies installed in the frontend and backend environments.

### Start the backend

From PowerShell, in the repository root:

```powershell
Set-Location backend
Copy-Item .env.example .env
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic -c alembic.ini upgrade head
uvicorn app.main:app --reload --port 8000
```

The backend reads `backend/.env`. Its default SQLite database URL is `sqlite:///./apu_next.db`, resolved relative to the backend directory. The health endpoint is `/api/v1/health`; interactive API docs are at `http://localhost:8000/docs`.

### Start the frontend

In a second terminal, from the repository root:

```powershell
Copy-Item .env.example .env.local
npm install
npm run dev
```

The Vite development server normally serves the frontend at `http://localhost:3000`. Set `VITE_API_BASE_URL` in `.env.local` if the API is hosted elsewhere. Keep `VITE_USE_MOCK_DATA=false` for API-backed flows. Never put server secrets in `.env.local`.

### PostgreSQL option

`compose.yaml` defines an optional PostgreSQL service for development. The application can also use a PostgreSQL-compatible `DATABASE_URL`, such as a Supabase connection string. Apply the Alembic migrations after configuring a new database. Do not use the sample Compose password for a public service.

### Useful configuration keys

| Variable | Location | Purpose |
|---|---|---|
| `DATABASE_URL` | `backend/.env` | SQLite or PostgreSQL connection string. |
| `AUTH_SECRET` | `backend/.env` | Private key used to sign API tokens. |
| `CAREER_STAFF_INVITE_CODE` | `backend/.env` | Invite code required for Career Centre registration. |
| `UPLOAD_DIR` | `backend/.env` | Local directory for uploaded files. |
| `CORS_ORIGINS` | `backend/.env` | Allowed browser origins. |
| `CAREERJET_API_KEY` | `backend/.env` | Optional Careerjet publisher API key. |
| `CAREERJET_PUBLISHER_URL` | `backend/.env` | Publisher page registered with Careerjet. |
| `CAREERJET_USER_IP` | `backend/.env` | Optional requester IP for local Careerjet configuration. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `EMAIL_FROM` | `backend/.env` | Optional email transport configuration. |
| `VITE_API_BASE_URL` | root `.env.local` | Browser-visible API base URL; not a secret. |
| `VITE_USE_MOCK_DATA` | root `.env.local` | Selects the frontend mock-data path when explicitly enabled. |

See `DEVELOPMENT.md` and the two `.env.example` files for the full setup details and additional optional email settings.

## 13. Repository map

```text
src/
  components/       Shared visual and layout components
  context/          Shared application state and API-backed loading
  data/             Example and static frontend data
  pages/            Student, employer, admin, auth, and shared screens
  services/         API client, auth, assistant client, and matching logic
  types/            Shared TypeScript types
  App.tsx           Role-based workspace and page selection
backend/
  app/              FastAPI application, matching, programmes, assistant
  migrations/       Alembic migration environment and versions
  tests/            Python unit tests for existing assistant and Careerjet behavior
  knowledge/        Local assistant corpus and source text
  scripts/          Knowledge-corpus generation utilities
  assets/           Backend-owned assets
  uploads/           Local private upload destination (ignored by Git)
public/             Frontend public assets
compose.yaml        Optional PostgreSQL development service
DEVELOPMENT.md      Setup, workflows, and operational guidance
PROJECT_DOCUMENTATION.md  Detailed project overview and implementation guide
```

## 14. Quality plan and next milestones

For a strong interview-ready release, focus on a coherent vertical slice rather than adding more disconnected screens.

### Milestone 1 — Make the core journey reliable

- Complete a student profile and show several clearly labeled approved listings.
- Verify match reasons and score components with unit tests, including aliases, missing fields, expired listings, and mismatched preferences.
- Apply internally and verify that the application persists and appears in the appropriate employer or staff workflow.
- Make loading, empty, validation, duplicate-application, and backend-error states clear in the UI.

### Milestone 2 — Verify access and persistence

- Add API tests for role restrictions and record ownership, including CV and report file access.
- Exercise account registration, login, profile updates, match refresh, application creation, and review status changes against a disposable test database.
- Confirm that intended state survives a restart and is not accidentally presented as persistent when it is only browser-local demo state.

### Milestone 3 — Add bounded automation

- Introduce a workflow queue and an audit record before automating staff tasks.
- Start with a low-risk report-completeness checker or reminder draft, with a staff approval step.
- Add an agent tool registry that exposes only approved API operations and checks the signed-in user's role and ownership for every call.
- Require confirmation before any external message, CV share, listing publication, or application submission.

### Milestone 4 — Prepare a polished demo

- Use a small dataset with fictional, clearly marked accounts and listings.
- Provide a repeatable demo setup and a short reset procedure.
- Show one student workflow and one staff workflow, then explain the architecture and the limits honestly.
- Avoid presenting demo records, unverified programme data, static interface data, or a keyword score as live institutional policy or AI prediction.

## 15. Interview presentation outline

1. **Problem:** Students and staff manage internship preparation and review across disconnected steps.
2. **Solution:** APU NEXT brings profiles, opportunity discovery, explainable matching, and review workflows into one workspace.
3. **Technical design:** React/TypeScript UI, FastAPI service, SQLAlchemy persistence, migrations, bearer auth, and a local retrieval corpus.
4. **Technical decision:** Matching uses transparent signals and explanations instead of an opaque “AI fit” label.
5. **Demo:** Complete a student profile, inspect a match, follow the application record, and show the staff review side.
6. **Next step:** Add a scoped Internship Copilot and a human-approved admin automation, with auditability and access checks.

The strongest presentation is specific about what works, what is a prototype, what is planned, and how the next iteration would be validated with students and Career Centre staff.

## 16. Related documentation

- [README.md](README.md) — concise project introduction and quick orientation.
- [DEVELOPMENT.md](DEVELOPMENT.md) — detailed local setup, configuration, feature notes, and deployment cautions.
- [backend/app/main.py](backend/app/main.py) — API routes, request models, persistence, and access checks.
- [backend/app/assistant_service.py](backend/app/assistant_service.py) — local document retrieval and answer logic.
- [src/services/matching.ts](src/services/matching.ts) — frontend matching implementation.
- [compose.yaml](compose.yaml) — optional PostgreSQL development service.
