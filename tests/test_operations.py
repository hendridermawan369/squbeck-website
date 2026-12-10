"""Phase 2/4 operations: email outbox, inquiry notifications, organizations, schedules, cron tick, PowerPoint output."""
import io
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from backend import jobs, mailer
from backend.config import settings
from backend.database import SessionLocal
from backend.models import EmailOutbox, ImportJob, Organization, ReportRun
from backend.tenancy import DEMO_ORG, org_id_for
from conftest import builder_payload


def _set(name, value):
    object.__setattr__(settings, name, value)


@pytest.fixture()
def console_mail():
    old = (settings.email_provider, settings.notify_to, settings.cron_secret)
    _set("email_provider", "console"); _set("notify_to", ("ops@squbeck.test",)); _set("cron_secret", "c" * 40)
    yield
    _set("email_provider", old[0]); _set("notify_to", old[1]); _set("cron_secret", old[2])


def test_inquiry_queues_internal_notification_only(client, console_mail):
    r = client.post("/api/v1/inquiries/project", json=builder_payload())
    assert r.status_code == 201
    with SessionLocal() as db:
        msgs = db.scalars(select(EmailOutbox)).all()
    assert len(msgs) == 1
    m = msgs[0]
    assert m.to == ["ops@squbeck.test"] and "dana@example.com" not in m.to
    assert r.json()["reference"] in m.subject and m.status == "Sent"  # delivered after the response by the console provider


def test_failed_delivery_backs_off_then_gives_up(client, console_mail):
    def boom(m):
        raise mailer.MailError("SMTP down")
    mailer.PROVIDERS["console"], original = boom, mailer.PROVIDERS["console"]
    try:
        with SessionLocal() as db:
            mailer.enqueue(db, to=["a@b.co"], subject="x", body="y", kind="t"); db.commit()
            now = datetime.now(timezone.utc)
            for i in range(mailer.MAX_ATTEMPTS):
                mailer.deliver_due(db, now=now + timedelta(days=i))
            m = db.scalar(select(EmailOutbox))
            assert m.status == "Failed" and m.attempts == mailer.MAX_ATTEMPTS and "SMTP down" in m.last_error
    finally:
        mailer.PROVIDERS["console"] = original


def test_enqueue_drops_invalid_addresses(client):
    with SessionLocal() as db:
        assert mailer.enqueue(db, to=["not-an-email", "x@y"], subject="s", body="b", kind="t") is None


def test_cron_requires_secret(client, console_mail):
    assert client.get("/api/v1/cron/tick").status_code == 401
    assert client.get("/api/v1/cron/tick", headers={"Authorization": "Bearer wrong"}).status_code == 401
    ok = client.get("/api/v1/cron/tick", headers={"Authorization": f"Bearer {'c' * 40}"})
    assert ok.status_code == 200 and "purged" in ok.json()


def test_admin_orgs_branches_and_isolation(admin):
    r = admin.post("/api/v1/admin/organizations", json={"name": "Nusantara Facility Services", "currency": "IDR", "notify_emails": ["Finance@Example.com"]})
    assert r.status_code == 201 and r.json()["slug"] == "nusantara-facility-services" and r.json()["notify_emails"] == ["finance@example.com"]
    org = r.json()["id"]
    other = admin.post("/api/v1/admin/organizations", json={"name": "Other Co"}).json()["id"]
    assert admin.post("/api/v1/admin/organizations", json={"name": "Nusantara Facility Services"}).status_code == 409
    assert admin.post("/api/v1/admin/organizations", json={"name": "Bad", "timezone": "Mars/Base"}).status_code == 422
    b = admin.post(f"/api/v1/admin/organizations/{org}/branches", json={"code": "JKT-01", "name": "Jakarta", "region": "DKI Jakarta"})
    assert b.status_code == 201
    assert admin.post(f"/api/v1/admin/organizations/{org}/branches", json={"code": "JKT-01", "name": "Again"}).status_code == 409
    assert admin.get(f"/api/v1/admin/organizations/{other}/branches").json()["items"] == []
    # deleting a branch through another organization's URL is refused by the tenant guard
    assert admin.delete(f"/api/v1/admin/organizations/{other}/branches/{b.json()['id']}").status_code == 404
    assert admin.delete(f"/api/v1/admin/organizations/{org}/branches/{b.json()['id']}").status_code == 204


def test_admin_ops_need_login(client):
    for url in ("/api/v1/admin/organizations", "/api/v1/admin/schedules", "/api/v1/admin/outbox"):
        assert client.get(url).status_code == 401
    assert client.post("/api/v1/admin/cron/run").status_code == 401


