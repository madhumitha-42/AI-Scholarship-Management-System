import json
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AdminActionLog,
    Administrator,
    Application,
    ApplicationStatusHistory,
    Scholarship,
    Student,
    UploadedDocument,
)
from app.routers.applications import serialize_application, serialize_document
from app.routers.scholarships import serialize_scholarship
from app.schemas import (
    ApplicationDecisionRequest,
    DocumentVerificationRequest,
    ScholarshipUpsertRequest,
)
from app.security import get_current_admin
from app.services.notifications import notify_student
from app.services.realtime import event_bus

router = APIRouter(prefix="/api/admin", tags=["Administrator Portal"])


def _log_admin_action(
    db: Session,
    admin_id: int,
    action: str,
    target_type: str,
    target_id: Optional[int],
    details: str,
) -> None:
    db.add(
        AdminActionLog(
            admin_id=admin_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details[:1000],
        )
    )


@router.get("/stats")
def get_admin_stats(
    admin: Administrator = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    total_students = db.query(Student).count()
    total_scholarships = db.query(Scholarship).filter(Scholarship.is_active == True).count()  # noqa: E712
    total_applications = db.query(Application).count()
    total_documents = db.query(UploadedDocument).count()

    status_rows = (
        db.query(Application.status, func.count(Application.id))
        .group_by(Application.status)
        .all()
    )
    by_status = {status_name: cnt for status_name, cnt in status_rows}

    recent_logs = (
        db.query(AdminActionLog)
        .order_by(AdminActionLog.created_at.desc())
        .limit(10)
        .all()
    )

    return {
        "admin": {
            "id": admin.id,
            "full_name": admin.full_name,
            "email": admin.email,
            "department": admin.department,
        },
        "stats": {
            "total_students": total_students,
            "total_scholarships": total_scholarships,
            "total_applications": total_applications,
            "total_documents": total_documents,
            "by_status": by_status,
        },
        "recent_actions": [
            {
                "id": log.id,
                "action": log.action,
                "target_type": log.target_type,
                "target_id": log.target_id,
                "details": log.details,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in recent_logs
        ],
    }


@router.get("/students")
def list_students(
    q: Optional[str] = Query(default=None),
    admin: Administrator = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(Student)
    if q:
        term = f"%{q.strip()}%"
        query = query.filter(
            (Student.full_name.ilike(term))
            | (Student.email.ilike(term))
            | (Student.state.ilike(term))
            | (Student.institution.ilike(term))
        )
    rows = query.order_by(Student.created_at.desc()).all()
    return {
        "students": [
            {
                "id": s.id,
                "full_name": s.full_name,
                "email": s.email,
                "state": s.state,
                "education_level": s.education_level,
                "institution": s.institution,
                "course": s.course,
                "academic_percentage": s.academic_percentage,
                "annual_family_income": s.annual_family_income,
                "is_st_category": s.is_st_category,
                "is_pvtg": s.is_pvtg,
                "profile_completed": s.profile_completed,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in rows
        ]
    }


@router.get("/applications")
def list_all_applications(
    status_filter: Optional[str] = Query(default=None),
    scholarship_id: Optional[int] = Query(default=None),
    admin: Administrator = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(Application)
    if status_filter:
        query = query.filter(Application.status == status_filter)
    if scholarship_id:
        query = query.filter(Application.scholarship_id == scholarship_id)
    apps = query.order_by(Application.updated_at.desc()).all()
    return {"applications": [serialize_application(a, include_admin_notes=True) for a in apps]}


@router.get("/applications/{application_id}")
def get_application_detail(
    application_id: int,
    admin: Administrator = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    app_row = db.query(Application).filter(Application.id == application_id).first()
    if not app_row:
        raise HTTPException(status_code=404, detail="Application not found.")
    return {"application": serialize_application(app_row, include_admin_notes=True)}


@router.post("/applications/{application_id}/decision")
def decide_application(
    application_id: int,
    payload: ApplicationDecisionRequest,
    admin: Administrator = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    app_row = db.query(Application).filter(Application.id == application_id).first()
    if not app_row:
        raise HTTPException(status_code=404, detail="Application not found.")

    old_status = app_row.status
    app_row.status = payload.status
    app_row.remarks = payload.remarks.strip()
    if payload.admin_internal_notes is not None:
        app_row.admin_internal_notes = payload.admin_internal_notes.strip()
    app_row.reviewed_by_admin_id = admin.id
    app_row.reviewed_at = datetime.now(timezone.utc)

    db.add(
        ApplicationStatusHistory(
            application_id=app_row.id,
            old_status=old_status,
            new_status=payload.status,
            changed_by_role="admin",
            changed_by_id=admin.id,
            remarks=payload.remarks.strip(),
        )
    )

    notif_category = "document" if payload.status == "Documents Required" else "status"
    notify_student(
        db=db,
        student_id=app_row.student_id,
        title=f"Application {payload.status} ({app_row.reference_number})",
        message=f"Status updated to '{payload.status}' for {app_row.scholarship.short_name}. Remarks: {payload.remarks.strip()}",
        category=notif_category,
        link_url="/tracking",
    )

    _log_admin_action(
        db=db,
        admin_id=admin.id,
        action=f"APPLICATION_{payload.status.upper().replace(' ', '_')}",
        target_type="application",
        target_id=app_row.id,
        details=f"Changed {app_row.reference_number} from {old_status} to {payload.status}",
    )

    db.commit()
    db.refresh(app_row)

    event_bus.publish(
        "application_updated",
        {
            "application_id": app_row.id,
            "reference_number": app_row.reference_number,
            "status": app_row.status,
            "remarks": app_row.remarks,
        },
        target_role="student",
        student_id=app_row.student_id,
    )
    event_bus.publish(
        "application_updated",
        {
            "application_id": app_row.id,
            "reference_number": app_row.reference_number,
            "status": app_row.status,
        },
        target_role="admin",
    )

    return {
        "message": f"Application updated to {payload.status}.",
        "application": serialize_application(app_row, include_admin_notes=True),
    }


@router.post("/documents/{doc_id}/verify")
def verify_document(
    doc_id: int,
    payload: DocumentVerificationRequest,
    admin: Administrator = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    doc = db.query(UploadedDocument).filter(UploadedDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    doc.verification_status = payload.verification_status
    doc.reviewer_remarks = payload.reviewer_remarks.strip() if payload.reviewer_remarks else None
    doc.verified_at = datetime.now(timezone.utc)

    if payload.verification_status in {"Rejected", "Reupload Required"}:
        notify_student(
            db=db,
            student_id=doc.student_id,
            title=f"Document Action Required: {doc.document_type}",
            message=(
                f"Your uploaded '{doc.document_type}' was marked '{payload.verification_status}'. "
                f"{doc.reviewer_remarks or 'Please upload a clear PDF or image.'}"
            ),
            category="document",
            link_url="/tracking",
        )

    _log_admin_action(
        db=db,
        admin_id=admin.id,
        action=f"DOCUMENT_{payload.verification_status.upper().replace(' ', '_')}",
        target_type="document",
        target_id=doc.id,
        details=f"Document '{doc.document_type}' for application_id={doc.application_id} marked {payload.verification_status}",
    )

    db.commit()
    db.refresh(doc)
    event_bus.publish(
        "document_verified",
        {
            "document_id": doc.id,
            "application_id": doc.application_id,
            "document_type": doc.document_type,
            "verification_status": doc.verification_status,
        },
        target_role="student",
        student_id=doc.student_id,
    )
    event_bus.publish(
        "document_verified",
        {"document_id": doc.id, "application_id": doc.application_id},
        target_role="admin",
    )
    return {"message": "Document verification status updated.", "document": serialize_document(doc)}


@router.post("/scholarships", status_code=status.HTTP_201_CREATED)
def create_scholarship(
    payload: ScholarshipUpsertRequest,
    admin: Administrator = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    existing = db.query(Scholarship).filter(Scholarship.code == payload.code.strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Scholarship code already exists.")

    scheme = Scholarship(
        code=payload.code.strip(),
        title=payload.title.strip(),
        short_name=payload.short_name.strip(),
        category=payload.category.strip(),
        scheme_type=payload.scheme_type.strip(),
        provider=payload.provider.strip(),
        description=payload.description.strip(),
        education_levels_json=json.dumps(payload.education_levels),
        income_limit_inr=payload.income_limit_inr,
        min_percentage=payload.min_percentage,
        requires_st_category=payload.requires_st_category,
        eligibility_summary=payload.eligibility_summary.strip(),
        benefits_summary=payload.benefits_summary.strip(),
        required_documents_json=json.dumps(payload.required_documents),
        application_procedure=payload.application_procedure.strip(),
        official_portal_url=payload.official_portal_url.strip() if payload.official_portal_url else "",
        deadline_date=payload.deadline_date.strip() if payload.deadline_date else "",
        deadline_note=payload.deadline_note.strip() if payload.deadline_note else "",
        is_verified_official=payload.is_verified_official,
        is_demo_data=payload.is_demo_data,
        source_reference=payload.source_reference.strip() if payload.source_reference else "Admin Portal",
        is_active=payload.is_active,
    )
    db.add(scheme)
    db.flush()

    _log_admin_action(
        db=db,
        admin_id=admin.id,
        action="SCHOLARSHIP_CREATED",
        target_type="scholarship",
        target_id=scheme.id,
        details=f"Created scheme {scheme.code}",
    )
    db.commit()
    db.refresh(scheme)
    event_bus.publish(
        "scholarship_updated",
        {"scholarship_id": scheme.id, "title": scheme.short_name, "action": "created"},
        target_role="all",
    )
    return {"message": "Scholarship scheme created.", "scholarship": serialize_scholarship(scheme)}


@router.put("/scholarships/{scholarship_id}")
def update_scholarship(
    scholarship_id: int,
    payload: ScholarshipUpsertRequest,
    admin: Administrator = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    scheme = db.query(Scholarship).filter(Scholarship.id == scholarship_id).first()
    if not scheme:
        raise HTTPException(status_code=404, detail="Scholarship scheme not found.")

    scheme.title = payload.title.strip()
    scheme.short_name = payload.short_name.strip()
    scheme.category = payload.category.strip()
    scheme.scheme_type = payload.scheme_type.strip()
    scheme.provider = payload.provider.strip()
    scheme.description = payload.description.strip()
    scheme.education_levels_json = json.dumps(payload.education_levels)
    scheme.income_limit_inr = payload.income_limit_inr
    scheme.min_percentage = payload.min_percentage
    scheme.requires_st_category = payload.requires_st_category
    scheme.eligibility_summary = payload.eligibility_summary.strip()
    scheme.benefits_summary = payload.benefits_summary.strip()
    scheme.required_documents_json = json.dumps(payload.required_documents)
    scheme.application_procedure = payload.application_procedure.strip()
    scheme.official_portal_url = payload.official_portal_url.strip() if payload.official_portal_url else ""
    scheme.deadline_date = payload.deadline_date.strip() if payload.deadline_date else ""
    scheme.deadline_note = payload.deadline_note.strip() if payload.deadline_note else ""
    scheme.is_verified_official = payload.is_verified_official
    scheme.is_demo_data = payload.is_demo_data
    scheme.source_reference = payload.source_reference.strip() if payload.source_reference else scheme.source_reference
    scheme.is_active = payload.is_active

    _log_admin_action(
        db=db,
        admin_id=admin.id,
        action="SCHOLARSHIP_UPDATED",
        target_type="scholarship",
        target_id=scheme.id,
        details=f"Updated scheme {scheme.code}",
    )
    db.commit()
    db.refresh(scheme)
    event_bus.publish(
        "scholarship_updated",
        {"scholarship_id": scheme.id, "title": scheme.short_name, "action": "updated"},
        target_role="all",
    )
    return {"message": "Scholarship scheme updated.", "scholarship": serialize_scholarship(scheme)}
