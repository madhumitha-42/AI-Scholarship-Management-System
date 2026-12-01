from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.config import BASE_DIR, settings
from app.database import SessionLocal, get_db, init_db
from app.models import Student
from app.routers import admin, applications, auth, chatbot, realtime, recommendations, scholarships, students
from app.schemas import LegacyStudentRegisterRequest
from app.security import create_session_token, hash_password, set_session_cookie
from app.seed import seed_database

STATIC_DIR = (BASE_DIR / "static").resolve()
STATIC_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "SIH 2026 Problem Statement 26239: AI-Enabled Scholarship and Fellowship "
        "Management System for Scheduled Tribes (Ministry of Tribal Affairs)."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

# Mount public frontend assets only (uploads/ stays strictly private)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Include API routers
app.include_router(auth.router)
app.include_router(students.router)
app.include_router(scholarships.router)
app.include_router(recommendations.router)
app.include_router(applications.router)
app.include_router(chatbot.router)
app.include_router(admin.router)
app.include_router(realtime.router)


@app.exception_handler(Exception)
async def safe_global_exception_handler(_request: Request, _exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal error occurred. Please try again."},
    )


def _page_response(filename: str) -> FileResponse:
    target = (STATIC_DIR / filename).resolve()
    if not target.exists():
        raise HTTPException(status_code=404, detail="Page not found.")
    return FileResponse(str(target), media_type="text/html")


# 13 Portal Pages
@app.get("/", include_in_schema=False)
def page_landing():
    return _page_response("index.html")


@app.get("/register", include_in_schema=False)
def page_register():
    return _page_response("register.html")


@app.get("/login", include_in_schema=False)
def page_login():
    return _page_response("login.html")


@app.get("/dashboard", include_in_schema=False)
def page_dashboard():
    return _page_response("dashboard.html")


@app.get("/profile", include_in_schema=False)
def page_profile():
    return _page_response("profile.html")


@app.get("/scholarships", include_in_schema=False)
def page_scholarships():
    return _page_response("scholarships.html")


@app.get("/scholarship-details", include_in_schema=False)
def page_scholarship_details():
    return _page_response("scholarship-details.html")


@app.get("/recommendations", include_in_schema=False)
def page_recommendations():
    return _page_response("recommendations.html")


@app.get("/apply", include_in_schema=False)
def page_apply():
    return _page_response("apply.html")


@app.get("/tracking", include_in_schema=False)
def page_tracking():
    return _page_response("tracking.html")


@app.get("/assistant", include_in_schema=False)
def page_assistant():
    return _page_response("assistant.html")


@app.get("/admin", include_in_schema=False)
def page_admin():
    return _page_response("admin.html")


@app.get("/admin-applications", include_in_schema=False)
def page_admin_applications():
    return _page_response("admin-applications.html")


# Health check & backward-compatible starter endpoint
@app.get("/health", tags=["System"])
def health():
    return {
        "status": "OK",
        "ai_mode": "gemini" if settings.GEMINI_API_KEY else "verified_fallback",
        "sih_problem_id": "26239",
    }


@app.post("/register", tags=["Compatibility"])
def legacy_register_student(
    student: LegacyStudentRegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    """Backward-compatible endpoint matching initial main.py API."""
    existing = db.query(Student).filter(Student.email == student.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    new_student = Student(
        full_name=student.name.strip(),
        email=student.email,
        password_hash=hash_password(student.password),
        education_level=student.education.strip(),
        is_st_category=True,
    )
    db.add(new_student)
    db.commit()
    db.refresh(new_student)

    token = create_session_token(new_student.id, "student", new_student.email)
    set_session_cookie(response, token)

    return {
        "message": "Student registered successfully",
        "student_id": new_student.id,
        "name": new_student.full_name,
    }
