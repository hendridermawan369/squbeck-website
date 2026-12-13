"""Vercel build step: apply database migrations for the environment being deployed.

Production builds migrate the production database. Preview builds do NOT migrate unless MIGRATE_ON_PREVIEW=1 is set
for Preview: a preview may share the production DATABASE_URL (as the Neon integration sets it up by default), and a
branch must never change the production schema before it is merged.
If no database is configured the build continues and the site runs with inquiries disabled
(the forms say so), which is safer than writing to a temporary SQLite file that disappears.
"""
import os
import subprocess
import sys

env = os.getenv("VERCEL_ENV", "unknown")
url = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
print(f"[squbeck] build for VERCEL_ENV={env}")
if env == "preview":
    if not os.getenv("SECRET_KEY"):
        print("[squbeck] WARNING: no SECRET_KEY for Preview; instances use a random key (sessions do not persist).")
    if os.getenv("MIGRATE_ON_PREVIEW") != "1":
        print("[squbeck] preview: migrations skipped (set MIGRATE_ON_PREVIEW=1 with a separate preview database).")
        sys.exit(0)
elif not os.getenv("SECRET_KEY") or len(os.getenv("SECRET_KEY", "")) < 32:
    sys.exit("[squbeck] SECRET_KEY (32+ chars) must be set for this environment in Vercel project settings.")
if not url:
    print("[squbeck] WARNING: DATABASE_URL not set; inquiries and admin will be unavailable on this deployment.")
    sys.exit(0)
if url.startswith("sqlite"):
    sys.exit("[squbeck] SQLite is not durable on Vercel. Set DATABASE_URL to managed PostgreSQL.")
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
print("[squbeck] migrations applied")
