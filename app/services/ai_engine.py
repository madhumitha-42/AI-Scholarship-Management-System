import json
import logging
import urllib.error
import urllib.request
from typing import Any, Optional

from app.config import settings
from app.models import Application, Scholarship, Student

logger = logging.getLogger(__name__)

AUTHORITY_DISCLAIMER = (
    "Advisory Guidance Only: These recommendations and responses are generated to help you "
    "explore potentially relevant schemes. Final eligibility verification, selection, and "
    "disbursement decisions rest solely with the Ministry of Tribal Affairs, State/UT Nodal "
    "Departments, and official scheme authorities."
)


def _call_gemini(prompt: str, system_instruction: str) -> Optional[str]:
    """Call Gemini REST API via stdlib urllib. Returns None on missing key or error."""
    if not settings.GEMINI_API_KEY:
        return None
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.25,
            "maxOutputTokens": 700,
        },
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        candidates = body.get("candidates", [])
        if not candidates:
            return None
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()
        return text or None
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
        logger.warning("Gemini API unavailable (%s); using verified local fallback.", exc.__class__.__name__)
        return None


def _parse_json_list(raw: Optional[str]) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return [str(x) for x in parsed] if isinstance(parsed, list) else []
    except ValueError:
        return []


def _normalize_level(level: Optional[str]) -> str:
    return (level or "").strip().lower()


def _level_matches(student_level: str, allowed_levels: list[str]) -> bool:
    if not student_level:
        return False
    norm = _normalize_level(student_level)
    allowed_norm = [lvl.lower() for lvl in allowed_levels]
    if norm in allowed_norm:
        return True
    # Helpful mapping for common phrasings
    aliases = {
        "class 9": "class ix",
        "class 10": "class x",
        "class 11": "class xi",
        "class 12": "class xii",
        "bachelor": "undergraduate",
        "b.tech": "undergraduate",
        "b.sc": "undergraduate",
        "b.a": "undergraduate",
        "master": "postgraduate",
        "m.tech": "postgraduate",
        "m.sc": "postgraduate",
        "phd": "ph.d.",
        "mphil": "m.phil.",
    }
    mapped = aliases.get(norm, norm)
    return mapped in allowed_norm


