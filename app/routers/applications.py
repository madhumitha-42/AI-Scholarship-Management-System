import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    Application,
    ApplicationStatusHistory,
    Scholarship,
    Student,
    UploadedDocument,
)
from app.schemas import ApplicationCreateRequest
from app.security import (
    get_authenticated_actor,
    get_current_student,
    validate_upload_file,
)
from app.services.notifications import notify_admins, notify_student
from app.services.realtime import event_bus

router = APIRouter(prefix="/api", tags=["Applications & Documents"])


def _generate_ref_number(student_id: int, scholarship_id: int) -> str:
    year = datetime.now(timezone.utc).year
    rand = secrets.token_hex(3).upper()
    return f"ST-{year}-{scholarship_id:02d}{student_id:03d}-{rand}"


def serialize_document(d: UploadedDocument) -> dict:
    return {
        "id": d.id,
        "application_id": d.application_id,
        "document_type": d.document_type,
        "original_filename": d.original_filename,
        "mime_type": d.mime_type,
        "file_size_bytes": d.file_size_bytes,
        "verification_status": d.verification_status,
        "reviewer_remarks": d.reviewer_remarks,
        "uploaded_at": d.uploaded_at.isoformat() if d.uploaded_at else None,
        "verified_at": d.verified_at.isoformat() if d.verified_at else None,
        "download_url": f"/api/documents/{d.id}/download",
    }


def serialize_application(a: Application, include_admin_notes: bool = False) -> dict:
    try:
        required_docs = json.loads(a.scholarship.required_documents_json or "[]") if a.scholarship else []
    except ValueError:
        required_docs = []

    uploaded_types = {d.document_type.strip().lower() for d in a.documents}
    missing_docs = [
        req for req in required_docs if req.strip().lower() not in uploaded_types
    ]

    data = {
        "id": a.id,
        "reference_number": a.reference_number,
        "student_id": a.student_id,
        "scholarship_id": a.scholarship_id,
        "scholarship_title": a.scholarship.title if a.scholarship else "",
        "scholarship_short_name": a.scholarship.short_name if a.scholarship else "",
        "scholarship_category": a.scholarship.category if a.scholarship else "",
        "status": a.status,
        "academic_year_applying": a.academic_year_applying,
        "institution_name": a.institution_name,
        "course_name": a.course_name,
        "previous_percentage": a.previous_percentage,
        "annual_family_income": a.annual_family_income,
        "statement_of_purpose": a.statement_of_purpose,
        "bank_account_last4": a.bank_account_last4,
        "declaration_accepted": a.declaration_accepted,
        "remarks": a.remarks,
        "required_documents": required_docs,
        "missing_documents": missing_docs,
        "documents": [serialize_document(d) for d in a.documents],
        "status_history": [
            {
                "id": h.id,
                "old_status": h.old_status,
                "new_status": h.new_status,
                "changed_by_role": h.changed_by_role,
                "remarks": h.remarks,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            }
            for h in a.status_history
        ],
        "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
        "reviewed_at": a.reviewed_at.isoformat() if a.reviewed_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }
    if include_admin_notes:
        data["admin_internal_notes"] = a.admin_internal_notes
        if a.student:
            data["student"] = {
                "id": a.student.id,
                "full_name": a.student.full_name,
                "email": a.student.email,
                "state": a.student.state,
                "education_level": a.student.education_level,
                "is_st_category": a.student.is_st_category,
                "is_pvtg": a.student.is_pvtg,
            }
    return data


