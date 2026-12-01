from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Application, Scholarship
from app.schemas import ChatbotAskRequest
from app.security import get_optional_auth
from app.services.ai_engine import answer_chatbot_question

router = APIRouter(prefix="/api/chatbot", tags=["AI Scholarship Assistant"])


@router.post("/ask")
def ask_assistant(
    payload: ChatbotAskRequest,
    auth: Optional[dict] = Depends(get_optional_auth),
    db: Session = Depends(get_db),
):
    schemes = db.query(Scholarship).filter(Scholarship.is_active == True).all()  # noqa: E712
    student = None
    student_apps = None
    if auth and auth.get("role") == "student":
        student = auth["user"]
        student_apps = (
            db.query(Application)
            .filter(Application.student_id == student.id)
            .all()
        )
    return answer_chatbot_question(
        question=payload.question,
        scholarships=schemes,
        student=student,
        student_applications=student_apps,
    )
