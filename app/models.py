from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(180), unique=True, nullable=False, index=True)
    password_hash = Column(String(256), nullable=False)

    # Profile & eligibility fields (only necessary info, no sensitive exposure)
    contact_number = Column(String(20), nullable=True)
    state = Column(String(100), nullable=True)
    district = Column(String(100), nullable=True)
    education_level = Column(String(80), nullable=False, default="Undergraduate")
    institution = Column(String(200), nullable=True)
    institution_type = Column(String(100), nullable=True)  # e.g., School, Central Univ, IIT/IIM/NIT, Foreign Univ
    course = Column(String(150), nullable=True)
    academic_year = Column(String(40), nullable=True)
    academic_percentage = Column(Float, nullable=True)
    annual_family_income = Column(Integer, nullable=True)  # in INR
    is_st_category = Column(Boolean, default=True, nullable=False)
    is_pvtg = Column(Boolean, default=False, nullable=False)  # Particularly Vulnerable Tribal Group
    gender = Column(String(30), nullable=True)
    hosteller_status = Column(String(30), nullable=True)  # Day Scholar / Hosteller
    disability_status = Column(Boolean, default=False, nullable=False)
    profile_completed = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    applications = relationship("Application", back_populates="student", cascade="all, delete-orphan")
    documents = relationship("UploadedDocument", back_populates="student", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="student", cascade="all, delete-orphan")


class Administrator(Base):
    __tablename__ = "administrators"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(180), unique=True, nullable=False, index=True)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(50), default="admin", nullable=False)
    department = Column(String(150), default="Scholarship & Fellowship Division", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    reviewed_applications = relationship("Application", back_populates="reviewed_by_admin")
    action_logs = relationship("AdminActionLog", back_populates="admin", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="admin", cascade="all, delete-orphan")


class Scholarship(Base):
    __tablename__ = "scholarships"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(60), unique=True, nullable=False, index=True)
    title = Column(String(250), nullable=False)
    short_name = Column(String(100), nullable=False)
    category = Column(String(80), nullable=False)  # Pre-Matric, Post-Matric, Fellowship, Top Class, Overseas, Demo
    scheme_type = Column(String(80), nullable=False)  # Centrally Sponsored Scheme / Central Sector Scheme / Demo
    provider = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)

    # Structured eligibility & metadata (JSON-encoded strings for SQLite + PostgreSQL portability)
    education_levels_json = Column(Text, nullable=False, default="[]")
    income_limit_inr = Column(Integer, nullable=True)  # None means no upper income cap or per official notice
    min_percentage = Column(Float, nullable=True)
    requires_st_category = Column(Boolean, default=True, nullable=False)
    eligibility_summary = Column(Text, nullable=False)
    benefits_summary = Column(Text, nullable=False)
    required_documents_json = Column(Text, nullable=False, default="[]")
    application_procedure = Column(Text, nullable=False)

    official_portal_url = Column(String(300), nullable=True)
    deadline_date = Column(String(40), nullable=True)  # ISO date or cycle label
    deadline_note = Column(String(250), nullable=True)

    # Clear distinction between verified official data vs demonstration data
    is_verified_official = Column(Boolean, default=True, nullable=False)
    is_demo_data = Column(Boolean, default=False, nullable=False)
    source_reference = Column(String(250), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    applications = relationship("Application", back_populates="scholarship")


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("student_id", "scholarship_id", name="uq_student_scholarship_application"),
    )

    id = Column(Integer, primary_key=True, index=True)
    reference_number = Column(String(40), unique=True, nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    scholarship_id = Column(Integer, ForeignKey("scholarships.id", ondelete="CASCADE"), nullable=False, index=True)

    # Statuses: Draft, Submitted, Under Review, Documents Required, Approved, Rejected
    status = Column(String(40), nullable=False, default="Draft", index=True)

    academic_year_applying = Column(String(40), nullable=False)
    institution_name = Column(String(200), nullable=False)
    course_name = Column(String(150), nullable=False)
    previous_percentage = Column(Float, nullable=True)
    annual_family_income = Column(Integer, nullable=True)
    statement_of_purpose = Column(Text, nullable=True)
    bank_account_last4 = Column(String(4), nullable=True)  # Store only last 4 digits for privacy
    declaration_accepted = Column(Boolean, default=False, nullable=False)

    remarks = Column(Text, nullable=True)  # Student-visible remarks from admin
    admin_internal_notes = Column(Text, nullable=True)  # Internal notes not shown to student

    submitted_at = Column(DateTime(timezone=True), nullable=True)
    reviewed_by_admin_id = Column(Integer, ForeignKey("administrators.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    student = relationship("Student", back_populates="applications")
    scholarship = relationship("Scholarship", back_populates="applications")
    reviewed_by_admin = relationship("Administrator", back_populates="reviewed_applications")
    documents = relationship("UploadedDocument", back_populates="application", cascade="all, delete-orphan")
    status_history = relationship(
        "ApplicationStatusHistory",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationStatusHistory.created_at.asc()",
    )


class UploadedDocument(Base):
    __tablename__ = "uploaded_documents"

    id = Column(Integer, primary_key=True, index=True)
    application_id = Column(Integer, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)

    document_type = Column(String(120), nullable=False)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), unique=True, nullable=False)
    mime_type = Column(String(100), nullable=False)
    file_size_bytes = Column(Integer, nullable=False)

    # Verification status: Pending, Verified, Rejected, Reupload Required
    verification_status = Column(String(40), nullable=False, default="Pending")
    reviewer_remarks = Column(Text, nullable=True)

    uploaded_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    verified_at = Column(DateTime(timezone=True), nullable=True)

    application = relationship("Application", back_populates="documents")
    student = relationship("Student", back_populates="documents")


class ApplicationStatusHistory(Base):
    __tablename__ = "application_status_history"

    id = Column(Integer, primary_key=True, index=True)
    application_id = Column(Integer, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True)
    old_status = Column(String(40), nullable=True)
    new_status = Column(String(40), nullable=False)
    changed_by_role = Column(String(30), nullable=False)  # student / admin / system
    changed_by_id = Column(Integer, nullable=True)
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    application = relationship("Application", back_populates="status_history")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    recipient_role = Column(String(20), nullable=False)  # student / admin
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=True, index=True)
    admin_id = Column(Integer, ForeignKey("administrators.id", ondelete="CASCADE"), nullable=True, index=True)

    title = Column(String(180), nullable=False)
    message = Column(Text, nullable=False)
    category = Column(String(50), nullable=False, default="info")  # submission, status, document, deadline, info
    link_url = Column(String(200), nullable=True)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    student = relationship("Student", back_populates="notifications")
    admin = relationship("Administrator", back_populates="notifications")


class AdminActionLog(Base):
    __tablename__ = "admin_action_logs"

    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(Integer, ForeignKey("administrators.id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(100), nullable=False)
    target_type = Column(String(60), nullable=False)  # application, document, scholarship
    target_id = Column(Integer, nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    admin = relationship("Administrator", back_populates="action_logs")
