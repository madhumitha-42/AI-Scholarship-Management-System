import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(env_path: Path) -> None:
    """Lightweight .env loader with zero external dependencies."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE_DIR / ".env")


def _get_or_create_dev_secret() -> str:
    env_secret = os.environ.get("SECRET_KEY", "").strip()
    if env_secret and env_secret != "change-this-to-a-long-random-secret-key-in-production":
        return env_secret
    secret_file = BASE_DIR / ".dev_secret"
    if secret_file.exists():
        stored = secret_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = secrets.token_urlsafe(48)
    try:
        secret_file.write_text(generated, encoding="utf-8")
    except OSError:
        pass
    return generated


class Settings:
    APP_ENV: str = os.environ.get("APP_ENV", "development")
    APP_NAME: str = os.environ.get(
        "APP_NAME", "AI-Enabled ST Scholarship & Fellowship Portal"
    )
    SECRET_KEY: str = _get_or_create_dev_secret()
    DATABASE_URL: str = os.environ.get("DATABASE_URL", "sqlite:///./scholarship.db")
    UPLOAD_DIR: Path = (BASE_DIR / os.environ.get("UPLOAD_DIR", "./uploads")).resolve()
    MAX_UPLOAD_MB: int = int(os.environ.get("MAX_UPLOAD_MB", "5"))
    MAX_UPLOAD_BYTES: int = MAX_UPLOAD_MB * 1024 * 1024
    ALLOWED_EXTENSIONS: set[str] = {".pdf", ".png", ".jpg", ".jpeg"}
    ALLOWED_MIME_TYPES: set[str] = {
        "application/pdf",
        "image/png",
        "image/jpeg",
    }
    SESSION_COOKIE_NAME: str = "tribal_portal_session"
    SESSION_TTL_SECONDS: int = 60 * 60 * 12  # 12 hours

    GEMINI_API_KEY: str = os.environ.get("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL: str = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash").strip()

    DEMO_ADMIN_EMAIL: str = os.environ.get("DEMO_ADMIN_EMAIL", "").strip()
    DEMO_ADMIN_PASSWORD: str = os.environ.get("DEMO_ADMIN_PASSWORD", "").strip()
    DEMO_ADMIN_NAME: str = os.environ.get(
        "DEMO_ADMIN_NAME", "MoTA Portal Administrator (Test)"
    ).strip()

    DEMO_STUDENT_EMAIL: str = os.environ.get("DEMO_STUDENT_EMAIL", "").strip()
    DEMO_STUDENT_PASSWORD: str = os.environ.get("DEMO_STUDENT_PASSWORD", "").strip()


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
