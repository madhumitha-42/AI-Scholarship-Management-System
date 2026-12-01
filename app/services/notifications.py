from typing import Optional
from sqlalchemy.orm import Session

from app.models import Notification


def notify_student(
    db: Session,
    student_id: int,
    title: str,
    message: str,
    category: str = "info",
    link_url: Optional[str] = None,
) -> Notification:
    notif = Notification(
        recipient_role="student",
        student_id=student_id,
        title=title,
        message=message,
        category=category,
        link_url=link_url,
    )
    db.add(notif)
    return notif


def notify_admins(
    db: Session,
    title: str,
    message: str,
    category: str = "info",
    link_url: Optional[str] = None,
) -> Notification:
    notif = Notification(
        recipient_role="admin",
        admin_id=None,
        title=title,
        message=message,
        category=category,
        link_url=link_url,
    )
    db.add(notif)
    return notif