def evaluate_recommendations(
    student_profile: dict[str, Any],
    scholarships: list[Scholarship],
) -> dict[str, Any]:
    """
    Compare student profile against scholarship criteria transparently.
    Returns ranked recommendations with reasons, missing profile info,
    eligibility gaps, required documents, and optional Gemini summary.
    """
    education_level = (student_profile.get("education_level") or "").strip()
    annual_income = student_profile.get("annual_family_income")
    percentage = student_profile.get("academic_percentage")
    is_st = student_profile.get("is_st_category")
    institution_type = (student_profile.get("institution_type") or "").strip()
    is_pvtg = bool(student_profile.get("is_pvtg"))

    global_missing_profile: list[str] = []
    if not education_level:
        global_missing_profile.append("Current education level")
    if annual_income is None:
        global_missing_profile.append("Annual family income (INR)")
    if percentage is None:
        global_missing_profile.append("Previous academic performance (%)")
    if is_st is None:
        global_missing_profile.append("ST category confirmation")

    recommendations: list[dict[str, Any]] = []

    for scheme in scholarships:
        if not scheme.is_active:
            continue

        allowed_levels = _parse_json_list(scheme.education_levels_json)
        required_docs = _parse_json_list(scheme.required_documents_json)

        score = 0
        reasons: list[str] = []
        missing_info: list[str] = []
        gaps: list[str] = []

        # 1. ST Category Check (max 30 points)
        if scheme.requires_st_category:
            if is_st is True:
                score += 30
                reasons.append("Belongs to Scheduled Tribe (ST) category, matching scheme requirement.")
            elif is_st is False:
                gaps.append("Scheme is exclusively designated for Scheduled Tribe (ST) students.")
            else:
                missing_info.append("Confirm Scheduled Tribe (ST) category eligibility.")

        # 2. Education Level Check (max 35 points)
        if not education_level:
            missing_info.append(
                f"Provide your current education level (Scheme covers: {', '.join(allowed_levels)})."
            )
        elif _level_matches(education_level, allowed_levels):
            score += 35
            reasons.append(f"Your education level ({education_level}) aligns with eligible stages ({', '.join(allowed_levels)}).")
        else:
            gaps.append(
                f"Your education level ({education_level}) does not match scheme levels ({', '.join(allowed_levels)})."
            )

        # 3. Family Income Limit Check (max 20 points)
        if scheme.income_limit_inr is not None:
            if annual_income is None:
                missing_info.append(
                    f"Provide annual family income to check against the Rs. {scheme.income_limit_inr:,} ceiling."
                )
            elif int(annual_income) <= scheme.income_limit_inr:
                score += 20
                reasons.append(
                    f"Reported annual family income (Rs. {int(annual_income):,}) is within the scheme limit (Rs. {scheme.income_limit_inr:,})."
                )
            else:
                gaps.append(
                    f"Reported annual family income (Rs. {int(annual_income):,}) exceeds the Rs. {scheme.income_limit_inr:,} ceiling."
                )
        else:
            score += 15
            reasons.append("No fixed income ceiling specified in core overview; selection follows notified MoTA guidelines.")

        # 4. Academic Performance / Merit Check (max 15 points)
        if scheme.min_percentage is not None:
            if percentage is None:
                missing_info.append(
                    f"Provide previous academic percentage (reference minimum: {scheme.min_percentage}%)."
                )
            elif float(percentage) >= scheme.min_percentage:
                score += 15
                reasons.append(
                    f"Academic performance ({percentage}%) meets the reference threshold ({scheme.min_percentage}%)."
                )
            else:
                gaps.append(
                    f"Academic performance ({percentage}%) is below the reference threshold ({scheme.min_percentage}%)."
                )
        else:
            if percentage is not None:
                score += 10
                reasons.append(f"Academic score ({percentage}%) recorded for merit/verification review.")
            else:
                missing_info.append("Add previous academic score (%) to strengthen readiness review.")

        # 5. Scheme-specific highlights (Top Class / Overseas / PVTG)
        if scheme.code == "MOTA-TOP-CLASS":
            if "premier" in institution_type.lower() or "iit" in institution_type.lower() or "nit" in institution_type.lower():
                score = min(100, score + 5)
                reasons.append("Institution type indicates a Premier/Top Class institute; verify inclusion on MoTA's notified list.")
            else:
                missing_info.append("Confirm whether your institution is on MoTA's notified Top Class Institutes list.")

        if scheme.code == "MOTA-NOS-OVERSEAS":
            if "foreign" in institution_type.lower():
                score = min(100, score + 5)
                reasons.append("Foreign university study aligns with National Overseas Scholarship scope.")
            else:
                missing_info.append("Requires admission/offer at a qualifying ranked foreign university.")
            if is_pvtg:
                reasons.append("PVTG reservation/earmarked preference noted under National Overseas Scholarship.")

        score = max(0, min(100, score))

        if gaps:
            suitability = "Unlikely / Criteria Gap" if score < 55 else "Partial Match — Review Gaps"
        elif score >= 75 and not missing_info:
            suitability = "Strong Potential Match"
        elif score >= 55:
            suitability = "Potential Match — Complete Missing Info"
        else:
            suitability = "Low Match / Needs Profile Details"

        explanation_parts = []
        if reasons:
            explanation_parts.append("Strengths: " + " ".join(reasons))
        if missing_info:
            explanation_parts.append("Missing Info: " + " ".join(missing_info))
        if gaps:
            explanation_parts.append("Potential Gaps: " + " ".join(gaps))

        recommendations.append(
            {
                "scholarship_id": scheme.id,
                "code": scheme.code,
                "title": scheme.title,
                "short_name": scheme.short_name,
                "category": scheme.category,
                "scheme_type": scheme.scheme_type,
                "match_score": score,
                "suitability_label": suitability,
                "is_verified_official": scheme.is_verified_official,
                "is_demo_data": scheme.is_demo_data,
                "reasons": reasons,
                "missing_info": missing_info,
                "eligibility_gaps": gaps,
                "required_documents": required_docs,
                "explanation": " ".join(explanation_parts),
                "official_portal_url": scheme.official_portal_url,
                "deadline_date": scheme.deadline_date,
            }
        )

    # Sort verified matches first on ties, highest score at top
    recommendations.sort(key=lambda r: (r["match_score"], not r["is_demo_data"]), reverse=True)

    # Optional Gemini AI personalized advisory overview
    engine_mode = "verified_rule_engine_fallback"
    ai_summary = None
    if settings.GEMINI_API_KEY:
        top_three = [
            {
                "title": r["title"],
                "match_score": r["match_score"],
                "suitability": r["suitability_label"],
                "reasons": r["reasons"],
                "missing_info": r["missing_info"],
                "gaps": r["eligibility_gaps"],
                "is_demo_data": r["is_demo_data"],
            }
            for r in recommendations[:4]
        ]
        sys_prompt = (
            "You are an advisory assistant for the Ministry of Tribal Affairs ST Scholarship Portal. "
            "Summarize the top scholarship matches strictly from the structured evaluation JSON provided. "
            "Never invent eligibility rules, amounts, or deadlines. Explicitly note which items are demo data "
            "and remind the student that official scheme authorities determine final eligibility."
        )
        user_prompt = (
            f"Student profile summary: education={education_level or 'unspecified'}, "
            f"income_inr={annual_income}, percentage={percentage}, is_st={is_st}.\n"
            f"Evaluated schemes: {json.dumps(top_three)}"
        )
        gemini_text = _call_gemini(user_prompt, sys_prompt)
        if gemini_text:
            ai_summary = gemini_text
            engine_mode = "gemini"

    if not ai_summary:
        strong = [r for r in recommendations if r["match_score"] >= 70 and not r["eligibility_gaps"]]
        if strong:
            names = ", ".join(r["short_name"] for r in strong[:3])
            ai_summary = (
                f"Based on your profile, your strongest potential scheme matches are: {names}. "
                "Review the required documents below and complete any missing profile details before submitting."
            )
        else:
            ai_summary = (
                "Complete your education level, annual family income, and previous academic percentage "
                "to unlock more accurate Ministry of Tribal Affairs scheme matching."
            )

    return {
        "engine_mode": engine_mode,
        "ai_summary": ai_summary,
        "global_missing_profile": global_missing_profile,
        "disclaimer": AUTHORITY_DISCLAIMER,
        "recommendations": recommendations,
    }