@router.post("/applications", status_code=status.HTTP_201_CREATED)
def create_or_update_application(
    payload: ApplicationCreateRequest,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    scheme = (
        db.query(Scholarship)
        .filter(Scholarship.id == payload.scholarship_id, Scholarship.is_active == True)  # noqa: E712
        .first()
    )
    if not scheme:
        raise HTTPException(status_code=404, detail="Scholarship scheme not found or inactive.")

    existing = (
        db.query(Application)
        .filter(
            Application.student_id == student.id,
            Application.scholarship_id == payload.scholarship_id,
        )
        .first()
    )
    if existing:
        if existing.status not in {"Draft", "Documents Required"}:
            raise HTTPException(
                status_code=409,
                detail=f"You already have an active application ({existing.reference_number}) for this scheme.",
            )
        # Update existing draft
        existing.academic_year_applying = payload.academic_year_applying.strip()
        existing.institution_name = payload.institution_name.strip()
        existing.course_name = payload.course_name.strip()
        existing.previous_percentage = payload.previous_percentage
        existing.annual_family_income = payload.annual_family_income
        existing.statement_of_purpose = payload.statement_of_purpose
        existing.bank_account_last4 = payload.bank_account_last4
        existing.declaration_accepted = payload.declaration_accepted
        app_row = existing
    else:
        app_row = Application(
            reference_number=_generate_ref_number(student.id, scheme.id),
            student_id=student.id,
            scholarship_id=scheme.id,
            status="Draft",
            academic_year_applying=payload.academic_year_applying.strip(),
            institution_name=payload.institution_name.strip(),
            course_name=payload.course_name.strip(),
            previous_percentage=payload.previous_percentage,
            annual_family_income=payload.annual_family_income,
            statement_of_purpose=payload.statement_of_purpose,
            bank_account_last4=payload.bank_account_last4,
            declaration_accepted=payload.declaration_accepted,
        )
        db.add(app_row)
        db.flush()
        db.add(
            ApplicationStatusHistory(
                application_id=app_row.id,
                old_status=None,
                new_status="Draft",
                changed_by_role="student",
                changed_by_id=student.id,
                remarks="Application draft created.",
            )
        )

    if payload.submit_now:
        if not payload.declaration_accepted:
            raise HTTPException(
                status_code=400,
                detail="Please accept the student self-declaration before submitting.",
            )
        old_status = app_row.status
        app_row.status = "Submitted"
        app_row.submitted_at = datetime.now(timezone.utc)
        db.add(
            ApplicationStatusHistory(
                application_id=app_row.id,
                old_status=old_status,
                new_status="Submitted",
                changed_by_role="student",
                changed_by_id=student.id,
                remarks="Application submitted online by student.",
            )
        )
        notify_student(
            db=db,
            student_id=student.id,
            title=f"Application Submitted ({app_row.reference_number})",
            message=f"Your application for {scheme.short_name} has been submitted successfully.",
            category="submission",
            link_url="/tracking",
        )
        notify_admins(
            db=db,
            title=f"New Application Received ({app_row.reference_number})",
            message=f"Application submitted for {scheme.short_name}.",
            category="submission",
            link_url="/admin-applications",
        )

    db.commit()
    db.refresh(app_row)

    event_bus.publish(
        "application_updated",
        {
            "application_id": app_row.id,
            "reference_number": app_row.reference_number,
            "status": app_row.status,
            "scheme": scheme.short_name,
        },
        target_role="admin",
    )
    event_bus.publish(
        "application_updated",
        {
            "application_id": app_row.id,
            "reference_number": app_row.reference_number,
            "status": app_row.status,
            "scheme": scheme.short_name,
        },
        target_role="student",
        student_id=student.id,
    )

    return {
        "message": "Application submitted successfully." if app_row.status == "Submitted" else "Application draft saved.",
        "application": serialize_application(app_row),
    }


@router.post("/applications/{application_id}/submit")
def submit_existing_application(
    application_id: int,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    app_row = (
        db.query(Application)
        .filter(Application.id == application_id, Application.student_id == student.id)
        .first()
    )
    if not app_row:
        raise HTTPException(status_code=404, detail="Application not found.")
    if app_row.status not in {"Draft", "Documents Required"}:
        raise HTTPException(status_code=400, detail=f"Cannot submit application from status '{app_row.status}'.")

    old_status = app_row.status
    app_row.status = "Submitted"
    app_row.declaration_accepted = True
    app_row.submitted_at = app_row.submitted_at or datetime.now(timezone.utc)
    db.add(
        ApplicationStatusHistory(
            application_id=app_row.id,
            old_status=old_status,
            new_status="Submitted",
            changed_by_role="student",
            changed_by_id=student.id,
            remarks="Application submitted / resubmitted after document upload.",
        )
    )
    notify_student(
        db=db,
        student_id=student.id,
        title=f"Application Submitted ({app_row.reference_number})",
        message=f"Your application for {app_row.scholarship.short_name} is now queued for review.",
        category="submission",
        link_url="/tracking",
    )
    notify_admins(
        db=db,
        title=f"Application Ready for Review ({app_row.reference_number})",
        message=f"Updated submission for {app_row.scholarship.short_name}.",
        category="submission",
        link_url="/admin-applications",
    )
    db.commit()
    db.refresh(app_row)
    event_bus.publish(
        "application_updated",
        {
            "application_id": app_row.id,
            "reference_number": app_row.reference_number,
            "status": app_row.status,
            "scheme": app_row.scholarship.short_name if app_row.scholarship else "",
        },
        target_role="admin",
    )
    event_bus.publish(
        "application_updated",
        {
            "application_id": app_row.id,
            "reference_number": app_row.reference_number,
            "status": app_row.status,
        },
        target_role="student",
        student_id=student.id,
    )
    return {"message": "Application submitted successfully.", "application": serialize_application(app_row)}


@router.get("/applications")
def list_my_applications(
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    apps = (
        db.query(Application)
        .filter(Application.student_id == student.id)
        .order_by(Application.updated_at.desc())
        .all()
    )
    return {"applications": [serialize_application(a) for a in apps]}


@router.get("/applications/{application_id}")
def get_my_application(
    application_id: int,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    app_row = (
        db.query(Application)
        .filter(Application.id == application_id, Application.student_id == student.id)
        .first()
    )
    if not app_row:
        raise HTTPException(status_code=404, detail="Application not found.")
    return {"application": serialize_application(app_row)}


@router.post("/applications/{application_id}/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    application_id: int,
    document_type: str = Form(...),
    file: UploadFile = File(...),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    app_row = (
        db.query(Application)
        .filter(Application.id == application_id, Application.student_id == student.id)
        .first()
    )
    if not app_row:
        raise HTTPException(status_code=404, detail="Application not found.")

    content = await file.read()
    ext, normalized_mime = validate_upload_file(file.filename or "", file.content_type or "", content)

    stored_name = f"app{app_row.id}_stu{student.id}_{secrets.token_hex(12)}{ext}"
    target_path = (settings.UPLOAD_DIR / stored_name).resolve()
    if settings.UPLOAD_DIR not in target_path.parents:
        raise HTTPException(status_code=400, detail="Invalid upload storage path.")
    target_path.write_bytes(content)

    doc = UploadedDocument(
        application_id=app_row.id,
        student_id=student.id,
        document_type=document_type.strip()[:120],
        original_filename=Path(file.filename or f"document{ext}").name[:255],
        stored_filename=stored_name,
        mime_type=normalized_mime,
        file_size_bytes=len(content),
        verification_status="Pending",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    event_bus.publish(
        "document_uploaded",
        {
            "application_id": app_row.id,
            "document_id": doc.id,
            "document_type": doc.document_type,
        },
        target_role="admin",
    )
    event_bus.publish(
        "document_uploaded",
        {
            "application_id": app_row.id,
            "document_id": doc.id,
            "document_type": doc.document_type,
        },
        target_role="student",
        student_id=student.id,
    )
    return {
        "message": "Document uploaded securely.",
        "document": serialize_document(doc),
    }


@router.get("/documents/{doc_id}/download")
def download_document(
    doc_id: int,
    actor: dict = Depends(get_authenticated_actor),
    db: Session = Depends(get_db),
):
    doc = db.query(UploadedDocument).filter(UploadedDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    is_admin = actor["role"] == "admin"
    is_owner = actor["role"] == "student" and doc.student_id == actor["user"].id
    if not (is_admin or is_owner):
        raise HTTPException(status_code=403, detail="Unauthorized access to document.")

    file_path = (settings.UPLOAD_DIR / doc.stored_filename).resolve()
    if not file_path.exists() or settings.UPLOAD_DIR not in file_path.parents:
        raise HTTPException(status_code=404, detail="Stored file not found.")

    return FileResponse(
        path=str(file_path),
        media_type=doc.mime_type,
        filename=doc.original_filename,
    )
