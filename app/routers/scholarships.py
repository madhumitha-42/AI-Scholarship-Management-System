import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Scholarship

router = APIRouter(prefix="/api/scholarships", tags=["Scholarships"])


def serialize_scholarship(s: Scholarship) -> dict:
    try:
        edu_levels = json.loads(s.education_levels_json or "[]")
    except ValueError:
        edu_levels = []
    try:
        req_docs = json.loads(s.required_documents_json or "[]")
    except ValueError:
        req_docs = []

    return {
        "id": s.id,
        "code": s.code,
        "title": s.title,
        "short_name": s.short_name,
        "category": s.category,
        "scheme_type": s.scheme_type,
        "provider": s.provider,
        "description": s.description,
        "education_levels": edu_levels,
        "income_limit_inr": s.income_limit_inr,
        "min_percentage": s.min_percentage,
        "requires_st_category": s.requires_st_category,
        "eligibility_summary": s.eligibility_summary,
        "benefits_summary": s.benefits_summary,
        "required_documents": req_docs,
        "application_procedure": s.application_procedure,
        "official_portal_url": s.official_portal_url,
        "deadline_date": s.deadline_date,
        "deadline_note": s.deadline_note,
        "is_verified_official": s.is_verified_official,
        "is_demo_data": s.is_demo_data,
        "source_reference": s.source_reference,
        "is_active": s.is_active,
    }


@router.get("")
def list_scholarships(
    q: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    education_level: Optional[str] = Query(default=None),
    verified_only: bool = Query(default=False),
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    query = db.query(Scholarship)
    if not include_inactive:
        query = query.filter(Scholarship.is_active == True)  # noqa: E712
    if verified_only:
        query = query.filter(Scholarship.is_verified_official == True)  # noqa: E712
    if category:
        query = query.filter(Scholarship.category.ilike(f"%{category.strip()}%"))

    rows = query.order_by(Scholarship.is_verified_official.desc(), Scholarship.id.asc()).all()
    results = []
    q_norm = (q or "").strip().lower()
    lvl_norm = (education_level or "").strip().lower()

    for row in rows:
        item = serialize_scholarship(row)
        if q_norm:
            haystack = " ".join(
                [
                    item["title"],
                    item["short_name"],
                    item["category"],
                    item["description"],
                    item["eligibility_summary"],
                    item["provider"],
                ]
            ).lower()
            if q_norm not in haystack:
                continue
        if lvl_norm:
            if not any(lvl_norm in lvl.lower() for lvl in item["education_levels"]):
                continue
        results.append(item)

    return {"scholarships": results, "total": len(results)}


@router.get("/{scholarship_id}")
def get_scholarship(scholarship_id: int, db: Session = Depends(get_db)):
    scheme = db.query(Scholarship).filter(Scholarship.id == scholarship_id).first()
    if not scheme:
        raise HTTPException(status_code=404, detail="Scholarship scheme not found.")
    return {"scholarship": serialize_scholarship(scheme)}
