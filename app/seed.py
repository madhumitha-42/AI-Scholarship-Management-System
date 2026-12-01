import json
import logging
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Administrator, Notification, Scholarship, Student
from app.security import hash_password

logger = logging.getLogger(__name__)


VERIFIED_MOTA_SCHEMES = [
    {
        "code": "MOTA-PRE-MATRIC",
        "title": "Pre-Matric Scholarship Scheme for ST Students (Classes IX & X)",
        "short_name": "Pre-Matric ST Scholarship",
        "category": "Pre-Matric",
        "scheme_type": "Centrally Sponsored Scheme",
        "provider": "Ministry of Tribal Affairs, Government of India (via State/UT & NSP)",
        "description": (
            "Centrally sponsored scheme designed to support parents of Scheduled Tribe (ST) "
            "children studying in Classes IX and X so that the incidence of drop-out, especially "
            "during the transition from elementary to secondary stage, is minimized."
        ),
        "education_levels": ["Class IX", "Class X"],
        "income_limit_inr": 250000,
        "min_percentage": None,
        "requires_st_category": True,
        "eligibility_summary": (
            "Student must belong to a Scheduled Tribe (ST), study full-time in Class IX or X "
            "in a government or recognized school, and have total annual parental/guardian income "
            "from all sources not exceeding Rs. 2.50 lakh."
        ),
        "benefits_summary": (
            "Provides monthly scholarship allowance (distinct rates for day scholars and hostellers) "
            "plus annual ad-hoc book/incidental grant and additional allowance for students with disabilities, "
            "disbursed via Direct Benefit Transfer (DBT) as per official scheme norms."
        ),
        "required_documents": [
            "Scheduled Tribe (ST) Caste Certificate",
            "Parental/Guardian Annual Income Certificate",
            "Previous Class Marksheet / Promotion Certificate",
            "Bonafide Student Certificate / School Enrollment Proof",
            "Aadhaar-linked Bank Account Details",
        ],
        "application_procedure": (
            "Apply online through the National Scholarship Portal (scholarships.gov.in) or the "
            "respective State/UT Tribal Welfare Scholarship Portal, upload required certificates, "
            "complete school/institute verification, and track DBT disbursement."
        ),
        "official_portal_url": "https://scholarships.gov.in/",
        "deadline_date": "Demo Cycle: Check NSP / State Portal",
        "deadline_note": (
            "Official application windows are notified annually on scholarships.gov.in and State/UT portals. "
            "Portal submission here is for demonstration and readiness tracking."
        ),
        "is_verified_official": True,
        "is_demo_data": False,
        "source_reference": "Ministry of Tribal Affairs (tribal.nic.in / dbttribal.gov.in)",
    },
    {
        "code": "MOTA-POST-MATRIC",
        "title": "Post-Matric Scholarship Scheme for ST Students (Class XI to Post-Doctoral)",
        "short_name": "Post-Matric ST Scholarship",
        "category": "Post-Matric",
        "scheme_type": "Centrally Sponsored Scheme",
        "provider": "Ministry of Tribal Affairs, Government of India (via State/UT & NSP)",
        "description": (
            "Flagship Centrally Sponsored Scheme providing financial assistance to Scheduled Tribe "
            "students pursuing post-matriculation or post-secondary education from Class XI onwards, "
            "covering undergraduate, postgraduate, professional, technical, and research courses."
        ),
        "education_levels": [
            "Class XI",
            "Class XII",
            "Diploma",
            "Undergraduate",
            "Postgraduate",
            "M.Phil.",
            "Ph.D.",
            "Post-Doctoral",
        ],
        "income_limit_inr": 250000,
        "min_percentage": None,
        "requires_st_category": True,
        "eligibility_summary": (
            "Must belong to a Scheduled Tribe (ST), have passed matriculation/higher secondary or "
            "equivalent exam, be enrolled in a recognized post-matric course in India, and have "
            "parental/guardian annual income from all sources not exceeding Rs. 2.50 lakh."
        ),
        "benefits_summary": (
            "Covers reimbursement of compulsory non-refundable tuition/course fees charged by recognized "
            "institutions plus monthly maintenance allowance (varying by course group and hosteller/day-scholar status) "
            "and disability allowances via DBT as per official MoTA norms."
        ),
        "required_documents": [
            "Scheduled Tribe (ST) Caste Certificate",
            "Parental/Guardian Annual Income Certificate",
            "Previous Qualifying Examination Marksheet",
            "Current Year Fee Receipt / Fee Structure",
            "Bonafide / Admission Confirmation Certificate",
            "Aadhaar-linked Bank Account Details",
        ],
        "application_procedure": (
            "Register and submit application on the State/UT Scholarship Portal or National Scholarship Portal "
            "(NSP), obtain institute nodal verification, followed by District/State Tribal Welfare verification."
        ),
        "official_portal_url": "https://scholarships.gov.in/",
        "deadline_date": "Demo Cycle: Check NSP / State Portal",
        "deadline_note": (
            "Official deadlines vary by State/UT and NSP notification. Verify exact closing dates on "
            "scholarships.gov.in or your State Tribal Welfare Portal."
        ),
        "is_verified_official": True,
        "is_demo_data": False,
        "source_reference": "Ministry of Tribal Affairs (tribal.nic.in / umang.gov.in)",
    },
    {
        "code": "MOTA-NFST",
        "title": "National Fellowship Scheme for Higher Education of ST Students (NFST)",
        "short_name": "National Fellowship (NFST)",
        "category": "Fellowship",
        "scheme_type": "Central Sector Scheme",
        "provider": "Ministry of Tribal Affairs, Government of India",
        "description": (
            "Central Sector Scheme offering fellowships to meritorious Scheduled Tribe students "
            "to pursue full-time M.Phil. and Ph.D. research degrees in Indian universities and "
            "recognized research institutions."
        ),
        "education_levels": ["M.Phil.", "Ph.D."],
        "income_limit_inr": None,
        "min_percentage": None,
        "requires_st_category": True,
        "eligibility_summary": (
            "Must belong to the Scheduled Tribe (ST) category, have passed a Post-Graduate (Master's) "
            "degree from a recognized university/institution, and pursue regular full-time M.Phil. or Ph.D. "
            "in an eligible university/institution. Selection is strictly merit-based per MoTA guidelines."
        ),
        "benefits_summary": (
            "Provides Junior Research Fellowship (JRF) and Senior Research Fellowship (SRF) monthly fellowship "
            "stipends, annual contingency grant, and HRA/escort assistance as notified by MoTA/UGC norms."
        ),
        "required_documents": [
            "Scheduled Tribe (ST) Caste Certificate",
            "Post-Graduation (Master's) Degree & Final Marksheet",
            "Ph.D. / M.Phil. Admission or Registration Letter",
            "University / Research Supervisor Bonafide Certificate",
            "Aadhaar-linked Bank Account Details",
        ],
        "application_procedure": (
            "Apply online when MoTA invites applications on the Ministry's Fellowship Portal "
            "(fellowship.tribal.gov.in / tribal.nic.in), upload academic credentials, and complete university verification."
        ),
        "official_portal_url": "https://tribal.nic.in/",
        "deadline_date": "Demo Cycle: Per MoTA Fellowship Notice",
        "deadline_note": (
            "Fellowship slots and annual application schedules are published by the Ministry of Tribal Affairs "
            "on tribal.nic.in."
        ),
        "is_verified_official": True,
        "is_demo_data": False,
        "source_reference": "Ministry of Tribal Affairs (tribal.nic.in / tribal.gov.in)",
    },
    {
        "code": "MOTA-TOP-CLASS",
        "title": "National Scholarship Scheme (Top Class Education) for ST Students",
        "short_name": "Top Class ST Scholarship",
        "category": "Top Class",
        "scheme_type": "Central Sector Scheme",
        "provider": "Ministry of Tribal Affairs, Government of India",
        "description": (
            "Central Sector Scheme encouraging meritorious ST students to pursue full-time graduate "
            "and post-graduate courses in notified premier Institutes of Excellence across India "
            "(such as IITs, IIMs, AIIMS, NITs, and other notified central/premier institutions)."
        ),
        "education_levels": ["Undergraduate", "Postgraduate", "Diploma"],
        "income_limit_inr": 600000,
        "min_percentage": None,
        "requires_st_category": True,
        "eligibility_summary": (
            "ST students who have secured merit-based admission to full-time degree/diploma/PG courses "
            "in one of the MoTA-notified Top Class Institutes of Excellence. Verify current family income ceiling "
            "and notified institute list in the latest official MoTA/NSP guidelines."
        ),
        "benefits_summary": (
            "Central Sector funding covering full tuition fees/non-refundable charges (subject to notified caps for private institutes), "
            "living expenses allowance, books/stationery grant, and one-time computer/laptop assistance as per scheme norms."
        ),
        "required_documents": [
            "Scheduled Tribe (ST) Caste Certificate",
            "Admission Letter from Notified Top Class Institute",
            "Parental/Guardian Income Certificate",
            "Fee Structure Certified by the Institute",
            "Previous Qualifying Exam Marksheets",
            "Aadhaar-linked Bank Account Details",
        ],
        "application_procedure": (
            "Apply on the National Scholarship Portal (scholarships.gov.in) under Central Schemes -> "
            "Ministry of Tribal Affairs, confirm your institution is in the notified list, and complete institute nodal verification."
        ),
        "official_portal_url": "https://scholarships.gov.in/",
        "deadline_date": "Demo Cycle: Check NSP Central Schemes",
        "deadline_note": (
            "Subject to annual NSP notification and notified institute verification by MoTA."
        ),
        "is_verified_official": True,
        "is_demo_data": False,
        "source_reference": "Ministry of Tribal Affairs & National Scholarship Portal (tribal.nic.in / scholarships.gov.in)",
    },
    {
        "code": "MOTA-NOS-OVERSEAS",
        "title": "National Overseas Scholarship (NOS) Scheme for ST Students",
        "short_name": "National Overseas Scholarship (ST)",
        "category": "Overseas",
        "scheme_type": "Central Sector Scheme",
        "provider": "Ministry of Tribal Affairs, Government of India",
        "description": (
            "Central Sector Scheme providing financial assistance to meritorious Scheduled Tribe students "
            "for pursuing Master's, Ph.D., and Post-Doctoral studies at top-ranked foreign universities "
            "(such as institutions within top 1,000 QS World University Rankings) across STEM, Management, "
            "Law, Medicine, Agriculture, Humanities, and Social Sciences."
        ),
        "education_levels": ["Postgraduate", "Ph.D.", "Post-Doctoral"],
        "income_limit_inr": 600000,
        "min_percentage": 55.0,
        "requires_st_category": True,
        "eligibility_summary": (
            "ST candidate (with dedicated reservations for female candidates and Particularly Vulnerable Tribal Groups - PVTGs) "
            "holding qualifying degree for Master's/Ph.D./Post-Doctoral admission at an eligible ranked foreign university. "
            "Annual selection is limited (typically ~20 fresh slots per year). Check exact age, marks, and income rules on overseas.tribal.gov.in."
        ),
        "benefits_summary": (
            "Covers foreign university tuition fees, annual maintenance allowance, visa fees, airfare, "
            "contingency/books allowance, and medical insurance as per notified Ministry norms."
        ),
        "required_documents": [
            "Scheduled Tribe (ST) Caste Certificate (and PVTG Certificate if applicable)",
            "Unconditional Offer/Admission Letter from Ranked Foreign University",
            "Qualifying Degree & Academic Transcripts",
            "Parental/Family Income Certificate",
            "Valid Passport & Visa / Travel Readiness Proof",
        ],
        "application_procedure": (
            "Apply on the dedicated MoTA Overseas Portal (overseas.tribal.gov.in) during the annual cycle, "
            "upload offer letter and academic records, and attend selection committee verification."
        ),
        "official_portal_url": "https://overseas.tribal.gov.in/",
        "deadline_date": "Demo Cycle: Check overseas.tribal.gov.in",
        "deadline_note": (
            "Applications open per annual MoTA advertisement on overseas.tribal.gov.in."
        ),
        "is_verified_official": True,
        "is_demo_data": False,
        "source_reference": "Ministry of Tribal Affairs (overseas.tribal.gov.in / pib.gov.in / ddnews.gov.in)",
    },
    {
        "code": "DEMO-TRIBAL-STEM-2026",
        "title": "[DEMO SCHEME] State-Tribal Digital & STEM Readiness Stipend",
        "short_name": "Tribal STEM Readiness Stipend (Demo)",
        "category": "Demonstration",
        "scheme_type": "Hackathon Demonstration Scheme",
        "provider": "Demo State Tribal Welfare Cell (Illustrative Record)",
        "description": (
            "Clearly marked demonstration scheme created solely to showcase portal search, "
            "AI gap analysis, online application workflow, and administrator review in SIH 2026 testing. "
            "Not an official Government of India notification."
        ),
        "education_levels": ["Diploma", "Undergraduate", "Postgraduate"],
        "income_limit_inr": 350000,
        "min_percentage": 60.0,
        "requires_st_category": True,
        "eligibility_summary": (
            "[DEMONSTRATION DATA ONLY] Illustrative criteria: ST student in Diploma/UG/PG STEM courses, "
            "minimum 60% previous academic score, family income <= Rs. 3.50 lakh."
        ),
        "benefits_summary": (
            "[DEMONSTRATION DATA ONLY] Illustrative Rs. 15,000 one-time digital learning & lab kit stipend "
            "for demonstration of application tracking and document verification."
        ),
        "required_documents": [
            "Scheduled Tribe (ST) Caste Certificate",
            "Previous Semester Marksheet",
            "College Bonafide Certificate",
        ],
        "application_procedure": (
            "Submit directly through this demonstration portal to test end-to-end student application, "
            "document upload, and administrator approval workflows."
        ),
        "official_portal_url": "",
        "deadline_date": "2026-12-31",
        "deadline_note": "Demonstration deadline for SIH 2026 prototype evaluation.",
        "is_verified_official": False,
        "is_demo_data": True,
        "source_reference": "SIH 2026 Prototype Demonstration Dataset (Non-Official)",
    },
]