def answer_chatbot_question(
    question: str,
    scholarships: list[Scholarship],
    student: Optional[Student] = None,
    student_applications: Optional[list[Application]] = None,
) -> dict[str, Any]:
    """
    Answer scholarship questions strictly grounded in verified DB scheme knowledge
    and optional logged-in student context. Uses Gemini when configured, else
    deterministic retrieval-augmented local fallback.
    """
    clean_q = (question or "").strip()
    if not clean_q:
        return {
            "answer": "Please ask a question about ST scholarships, eligibility, required documents, application steps, or your application status.",
            "engine_mode": "verified_knowledge_fallback",
            "referenced_schemes": [],
            "disclaimer": AUTHORITY_DISCLAIMER,
        }

    verified_schemes = [s for s in scholarships if s.is_active]
    scheme_context = []
    for s in verified_schemes:
        scheme_context.append(
            {
                "code": s.code,
                "title": s.title,
                "category": s.category,
                "verified_official": s.is_verified_official,
                "is_demo_data": s.is_demo_data,
                "education_levels": _parse_json_list(s.education_levels_json),
                "income_limit_inr": s.income_limit_inr,
                "eligibility": s.eligibility_summary,
                "benefits": s.benefits_summary,
                "required_documents": _parse_json_list(s.required_documents_json),
                "procedure": s.application_procedure,
                "official_portal_url": s.official_portal_url,
                "deadline_note": s.deadline_note,
                "source": s.source_reference,
            }
        )

    app_context = []
    if student_applications:
        for a in student_applications:
            app_context.append(
                {
                    "reference_number": a.reference_number,
                    "scheme": a.scholarship.short_name if a.scholarship else str(a.scholarship_id),
                    "status": a.status,
                    "remarks": a.remarks,
                }
            )

    if settings.GEMINI_API_KEY:
        sys_prompt = (
            "You are the AI Scholarship Assistant for the Ministry of Tribal Affairs (MoTA) "
            "ST Scholarship & Fellowship Portal. Answer ONLY using the verified scheme records and "
            "student application context provided below. Do NOT fabricate official deadlines, financial "
            "amounts, or eligibility rules. Clearly label demonstration data if referenced, and always "
            "remind students that official scheme authorities determine final eligibility."
        )
        prompt = (
            f"Verified Scheme Knowledge Base:\n{json.dumps(scheme_context)}\n\n"
            f"Logged-in Student Applications:\n{json.dumps(app_context)}\n\n"
            f"User Question: {clean_q}"
        )
        gemini_reply = _call_gemini(prompt, sys_prompt)
        if gemini_reply:
            return {
                "answer": gemini_reply,
                "engine_mode": "gemini",
                "referenced_schemes": [s.short_name for s in verified_schemes if s.is_verified_official],
                "disclaimer": AUTHORITY_DISCLAIMER,
            }

    # Deterministic grounded fallback
    q_lower = clean_q.lower()
    matched_schemes: list[Scholarship] = []
    keyword_map = {
        "MOTA-PRE-MATRIC": ["pre-matric", "pre matric", "class 9", "class 10", "class ix", "class x", "school"],
        "MOTA-POST-MATRIC": ["post-matric", "post matric", "class 11", "class 12", "undergraduate", "college", "b.tech", "degree", "tuition"],
        "MOTA-NFST": ["fellowship", "nfst", "phd", "ph.d", "mphil", "m.phil", "research", "jrf", "srf"],
        "MOTA-TOP-CLASS": ["top class", "iit", "iim", "nit", "aiims", "premier", "excellence"],
        "MOTA-NOS-OVERSEAS": ["overseas", "abroad", "foreign", "nos", "qs", "international", "pvtg"],
    }

    for scheme in verified_schemes:
        kws = keyword_map.get(scheme.code, [])
        if any(k in q_lower for k in kws) or scheme.short_name.lower() in q_lower:
            matched_schemes.append(scheme)

    # Application status query
    if any(k in q_lower for k in ["status", "track", "application", "approved", "rejected", "pending", "under review"]):
        if app_context:
            lines = ["Here is the current status of your applications on this portal:"]
            for a in app_context:
                remark_part = f" — Remarks: {a['remarks']}" if a["remarks"] else ""
                lines.append(f"- **{a['reference_number']}** ({a['scheme']}): **{a['status']}**{remark_part}")
            lines.append(
                "\nStatus Meanings: **Draft** (not yet submitted), **Submitted** (awaiting review), "
                "**Under Review** (being verified by officials), **Documents Required** (please upload requested files), "
                "**Approved** / **Rejected** (reviewed by portal admin)."
            )
            return {
                "answer": "\n".join(lines),
                "engine_mode": "verified_knowledge_fallback",
                "referenced_schemes": [a["scheme"] for a in app_context],
                "disclaimer": AUTHORITY_DISCLAIMER,
            }
        else:
            return {
                "answer": (
                    "Application Status Guide:\n"
                    "- **Draft**: Saved locally; complete details and documents before submitting.\n"
                    "- **Submitted**: Received with a unique reference number.\n"
                    "- **Under Review**: Officials are verifying academic & eligibility documents.\n"
                    "- **Documents Required**: Check remarks and upload missing/corrected PDF or image files.\n"
                    "- **Approved / Rejected**: Decision recorded with remarks.\n\n"
                    "Sign in as a student and visit **Application Tracking** to view your live status."
                ),
                "engine_mode": "verified_knowledge_fallback",
                "referenced_schemes": [],
                "disclaimer": AUTHORITY_DISCLAIMER,
            }

    if not matched_schemes:
        matched_schemes = [s for s in verified_schemes if s.is_verified_official]

    asking_docs = any(k in q_lower for k in ["document", "certificate", "upload", "pdf", "caste", "income", "aadhaar"])
    asking_steps = any(k in q_lower for k in ["apply", "procedure", "how to", "step", "portal", "nsp", "register"])
    asking_income = any(k in q_lower for k in ["income", "limit", "lakh", "salary", "eligibility", "eligible", "criteria"])

    lines: list[str] = []
    if len(matched_schemes) == 5 and not any([asking_docs, asking_steps, asking_income]):
        lines.append("Here are the **verified Ministry of Tribal Affairs (MoTA)** scholarship & fellowship schemes available:")
        for s in matched_schemes:
            inc = f"Income ceiling: Rs. {s.income_limit_inr:,}/year" if s.income_limit_inr else "Per MoTA merit/scheme norms"
            lines.append(f"- **{s.title}** (`{s.category}`) — {inc}. Source: {s.source_reference}")
        lines.append("\nAsk me about a specific scheme (e.g., *Post-Matric*, *Top Class*, *NFST Fellowship*, or *National Overseas*), required documents, or eligibility criteria!")
    else:
        for s in matched_schemes[:3]:
            docs = _parse_json_list(s.required_documents_json)
            lines.append(f"### {s.title}")
            lines.append(f"- **Category & Type:** {s.category} ({s.scheme_type})")
            lines.append(f"- **Eligibility:** {s.eligibility_summary}")
            if asking_docs or len(matched_schemes) <= 2:
                lines.append(f"- **Required Documents:** {', '.join(docs)}")
            if asking_steps or len(matched_schemes) <= 2:
                lines.append(f"- **How to Apply:** {s.application_procedure}")
            if s.official_portal_url:
                lines.append(f"- **Official Portal:** {s.official_portal_url}")
            lines.append(f"- **Deadline Note:** {s.deadline_note}")

    return {
        "answer": "\n".join(lines),
        "engine_mode": "verified_knowledge_fallback",
        "referenced_schemes": [s.short_name for s in matched_schemes],
        "disclaimer": AUTHORITY_DISCLAIMER,
    }
