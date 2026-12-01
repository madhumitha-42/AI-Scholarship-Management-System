from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Application, Notification, Scholarship, Student
from app.routers.auth import serialize_student
from app.schemas import StudentProfileUpdate
from app.security import get_current_student

router = APIRouter(prefix="/api/student", tags=["Student Profile & Dashboard"])


@router.get("/profile")
def get_profile(student: Student = Depends(get_current_student)):
    return {"student": serialize_student(student)}


@router.put("/profile")
def update_profile(
    payload: StudentProfileUpdate,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    student.full_name = payload.full_name.strip()
    student.contact_number = payload.contact_number.strip() if payload.contact_number else None
    student.state = payload.state.strip() if payload.state else None
    student.district = payload.district.strip() if payload.district else None
    student.education_level = payload.education_level.strip()
    student.institution = payload.institution.strip() if payload.institution else None
    student.institution_type = payload.institution_type.strip() if payload.institution_type else None
    student.course = payload.course.strip() if payload.course else None
    student.academic_year = payload.academic_year.strip() if payload.academic_year else None
    student.academic_percentage = payload.academic_percentage
    student.annual_family_income = payload.annual_family_income
    student.is_st_category = payload.is_st_category
    student.is_pvtg = payload.is_pvtg
    student.gender = payload.gender.strip() if payload.gender else None
    student.hosteller_status = payload.hosteller_status.strip() if payload.hosteller_status else None
    student.disability_status = payload.disability_status

    student.profile_completed = bool(
        student.state
        and student.education_level
        and student.institution
        and student.academic_percentage is not None
        and student.annual_family_income is not None
    )

    db.commit()
    db.refresh(student)
    return {
        "message": "Profile updated successfully.",
        "student": serialize_student(student),
    }


@router.get("/dashboard")
def get_dashboard(
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    applications = (
        db.query(Application)
        .filter(Application.student_id == student.id)
        .order_by(Application.updated_at.desc())
        .all()
    )
    notifications = (
        db.query(Notification)
        .filter(Notification.recipient_role == "student", Notification.student_id == student.id)
        .order_by(Notification.created_at.desc())
        .limit(15)
        .all()
    )
    active_schemes_count = db.query(Scholarship).filter(Scholarship.is_active == True).count()  # noqa: E712

    status_counts = {}
    for app_row in applications:
        status_counts[app_row.status] = status_counts.get(app_row.status, 0) + 1

    unread_count = sum(1 for n in notifications if not n.is_read)

    return {
        "student": serialize_student(student),
        "summary": {
            "total_applications": len(applications),
            "active_scholarships_count": active_schemes_count,
            "unread_notifications": unread_count,
            "status_counts": status_counts,
        },
        "recent_applications": [
            {
                "id": a.id,
                "reference_number": a.reference_number,
                "scholarship_id": a.scholarship_id,
                "scholarship_title": a.scholarship.short_name if a.scholarship else "",
                "status": a.status,
                "remarks": a.remarks,
                "updated_at": a.updated_at.isoformat() if a.updated_at else None,
            }
            for a in applications[:5]
        ],
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "link_url": n.link_url,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notifications
        ],
    }


@router.get("/notifications")
def list_notifications(
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Notification)
        .filter(Notification.recipient_role == "student", Notification.student_id == student.id)
        .order_by(Notification.created_at.desc())
        .all()
    )
    return {
        "notifications": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "category": n.category,
                "link_url": n.link_url,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in rows
        ]
    }


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    notif = (
        db.query(Notification)
        .filter(
            Notification.id == notification_id,
            Notification.recipient_role == "student",
            Notification.student_id == student.id,
        )
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    return {"message": "Notification marked as read."}