def seed_database(db: Session) -> None:
    """Idempotently seed verified MoTA schemes and optional env-configured test accounts."""
    for item in VERIFIED_MOTA_SCHEMES:
        existing = db.query(Scholarship).filter(Scholarship.code == item["code"]).first()
        if not existing:
            scheme = Scholarship(
                code=item["code"],
                title=item["title"],
                short_name=item["short_name"],
                category=item["category"],
                scheme_type=item["scheme_type"],
                provider=item["provider"],
                description=item["description"],
                education_levels_json=json.dumps(item["education_levels"]),
                income_limit_inr=item["income_limit_inr"],
                min_percentage=item["min_percentage"],
                requires_st_category=item["requires_st_category"],
                eligibility_summary=item["eligibility_summary"],
                benefits_summary=item["benefits_summary"],
                required_documents_json=json.dumps(item["required_documents"]),
                application_procedure=item["application_procedure"],
                official_portal_url=item["official_portal_url"],
                deadline_date=item["deadline_date"],
                deadline_note=item["deadline_note"],
                is_verified_official=item["is_verified_official"],
                is_demo_data=item["is_demo_data"],
                source_reference=item["source_reference"],
                is_active=True,
            )
            db.add(scheme)

    # Seed locally configured test administrator if env vars are provided
    if settings.DEMO_ADMIN_EMAIL and settings.DEMO_ADMIN_PASSWORD:
        admin = db.query(Administrator).filter(
            Administrator.email == settings.DEMO_ADMIN_EMAIL.lower()
        ).first()
        if not admin:
            admin = Administrator(
                full_name=settings.DEMO_ADMIN_NAME,
                email=settings.DEMO_ADMIN_EMAIL.lower(),
                password_hash=hash_password(settings.DEMO_ADMIN_PASSWORD),
                role="admin",
                department="Ministry of Tribal Affairs — Scholarship Review Cell (Demo)",
                is_active=True,
            )
            db.add(admin)

    # Seed optional demo student (purely synthetic placeholder data)
    if settings.DEMO_STUDENT_EMAIL and settings.DEMO_STUDENT_PASSWORD:
        student = db.query(Student).filter(
            Student.email == settings.DEMO_STUDENT_EMAIL.lower()
        ).first()
        if not student:
            student = Student(
                full_name="Aarav Munda (Demo Student)",
                email=settings.DEMO_STUDENT_EMAIL.lower(),
                password_hash=hash_password(settings.DEMO_STUDENT_PASSWORD),
                contact_number="9000000001",
                state="Jharkhand",
                district="Ranchi",
                education_level="Undergraduate",
                institution="National Institute of Technology (Demo)",
                institution_type="Premier / Top Class Institute (IIT/IIM/NIT/AIIMS)",
                course="B.Tech Computer Science",
                academic_year="2nd Year",
                academic_percentage=82.5,
                annual_family_income=180000,
                is_st_category=True,
                is_pvtg=False,
                gender="Male",
                hosteller_status="Hosteller",
                disability_status=False,
                profile_completed=True,
            )
            db.add(student)
            db.flush()
            db.add(
                Notification(
                    recipient_role="student",
                    student_id=student.id,
                    title="Welcome to the ST Scholarship & Fellowship Portal",
                    message=(
                        "Your profile is active. Visit AI Recommendations to explore suitable "
                        "Ministry of Tribal Affairs schemes and check required documents."
                    ),
                    category="deadline",
                    link_url="/recommendations",
                )
            )

    db.commit()
    logger.info("Database seeding check completed.")
