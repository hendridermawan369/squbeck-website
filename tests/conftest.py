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


# --------------------------------------------------------------------------- in-browser tests (tests/browser/test_*.py)
# A live server on a free port and Chromium from Playwright, shared by every browser test in the session. Without
# Chromium the browser tests are skipped, unless REQUIRE_BROWSER=1 (the CI browser job sets it).
import os  # noqa: E402
import socket  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402


@pytest.fixture(scope="session")
def base_url():
    import uvicorn

    from backend.database import Base, SessionLocal, engine
    from backend.tenancy import ensure_organizations, reset_cache
    Base.metadata.create_all(engine)
    reset_cache()
    with SessionLocal() as db:
        ensure_organizations(db)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(timeout=10)


@pytest.fixture(scope="session")
def browser():
    pw = __import__("playwright.sync_api", fromlist=["sync_playwright"]).sync_playwright().start()
    try:
        b = pw.chromium.launch()
    except Exception as e:  # noqa: BLE001
        pw.stop()
        if os.environ.get("REQUIRE_BROWSER") == "1":
            raise
        pytest.skip(f"Chromium is not installed here: {str(e).splitlines()[0]}")
    yield b
    b.close()
    pw.stop()
