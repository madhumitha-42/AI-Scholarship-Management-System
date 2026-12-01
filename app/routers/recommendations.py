from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Scholarship
from app.schemas import RecommendationInput
from app.security import get_current_student, get_optional_auth
from app.services.ai_engine import evaluate_recommendations

router = APIRouter(prefix="/api/recommendations", tags=["AI Recommendations"])


@router.get("")
def get_my_recommendations(
    student=Depends(get_current_student),
    db: Session = Depends(get_db),
):
    schemes = db.query(Scholarship).filter(Scholarship.is_active == True).all()  # noqa: E712
    profile = {
        "education_level": student.education_level,
        "annual_family_income": student.annual_family_income,
        "academic_percentage": student.academic_percentage,
        "is_st_category": student.is_st_category,
        "institution_type": student.institution_type,
        "is_pvtg": student.is_pvtg,
    }
    return evaluate_recommendations(profile, schemes)


@router.post("/evaluate")
def evaluate_custom_recommendations(
    payload: RecommendationInput,
    auth: Optional[dict] = Depends(get_optional_auth),
    db: Session = Depends(get_db),
):
    schemes = db.query(Scholarship).filter(Scholarship.is_active == True).all()  # noqa: E712
    base_profile = {}
    if auth and auth.get("role") == "student":
        s = auth["user"]
        base_profile = {
            "education_level": s.education_level,
            "annual_family_income": s.annual_family_income,
            "academic_percentage": s.academic_percentage,
            "is_st_category": s.is_st_category,
            "institution_type": s.institution_type,
            "is_pvtg": s.is_pvtg,
        }

    merged = {
        "education_level": payload.education_level if payload.education_level is not None else base_profile.get("education_level"),
        "annual_family_income": payload.annual_family_income if payload.annual_family_income is not None else base_profile.get("annual_family_income"),
        "academic_percentage": payload.academic_percentage if payload.academic_percentage is not None else base_profile.get("academic_percentage"),
        "is_st_category": payload.is_st_category if payload.is_st_category is not None else base_profile.get("is_st_category"),
        "institution_type": payload.institution_type if payload.institution_type is not None else base_profile.get("institution_type"),
        "is_pvtg": payload.is_pvtg or bool(base_profile.get("is_pvtg")),
    }
    return evaluate_recommendations(merged, schemes)
