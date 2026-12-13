"""Environment-based configuration. Nothing secret has a default outside development."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader for local runs. Real environment variables always win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if value.strip():
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


if not os.getenv("VERCEL"):
    _load_dotenv(ROOT / ".env")


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def normalise_db_url(url: str | None) -> str | None:
    """Managed Postgres providers hand out postgres:// URLs; SQLAlchemy+psycopg3 needs a driver name."""
    if not url:
        return None
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


@dataclass(frozen=True)
class Settings:
    # On Vercel, VERCEL_ENV is "production" | "preview" | "development"; APP_ENV overrides it.
    env: str = field(default_factory=lambda: os.getenv("APP_ENV") or os.getenv("VERCEL_ENV") or "development")
    database_url: str | None = field(default_factory=lambda: normalise_db_url(
        os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")))
    secret_key: str = field(default_factory=lambda: os.getenv("SECRET_KEY", ""))
    admin_email: str | None = field(default_factory=lambda: os.getenv("ADMIN_EMAIL"))
    admin_password_hash: str | None = field(default_factory=lambda: os.getenv("ADMIN_PASSWORD_HASH"))
    contact_email: str | None = field(default_factory=lambda: os.getenv("CONTACT_EMAIL") or None)
    # WhatsApp business number in international form, digits only (e.g. 6281234567890). Shown only when set.
    whatsapp_number: str | None = field(default_factory=lambda: (lambda v: v if v.isdigit() and 8 <= len(v) <= 15 else None)(
        "".join(ch for ch in os.getenv("WHATSAPP_NUMBER", "") if ch.isdigit())))
    site_url: str = field(default_factory=lambda: os.getenv("SITE_URL") or (
        "https://" + os.environ["VERCEL_PROJECT_PRODUCTION_URL"] if os.getenv("VERCEL_ENV") == "production" and os.getenv("VERCEL_PROJECT_PRODUCTION_URL")
        else "https://" + os.environ["VERCEL_URL"] if os.getenv("VERCEL_URL") else "http://localhost:8000"))
    inquiry_limit_per_hour: int = field(default_factory=lambda: int(os.getenv("INQUIRY_LIMIT_PER_HOUR", "5")))
    login_limit_per_15min: int = field(default_factory=lambda: int(os.getenv("LOGIN_LIMIT_PER_15MIN", "8")))
    # Email (Phase 2). EMAIL_PROVIDER: "console" (log only; default in development), "smtp", "resend" or "none".
    email_provider: str = field(default_factory=lambda: (os.getenv("EMAIL_PROVIDER") or ("console" if (os.getenv("APP_ENV") or os.getenv("VERCEL_ENV") or "development") == "development" else "none")).lower())
    email_from: str = field(default_factory=lambda: os.getenv("EMAIL_FROM", "SQUBECK <no-reply@localhost>"))
    notify_to: tuple = field(default_factory=lambda: tuple(x.strip() for x in os.getenv("NOTIFY_EMAILS", "").split(",") if x.strip()))
    smtp_host: str | None = field(default_factory=lambda: os.getenv("SMTP_HOST"))
    smtp_port: int = field(default_factory=lambda: int(os.getenv("SMTP_PORT", "587")))
    smtp_user: str | None = field(default_factory=lambda: os.getenv("SMTP_USER"))
    smtp_password: str | None = field(default_factory=lambda: os.getenv("SMTP_PASSWORD"))
    resend_api_key: str | None = field(default_factory=lambda: os.getenv("RESEND_API_KEY"))
    # Scheduled jobs: Vercel Cron sends "Authorization: Bearer $CRON_SECRET".
    cron_secret: str | None = field(default_factory=lambda: os.getenv("CRON_SECRET") or None)
    # Management narratives (Phase 7). Rules-based by default; an AI rewrite runs only when both are set, and every number
    # in the AI text must appear in the rules-based draft or the draft is used instead.
    narrative_ai: bool = field(default_factory=lambda: _bool("NARRATIVE_AI", False))
    anthropic_api_key: str | None = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY") or None)
    narrative_model: str = field(default_factory=lambda: os.getenv("NARRATIVE_MODEL", "claude-sonnet-5-5"))
    show_docs: bool = field(default_factory=lambda: _bool("SHOW_API_DOCS", (os.getenv("APP_ENV") or os.getenv("VERCEL_ENV")) != "production"))

    @property
    def is_dev(self) -> bool:
        return self.env == "development"

    @property
    def secure_cookies(self) -> bool:
        return not self.is_dev

    @property
    def storage_ready(self) -> bool:
        """Inquiries are only accepted when they can be stored durably."""
        if not self.database_url:
            return False
        if self.is_dev:
            return True
        return not self.database_url.startswith("sqlite")


def load_settings() -> Settings:
    s = Settings()
    if s.is_dev:
        if not s.database_url:
            (ROOT / "storage").mkdir(exist_ok=True)
            object.__setattr__(s, "database_url", f"sqlite:///{ROOT / 'storage' / 'squbeck.db'}")
        if not s.secret_key:
            object.__setattr__(s, "secret_key", "dev-only-" + secrets.token_hex(16))
    elif s.env == "preview" and not s.secret_key:
        # Vercel preview deployments are for review only. Without a configured key, each instance makes its own random
        # key: nothing is guessable, but admin and portal sessions do not survive between instances. Set SECRET_KEY for
        # Preview in Vercel to remove this.
        import logging
        logging.getLogger("squbeck").warning("SECRET_KEY is not set for this preview deployment; using a per-instance random key.")
        object.__setattr__(s, "secret_key", "preview-" + secrets.token_hex(24))
    elif len(s.secret_key) < 32:
        raise RuntimeError("SECRET_KEY must be set to at least 32 characters outside development.")
    return s


settings = load_settings()
