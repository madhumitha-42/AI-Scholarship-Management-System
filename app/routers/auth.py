from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Administrator, Student
from app.schemas import LoginRequest, StudentRegisterRequest
from app.security import (
    clear_session_cookie,
    create_session_token,
    get_optional_auth,
    hash_password,
    set_session_cookie,
    verify_password,
)
from app.services.notifications import notify_student
from app.services.realtime import event_bus

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def serialize_student(s: Student) -> dict:
    return {
        "id": s.id,
        "full_name": s.full_name,
        "email": s.email,
        "contact_number": s.contact_number,
        "state": s.state,
        "district": s.district,
        "education_level": s.education_level,
        "institution": s.institution,
        "institution_type": s.institution_type,
        "course": s.course,
        "academic_year": s.academic_year,
        "academic_percentage": s.academic_percentage,
        "annual_family_income": s.annual_family_income,
        "is_st_category": s.is_st_category,
        "is_pvtg": s.is_pvtg,
        "gender": s.gender,
        "hosteller_status": s.hosteller_status,
        "disability_status": s.disability_status,
        "profile_completed": s.profile_completed,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_student(
    payload: StudentRegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    existing = db.query(Student).filter(Student.email == payload.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email already exists.",
        )

    student = Student(
        full_name=payload.full_name.strip(),
        email=payload.email,
        password_hash=hash_password(payload.password),
        education_level=payload.education_level.strip(),
        state=payload.state.strip() if payload.state else None,
        contact_number=payload.contact_number.strip() if payload.contact_number else None,
        is_st_category=payload.is_st_category,
        profile_completed=False,
    )
    db.add(student)
    db.flush()

    notify_student(
        db=db,
        student_id=student.id,
        title="Welcome to the ST Scholarship & Fellowship Portal",
        message=(
            "Please complete your academic and family income profile to receive "
            "tailored AI scholarship recommendations."
        ),
        category="deadline",
        link_url="/profile",
    )
    db.commit()
    db.refresh(student)

    event_bus.publish(
        "student_registered",
        {"student_id": student.id, "full_name": student.full_name, "state": student.state},
        target_role="admin",
    )

    token = create_session_token(student.id, "student", student.email)
    set_session_cookie(response, token)

    return {
        "message": "Student registered successfully.",
        "role": "student",
        "student": serialize_student(student),
    }


@router.post("/login")
def login_student(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.email == payload.email).first()
    if not student or not verify_password(payload.password, student.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_session_token(student.id, "student", student.email)
    set_session_cookie(response, token)
    return {
        "message": "Login successful.",
        "role": "student",
        "student": serialize_student(student),
    }


@router.post("/admin/login")
def login_admin(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    admin = (
        db.query(Administrator)
        .filter(Administrator.email == payload.email, Administrator.is_active == True)  # noqa: E712
        .first()
    )
    if not admin or not verify_password(payload.password, admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator credentials.",
        )

    token = create_session_token(admin.id, "admin", admin.email)
    set_session_cookie(response, token)
    return {
        "message": "Administrator login successful.",
        "role": "admin",
        "admin": {
            "id": admin.id,
            "full_name": admin.full_name,
            "email": admin.email,
            "department": admin.department,
        },
    }


@router.post("/logout")
def logout(response: Response):
    clear_session_cookie(response)
    return {"message": "Logged out successfully."}


@router.get("/me")
def get_me(auth: Optional[dict] = Depends(get_optional_auth)):
    if not auth:
        return {"authenticated": False, "role": None, "user": None}
    if auth["role"] == "student":
        return {
            "authenticated": True,
            "role": "student",
            "user": serialize_student(auth["user"]),
        }
    admin = auth["user"]
    return {
        "authenticated": True,
        "role": "admin",
        "user": {
            "id": admin.id,
            "full_name": admin.full_name,
            "email": admin.email,
            "department": admin.department,
        },
    }
