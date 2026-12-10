"""Test setup: isolated SQLite database, known admin credentials, fresh schema per session."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_tmp = tempfile.mkdtemp(prefix="sqb-test-")
os.environ.update({
    "APP_ENV": "development", "DATABASE_URL": f"sqlite:///{_tmp}/test.db", "SECRET_KEY": "t" * 48,
    "ADMIN_EMAIL": "admin@test.local", "INQUIRY_LIMIT_PER_HOUR": "3", "LOGIN_LIMIT_PER_15MIN": "4", "VERCEL": "1",
})
from backend.passwords import hash_password  # noqa: E402

ADMIN_PASSWORD = "correct horse battery staple"
os.environ["ADMIN_PASSWORD_HASH"] = hash_password(ADMIN_PASSWORD)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.database import Base, engine  # noqa: E402
from backend.main import app  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    from backend.database import SessionLocal
    from backend.tenancy import ensure_organizations, reset_cache
    reset_cache()
    with SessionLocal() as db:
        ensure_organizations(db)
    with TestClient(app, base_url="http://testserver") as c:
        yield c


@pytest.fixture()
def admin(client):
    r = client.post("/api/v1/auth/login", json={"email": "admin@test.local", "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    client.headers["X-CSRF-Token"] = r.json()["csrf"]
    return client


def builder_payload(**over):
    p = {
        "kind": "proposal",
        "selection": {"line": "engineering-support-services", "modules": ["finance:cash-matching-and-exceptions", "engineering:work-orders"], "custom": False},
        "profile": {"company": "Example Maintenance Co", "country": "Singapore", "industry": "HVAC maintenance", "company_size": "51-200",
                    "system_users": 25, "current_process": "Technicians send photos by chat; finance invoices weekly from a spreadsheet."},
        "data_sources": ["Excel", "Accounting software"], "features": ["Work orders and completion evidence", "Invoice export and payment reconciliation"],
        "dashboard": {"types": ["Operational"], "theme": "Light", "density": "Compact", "charts": ["Detailed table"]},
        "reporting": {"frequency": "Monthly", "formats": ["Excel", "PDF"], "approval": True},
        "scope": {"budget": "Not sure yet", "timeline": "Within 3 months", "deployment": "Our own cloud account",
                  "pilot": {"workflow": "Work order to invoice", "branch": "North", "baseline_metric": "18 days to invoice"}},
        "mcp": {"mode": "client-hosted", "ai_hosts": ["Claude"], "permissions": ["read", "draft"], "data_and_tools": "Read open work orders"},
        "contact": {"name": "Dana Reviewer", "email": "dana@example.com", "consent": True},
    }
    for k, v in over.items():
        p[k] = v
    return p
