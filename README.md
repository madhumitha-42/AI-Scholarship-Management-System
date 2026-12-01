# AI-Enabled Scholarship and Fellowship Management System for Scheduled Tribes

**Smart India Hackathon 2026 — Problem Statement ID: 26239**  
**Organization:** Ministry of Tribal Affairs, Government of India  
**Category:** Software | **Theme:** Smart Education

---

## Overview

A full-stack, database-backed web portal built with **FastAPI**, **SQLAlchemy**, **SQLite / PostgreSQL-ready architecture**, **Bootstrap 5**, and **Gemini AI (with verified local fallback)** to empower Scheduled Tribe (ST) students to discover Ministry of Tribal Affairs scholarship and fellowship schemes, evaluate eligibility transparently, submit applications with secure document uploads, track review statuses, and chat with a grounded AI Scholarship Assistant.

## Key Features

1. **Student Registration & Authentication**
   - PBKDF2-HMAC-SHA256 password hashing (310,000 iterations) with constant-time verification
   - HMAC-SHA256 signed `HttpOnly` session cookies and role-based authorization (`student` vs `admin`)
   - Duplicate email prevention
2. **Student Profile Management**
   - Collects only essential academic, state/district, institution, and family income fields
   - Protects sensitive data (only last 4 digits of bank account stored in applications; private upload downloads)
3. **Verified Ministry of Tribal Affairs (MoTA) Schemes + Search/Filter**
   - Pre-Matric Scholarship Scheme for ST Students (Classes IX & X)
   - Post-Matric Scholarship Scheme for ST Students (Class XI to Post-Doctoral)
   - National Fellowship Scheme for Higher Education of ST Students (NFST - M.Phil./Ph.D.)
   - National Scholarship Scheme / Top Class Education for ST Students
   - National Overseas Scholarship (NOS) Scheme for ST Students
   - Clearly separates verified official schemes (`is_verified_official=true`) from clearly tagged demonstration records (`is_demo_data=true`)
4. **AI-Based Scholarship Recommendation Engine**
   - Evaluates student academic/eligibility data against scheme criteria
   - Explains why a scheme matches, highlights missing profile details and eligibility gaps, and lists required documents
   - Explicitly includes an official authority disclaimer (never auto-rejects or makes binding official eligibility decisions)
   - Uses Gemini API when `GEMINI_API_KEY` is configured and falls back cleanly to a verified rule engine offline
5. **Online Scholarship Application & Private Document Management**
   - Draft & submit workflow with unique application reference numbers (`ST-YYYY-...`)
   - Duplicate application prevention per student + scheme
   - PDF/PNG/JPG/JPEG upload validation (extension, size limit, and magic-byte inspection)
   - Private file storage outside `/static`, accessible only to the owning student or authorized administrator
6. **Application Tracking & In-App Notifications**
   - Status lifecycle: `Draft`, `Submitted`, `Under Review`, `Documents Required`, `Approved`, `Rejected`
   - Full timestamped status history, official remarks, missing document alerts, and notifications
7. **Grounded AI Scholarship Assistant**
   - Answers questions on schemes, eligibility, documents, procedures, and live student application status using verified database records (Gemini API + deterministic fallback)
8. **Administrator Dashboard & Review Portal**
   - View statistics, search students, review applications, verify/reject individual documents, request missing documents, approve/reject applications with remarks, add/update schemes, and record audit logs

---

## Project Structure

