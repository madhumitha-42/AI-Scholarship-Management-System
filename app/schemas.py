from typing import Optional
from pydantic import BaseModel, Field, field_validator


def _clean_email(v: str) -> str:
    cleaned = v.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
        raise ValueError("Please enter a valid email address.")
    return cleaned


class StudentRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=8, max_length=128)
    education_level: str = Field(default="Undergraduate", min_length=2, max_length=80)
    state: Optional[str] = Field(default=None, max_length=100)
    contact_number: Optional[str] = Field(default=None, max_length=20)
    is_st_category: bool = True

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _clean_email(v)


class LegacyStudentRegisterRequest(BaseModel):
    """Backward-compatible schema matching initial starter main.py."""
    name: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=8, max_length=128)
    education: str = Field(..., min_length=2, max_length=80)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _clean_email(v)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _clean_email(v)


class StudentProfileUpdate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    contact_number: Optional[str] = Field(default=None, max_length=20)
    state: Optional[str] = Field(default=None, max_length=100)
    district: Optional[str] = Field(default=None, max_length=100)
    education_level: str = Field(..., min_length=2, max_length=80)
    institution: Optional[str] = Field(default=None, max_length=200)
    institution_type: Optional[str] = Field(default=None, max_length=100)
    course: Optional[str] = Field(default=None, max_length=150)
    academic_year: Optional[str] = Field(default=None, max_length=40)
    academic_percentage: Optional[float] = Field(default=None, ge=0, le=100)
    annual_family_income: Optional[int] = Field(default=None, ge=0, le=100000000)
    is_st_category: bool = True
    is_pvtg: bool = False
    gender: Optional[str] = Field(default=None, max_length=30)
    hosteller_status: Optional[str] = Field(default=None, max_length=30)
    disability_status: bool = False


class RecommendationInput(BaseModel):
    education_level: Optional[str] = None
    annual_family_income: Optional[int] = Field(default=None, ge=0)
    academic_percentage: Optional[float] = Field(default=None, ge=0, le=100)
    is_st_category: Optional[bool] = None
    institution_type: Optional[str] = None
    is_pvtg: bool = False


class ApplicationCreateRequest(BaseModel):
    scholarship_id: int
    academic_year_applying: str = Field(..., min_length=4, max_length=40)
    institution_name: str = Field(..., min_length=2, max_length=200)
    course_name: str = Field(..., min_length=2, max_length=150)
    previous_percentage: Optional[float] = Field(default=None, ge=0, le=100)
    annual_family_income: Optional[int] = Field(default=None, ge=0)
    statement_of_purpose: Optional[str] = Field(default=None, max_length=2000)
    bank_account_last4: Optional[str] = Field(default=None, max_length=4)
    declaration_accepted: bool = False
    submit_now: bool = False

    @field_validator("bank_account_last4")
    @classmethod
    def validate_last4(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        cleaned = v.strip()
        if not cleaned.isdigit() or len(cleaned) != 4:
            raise ValueError("Please enter only the last 4 digits of your bank account.")
        return cleaned


class ApplicationDecisionRequest(BaseModel):
    status: str = Field(..., pattern="^(Under Review|Documents Required|Approved|Rejected)$")
    remarks: str = Field(..., min_length=3, max_length=1000)
    admin_internal_notes: Optional[str] = Field(default=None, max_length=1000)


class DocumentVerificationRequest(BaseModel):
    verification_status: str = Field(..., pattern="^(Pending|Verified|Rejected|Reupload Required)$")
    reviewer_remarks: Optional[str] = Field(default=None, max_length=500)


class ScholarshipUpsertRequest(BaseModel):
    code: str = Field(..., min_length=3, max_length=60)
    title: str = Field(..., min_length=4, max_length=250)
    short_name: str = Field(..., min_length=3, max_length=100)
    category: str = Field(..., min_length=2, max_length=80)
    scheme_type: str = Field(..., min_length=2, max_length=80)
    provider: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=10)
    education_levels: list[str] = Field(default_factory=list)
    income_limit_inr: Optional[int] = Field(default=None, ge=0)
    min_percentage: Optional[float] = Field(default=None, ge=0, le=100)
    requires_st_category: bool = True
    eligibility_summary: str = Field(..., min_length=5)
    benefits_summary: str = Field(..., min_length=5)
    required_documents: list[str] = Field(default_factory=list)
    application_procedure: str = Field(..., min_length=5)
    official_portal_url: Optional[str] = Field(default="", max_length=300)
    deadline_date: Optional[str] = Field(default="", max_length=40)
    deadline_note: Optional[str] = Field(default="", max_length=250)
    is_verified_official: bool = False
    is_demo_data: bool = True
    source_reference: Optional[str] = Field(default="Administrator Entry", max_length=250)
    is_active: bool = True


class ChatbotAskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
