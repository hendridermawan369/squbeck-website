"""Create or update an admin account from the terminal, directly in the database set by DATABASE_URL (.env locally).

    python scripts/create_admin.py nama@domain.com            # create, or reset the password (prompted, never echoed)
    python scripts/create_admin.py --list                     # list admins
    python scripts/create_admin.py nama@domain.com --disable  # block sign-in (the account is kept for the audit log)
    python scripts/create_admin.py nama@domain.com --enable

Run the migrations first (python -m alembic upgrade head). Note: the account named in ADMIN_EMAIL is reset to
ADMIN_PASSWORD_HASH at every sign-in; use a different email here, or change the hash in .env instead.
"""
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select  # noqa: E402
from sqlalchemy.exc import OperationalError, ProgrammingError  # noqa: E402

from backend import mailer  # noqa: E402
from backend.config import settings  # noqa: E402
from backend.database import SessionLocal  # noqa: E402
from backend.models import AdminUser, AuditLog  # noqa: E402
from backend.passwords import hash_password  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="Create or manage SQUBECK admin accounts.")
    ap.add_argument("email", nargs="?")
    ap.add_argument("--list", action="store_true", help="list admin accounts")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--disable", action="store_true", help="block sign-in for this admin")
    g.add_argument("--enable", action="store_true", help="allow sign-in again")
    a = ap.parse_args()
    if SessionLocal is None:
        raise SystemExit("DATABASE_URL is not set (check .env).")
    try:
        with SessionLocal() as db:
            if a.list:
                for u in db.scalars(select(AdminUser).order_by(AdminUser.email)):
                    print(f"{u.email:40} {'active' if u.is_active else 'disabled':9} last sign-in: {u.last_login_at or 'never'}")
                return
            if not a.email:
                ap.error("give an email, or use --list")
            email = a.email.strip().lower()
            if not mailer.valid_address(email):
                raise SystemExit("That is not a valid email address.")
            user = db.scalar(select(AdminUser).where(AdminUser.email == email))
            if a.disable or a.enable:
                if not user:
                    raise SystemExit(f"No admin {email}.")
                user.is_active = bool(a.enable)
                db.add(AuditLog(action="admin.cli_enable" if a.enable else "admin.cli_disable", entity="admin_user", entity_id=str(user.id), detail={}))
                db.commit()
                print(f"{email}: {'enabled' if a.enable else 'disabled'}.")
                return
            pw = getpass.getpass(f"Password for {email} (min 12 chars): ")
            if len(pw) < 12:
                raise SystemExit("Use at least 12 characters.")
            if pw != getpass.getpass("Repeat: "):
                raise SystemExit("Passwords do not match.")
            if user:
                user.password_hash, user.is_active = hash_password(pw), True
                action = "password reset"
            else:
                user = AdminUser(email=email, password_hash=hash_password(pw))
                db.add(user)
                action = "created"
            db.flush()
            db.add(AuditLog(action="admin.cli_" + action.split()[0], entity="admin_user", entity_id=str(user.id), detail={"email": email}))
            db.commit()
            print(f"Admin {email} {action}. Sign in at {settings.site_url.rstrip('/')}/admin/login")
            if settings.admin_email and settings.admin_email.strip().lower() == email:
                print("Warning: this is ADMIN_EMAIL, so ADMIN_PASSWORD_HASH from .env will replace this password at the next sign-in.")
    except (OperationalError, ProgrammingError):
        raise SystemExit("The admin table is missing. Run: python -m alembic upgrade head")


if __name__ == "__main__":
    main()