def test_schedule_runs_once_per_period_and_mails_drafts(admin, console_mail):
    org = admin.post("/api/v1/admin/organizations", json={"name": "Pilot Client"}).json()["id"]
    bad = admin.post("/api/v1/admin/schedules", json={"organization_id": org, "source": "workforce", "day_of_month": 31, "recipients": ["hr@pilot.test"], "formats": ["pdf"]})
    assert bad.status_code == 422
    with SessionLocal() as db:
        demo = org_id_for(db, DEMO_ORG)
    assert admin.post("/api/v1/admin/schedules", json={"organization_id": demo, "source": "workforce", "day_of_month": 3, "recipients": ["a@b.co"], "formats": ["pdf"]}).status_code == 422
    s = admin.post("/api/v1/admin/schedules", json={"organization_id": org, "source": "leave_audit", "day_of_month": 3,
                                                     "recipients": ["hr@pilot.test"], "formats": ["pptx", "pdf", "xlsx"]}).json()
    assert s["formats"] == ["pdf", "xlsx", "pptx"]
    now = datetime(2026, 12, 4, 1, 0, tzinfo=timezone.utc)
    with SessionLocal() as db:
        first = jobs.tick(db, now)
        second = jobs.tick(db, now + timedelta(hours=1))
    assert len(first["reports"]) == 1 and second["reports"] == []
    with SessionLocal() as db:
        m = db.scalar(select(EmailOutbox).where(EmailOutbox.kind == "report.scheduled"))
        assert m.to == ["hr@pilot.test"] and m.status == "Sent" and m.subject.startswith("[Draft]")
        assert [a["filename"].rsplit(".", 1)[1] for a in m.attachments] == ["pdf", "xlsx", "pptx"]
        assert all("-DRAFT." in a["filename"] for a in m.attachments)
        run = db.scalar(select(ReportRun).where(ReportRun.organization_id == org))
        assert run.session_key == f"schedule:{s['id']}" and run.period == jobs.target_period(now)
    lst = admin.get(f"/api/v1/admin/organizations/{org}/reports").json()["items"]
    assert len(lst) == 1 and lst[0]["origin"] == "Schedule"
    rid = lst[0]["id"]
    other = admin.post("/api/v1/admin/organizations", json={"name": "Someone Else"}).json()["id"]
    assert admin.get(f"/api/v1/admin/organizations/{other}/reports/{rid}/download?format=pdf").status_code == 404
    ap = admin.post(f"/api/v1/admin/organizations/{org}/reports/{rid}/approve", json={"reviewer": "HR Manager"})
    assert ap.status_code == 200 and ap.json()["status"] == "Approved"
    d = admin.get(f"/api/v1/admin/organizations/{org}/reports/{rid}/download?format=pptx")
    assert d.status_code == 200 and d.content[:2] == b"PK" and "DRAFT" not in d.headers["content-disposition"]
    assert admin.post(f"/api/v1/admin/schedules/{s['id']}/run").json()["version"] == 2


def test_target_period_never_beyond_data():
    p = jobs.target_period(datetime(2030, 1, 5, tzinfo=timezone.utc))
    from backend.modules.reportpilot import compute
    assert p == max(compute.available_periods())
    assert jobs.target_period(datetime(2020, 1, 5, tzinfo=timezone.utc)) is None


def test_purge_only_touches_old_demo_rows(client):
    with SessionLocal() as db:
        demo = org_id_for(db, DEMO_ORG)
        client_org = Organization(slug="keep-me", name="Keep"); db.add(client_org); db.flush()
        old = datetime.now(timezone.utc) - timedelta(days=2)
        db.add_all([ImportJob(organization_id=demo, session_key="a", filename="old.csv", target="employees", created_at=old),
                    ImportJob(organization_id=demo, session_key="a", filename="new.csv", target="employees"),
                    ImportJob(organization_id=client_org.id, session_key="c", filename="client.csv", target="employees", created_at=old)])
        db.commit()
        jobs.purge_demo(db, datetime.now(timezone.utc))
        left = sorted(j.filename for j in db.scalars(select(ImportJob)).all())
        assert left == ["client.csv", "new.csv"] and "org_id" not in db.info


def test_pptx_download_for_demo_reports(client):
    from pptx import Presentation
    period = client.get("/api/v1/reportpilot/periods").json()["periods"][0]
    for src, slides in (("work_to_cash", 6), ("leave_audit", 7)):
        rid = client.post("/api/v1/reportpilot/reports", json={"source": src, "period": period}).json()["id"]
        r = client.get(f"/api/v1/reportpilot/reports/{rid}/download?format=pptx")
        assert r.status_code == 200 and r.headers["content-type"].endswith("presentationml.presentation")
        deck = Presentation(io.BytesIO(r.content))
        assert len(deck.slides) == slides
        charts = [s for s in deck.slides for sh in s.shapes if sh.has_chart]
        assert charts, "native charts expected"
