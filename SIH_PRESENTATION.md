# Smart India Hackathon 2026 — Project Presentation Material

**Problem Statement ID:** 26239  
**Title:** AI-Enabled Scholarship and Fellowship Management System for Scheduled Tribes  
**Ministry / Organization:** Ministry of Tribal Affairs, Government of India  
**Category:** Software | **Theme:** Smart Education

---

## Slide 1: Problem Statement & Challenges
- **Fragmented Information:** ST students struggle to navigate multiple schemes across Pre-Matric, Post-Matric, Top Class Education, National Fellowship (NFST), and National Overseas Scholarship (NOS).
- **Eligibility Confusion & Drop-offs:** Missing caste/income certificates or misunderstood income limits lead to preventable application rejections.
- **Opaque Review Workflows:** Students lack clear visibility into document verification status, missing document requests, and official remarks.

## Slide 2: Proposed Solution
A unified, secure, AI-assisted government-education web portal that:
1. Centralizes **verified Ministry of Tribal Affairs scheme knowledge** with clear official vs. demo labeling.
2. Uses an **Explainable AI Recommendation Engine** (Gemini API + deterministic rule fallback) to match student profiles, highlight missing data, and list required documents—without making unauthorized binding rejections.
3. Provides end-to-end **online applications, private document verification, live status tracking, notifications, and an Administrator Review Console**.

## Slide 3: System Architecture
- **Frontend:** Responsive HTML5, CSS3, Bootstrap 5, Vanilla JS (13 dedicated portal views with XSS-safe rendering).
- **Backend:** FastAPI REST APIs with Pydantic v2 input validation and role-based access control (RBAC).
- **Database:** SQLAlchemy ORM (8 relational models: `Student`, `Administrator`, `Scholarship`, `Application`, `UploadedDocument`, `ApplicationStatusHistory`, `Notification`, `AdminActionLog`), SQLite in dev and PostgreSQL-ready in production.
- **AI Layer:** Google Gemini REST API grounded on verified DB records, with automatic zero-downtime fallback to a deterministic rule & retrieval engine.

## Slide 4: Security & Privacy Design
- **Password Security:** PBKDF2-HMAC-SHA256 (310,000 iterations) with per-user random salts and constant-time comparison.
- **Session Security:** HMAC-SHA256 signed `HttpOnly` cookies (`SameSite=Lax`).
- **Document Protection:** Extension, size (5 MB max), and file magic-byte validation (`%PDF`, PNG, JPEG); files stored outside public static directories and served strictly via owner/admin authorization checks.
- **Data Minimization:** Only last 4 digits of bank account stored; no sensitive PII in logs or public endpoints.

## Slide 5: AI Innovation & Responsible AI Safeguards
- **Explainable Recommendations:** Transparent score breakdown (`Reasons`, `Missing Profile Info`, `Eligibility Gaps`, `Required Documents`).
- **Anti-Hallucination Grounding:** Chatbot answers strictly from verified MoTA database entries and authenticated student application statuses—never inventing deadlines or amounts.
- **Human-in-the-Loop Governance:** Mandatory disclaimer reminding students that official authorities make final eligibility and award decisions.

## Slide 6: Demonstration Workflow (Live Prototype)
1. Student registers or logs in -> completes academic/income profile.
2. Views AI Recommendations -> identifies top MoTA matches & required documents.
3. Submits online application + uploads PDF/image certificates -> receives unique reference ID (`ST-2026-...`).
4. Asks AI Scholarship Assistant about scheme rules or live status.
5. Administrator logs in -> verifies uploaded documents -> approves/requests missing docs/rejects with remarks -> student sees live timeline update and notification.

## Slide 7: Impact & Future Scope
- **Impact:** Reduces application errors, improves scheme awareness among ST and PVTG students, and streamlines state/ministry verification.
- **Future Enhancements:** DigiLocker & Aadhaar eKYC integration, multilingual regional/tribal language voice assistant, automated OCR document pre-check, and SMS/Email gateway alerts.
