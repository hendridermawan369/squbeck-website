"""Vercel build step: apply database migrations for the environment being deployed.

Preview and Production builds each see their own DATABASE_URL (scoped in Vercel project
settings), so a preview build can never migrate the production database.
If no database is configured the build continues and the site runs with inquiries disabled
(the forms say so), which is safer than writing to a temporary SQLite file that disappears.
"""
import os
import subprocess
import sys

env = os.getenv("VERCEL_ENV", "unknown")
url = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
print(f"[squbeck] build for VERCEL_ENV={env}")
if not os.getenv("SECRET_KEY") or len(os.getenv("SECRET_KEY", "")) < 32:
    sys.exit("[squbeck] SECRET_KEY (32+ chars) must be set for this environment in Vercel project settings.")
if not url:
    print("[squbeck] WARNING: DATABASE_URL not set; inquiries and admin will be unavailable on this deployment.")
    sys.exit(0)
if url.startswith("sqlite"):
    sys.exit("[squbeck] SQLite is not durable on Vercel. Set DATABASE_URL to managed PostgreSQL.")
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
print("[squbeck] migrations applied")