```text
AI_Scholarship_Management_System/
├── main.py                       # FastAPI entry point, page routes, lifespan init/seeding
├── app/
│   ├── config.py                 # Environment config (.env loader + security settings)
│   ├── database.py               # SQLAlchemy engine & PostgreSQL-ready session setup
│   ├── models.py                 # 8 normalized ORM tables
│   ├── schemas.py                # Pydantic v2 request validation schemas
│   ├── security.py               # PBKDF2 hashing, signed cookies, RBAC, file magic validation
│   ├── seed.py                   # Verified MoTA schemes + env-configured demo accounts
│   ├── routers/                  # auth, students, scholarships, recommendations, applications, chatbot, admin
│   └── services/                 # ai_engine.py (Gemini + fallback), notifications.py
├── static/                       # 13 responsive portal HTML pages + css/portal.css + js/api.js
├── tests/
│   └── test_portal.py            # Automated end-to-end HTTP + DB persistence test suite
├── uploads/                      # Private document storage (gitignored, never publicly mounted)
├── requirements.txt
├── .env.example
├── Dockerfile
├── Procfile
├── PROJECT_STATUS.md
└── SIH_PRESENTATION.md
```

---

## Setup & Installation Instructions

### 1. Activate the Virtual Environment
On Windows PowerShell:
```powershell
.\venv\Scripts\Activate.ps1
```
*(Or create one with `python -m venv venv` and install dependencies via `pip install -r requirements.txt`.)*

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and update values as needed:
```powershell
Copy-Item .env.example .env
```
Key variables in `.env`:
- `SECRET_KEY`: Long random secret for signing session cookies
- `DATABASE_URL`: Defaults to `sqlite:///./scholarship.db` (set a PostgreSQL URL for production, e.g. `postgresql+psycopg2://user:pass@host:5432/st_scholarships`)
- `GEMINI_API_KEY`: Optional Google Gemini API key (leave blank to run with the built-in verified rule/knowledge fallback)
- `DEMO_ADMIN_EMAIL` / `DEMO_ADMIN_PASSWORD`: Local test administrator credentials

### 3. Database Setup
Tables are created automatically on startup (`init_db()`) and verified MoTA schemes are idempotently seeded (`seed_database()`).  
To switch to PostgreSQL in production:
1. Install `psycopg2-binary` (or `psycopg[binary]`).
2. Set `DATABASE_URL=postgresql+psycopg2://user:password@localhost:5432/st_scholarships` in `.env`.
3. Start the server; `Base.metadata.create_all` initializes all tables and foreign keys cleanly.

### 4. Run the Application
```powershell
.\venv\Scripts\uvicorn.exe main:app --reload
```
Open in browser:
- Portal Home: `http://127.0.0.1:8000/`
- Interactive API Docs: `http://127.0.0.1:8000/docs`

---

## Local Demo / Test Credentials (Hackathon Evaluation Only)

Configured via `.env` (synthetic demonstration data only — change before any live deployment):
- **Test Administrator:** `admin@tribalportal.demo.gov.in` / `Admin@Tribal2026` (Login at `/login?tab=admin`)
- **Demo Student:** `demo.student@tribalportal.demo.in` / `Student@Tribal2026` (Login at `/login`)

---

## Testing Instructions

Run the automated end-to-end test suite (uses an isolated temporary SQLite database and live Uvicorn test server):
```powershell
.\venv\Scripts\python.exe -m unittest tests/test_portal.py -v
```
This verifies:
- All 13 frontend pages
- Student registration, duplicate email prevention, login, and wrong-password rejection
- Profile updates
- Scholarship listing and verification badges
- AI recommendations and AI chatbot Q&A
- Application submission, duplicate prevention, PDF magic-byte validation, private document download authorization
- Application tracking, admin authorization, document verification, approval, rejection, student notifications, and direct SQLite persistence

---

## Deployment Instructions

### Option A: Docker
```bash
docker build -t tribal-scholar-portal .
docker run -d -p 8000:8000 --env-file .env -v $(pwd)/uploads:/app/uploads tribal-scholar-portal
```

### Option B: Cloud PaaS (Render / Railway / Fly.io)
- Use the included `Procfile`: `web: uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}`
- Attach a managed PostgreSQL database and set `DATABASE_URL`, `SECRET_KEY`, `APP_ENV=production`, and `GEMINI_API_KEY` in platform environment variables.
