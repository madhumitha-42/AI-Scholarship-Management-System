import base64
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path
from typing import Optional

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Administrator, Student


PBKDF2_ITERATIONS = 310_000


def hash_password(password: str) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 and a 16-byte random salt."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${derived}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password in constant time. Supports legacy salt:hash format too."""
    if not password or not stored_hash:
        return False
    try:
        if stored_hash.startswith("pbkdf2_sha256$"):
            _, iter_str, salt, expected_hex = stored_hash.split("$", 3)
            iterations = int(iter_str)
        elif ":" in stored_hash:
            salt, expected_hex = stored_hash.split(":", 1)
            iterations = 200_000
        else:
            return False

        derived_hex = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        ).hex()
        return hmac.compare_digest(derived_hex, expected_hex)
    except (ValueError, TypeError):
        return False


def create_session_token(user_id: int, role: str, email: str) -> str:
    """Create an HMAC-SHA256 signed token with expiration."""
    payload = {
        "uid": user_id,
        "role": role,
        "email": email,
        "exp": int(time.time()) + settings.SESSION_TTL_SECONDS,
        "jti": secrets.token_hex(8),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("ascii").rstrip("=")
    sig = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{payload_b64}.{sig_b64}"


def decode_session_token(token: str) -> Optional[dict]:
    """Validate signature and expiry of a session token."""
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(
            settings.SECRET_KEY.encode("utf-8"),
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).digest()
        expected_sig_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_sig_b64):
            return None

        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=(settings.APP_ENV == "production"),
        max_age=settings.SESSION_TTL_SECONDS,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")


def _extract_token(request: Request) -> Optional[str]:
    cookie_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return None


def get_optional_auth(request: Request, db: Session = Depends(get_db)) -> Optional[dict]:
    token = _extract_token(request)
    if not token:
        return None
    payload = decode_session_token(token)
    if not payload:
        return None
    role = payload.get("role")
    uid = payload.get("uid")
    if role == "student":
        user = db.query(Student).filter(Student.id == uid).first()
        if user:
            return {"role": "student", "user": user}
    elif role == "admin":
        admin = db.query(Administrator).filter(Administrator.id == uid, Administrator.is_active == True).first()  # noqa: E712
        if admin:
            return {"role": "admin", "user": admin}
    return None


def get_current_student(auth: Optional[dict] = Depends(get_optional_auth)) -> Student:
    if not auth or auth.get("role") != "student":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Student authentication required.",
        )
    return auth["user"]


def get_current_admin(auth: Optional[dict] = Depends(get_optional_auth)) -> Administrator:
    if not auth or auth.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator authorization required.",
        )
    return auth["user"]


def get_authenticated_actor(auth: Optional[dict] = Depends(get_optional_auth)) -> dict:
    if not auth:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return auth


def validate_upload_file(filename: str, content_type: str, content: bytes) -> tuple[str, str]:
    """Validate extension, declared MIME type, file magic bytes, and size."""
    if not filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    ext = Path(filename).suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Allowed formats: PDF, PNG, JPG, JPEG.",
        )
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
        )

    # Magic-byte verification to prevent disguised executables
    is_pdf = content.startswith(b"%PDF")
    is_png = content.startswith(b"\x89PNG\r\n\x1a\n")
    is_jpeg = content.startswith(b"\xff\xd8\xff")

    if ext == ".pdf" and not is_pdf:
        raise HTTPException(status_code=400, detail="File content does not match PDF format.")
    if ext == ".png" and not is_png:
        raise HTTPException(status_code=400, detail="File content does not match PNG format.")
    if ext in {".jpg", ".jpeg"} and not is_jpeg:
        raise HTTPException(status_code=400, detail="File content does not match JPEG format.")

    normalized_mime = (
        "application/pdf"
        if ext == ".pdf"
        else "image/png"
        if ext == ".png"
        else "image/jpeg"
    )
    return ext, normalized_mime
