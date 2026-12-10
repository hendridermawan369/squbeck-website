"""Tenant isolation: a session bound to one organization can neither see nor change another organization's rows."""
import pytest
from sqlalchemy import delete, func, select, update

from backend.database import SessionLocal
from backend.models import Branch, ImportJob, Organization, ReportRun, SandboxRecord
from backend.tenancy import TenantViolation, bind_tenant


def _two_orgs():
    with SessionLocal() as db:
        a, b = Organization(slug="org-a", name="A"), Organization(slug="org-b", name="B")
        db.add_all([a, b]); db.flush()
        for org in (a, b):
            db.add(ReportRun(organization_id=org.id, session_key="k", source="workforce", period="2026-09", snapshot={}, narrative=""))
            db.add(Branch(organization_id=org.id, code="HQ", name=f"{org.name} head office"))
        db.commit()
        return a.id, b.id


def test_select_get_update_delete_are_scoped(client):
    a, b = _two_orgs()
    with SessionLocal() as db:
        bind_tenant(db, a)
        runs = db.scalars(select(ReportRun)).all()
        assert {r.organization_id for r in runs} == {a}
        other = None
        with SessionLocal() as raw:
            other = raw.scalar(select(ReportRun.id).where(ReportRun.organization_id == b))
        assert db.get(ReportRun, other) is None
        assert db.scalar(select(func.count()).select_from(Branch)) == 1
        db.execute(update(ReportRun).values(status="Approved"))
        db.execute(delete(Branch))
        db.commit()
    with SessionLocal() as raw:
        assert raw.scalar(select(ReportRun.status).where(ReportRun.organization_id == b)) == "Draft"
        assert raw.scalar(select(func.count()).select_from(Branch).where(Branch.organization_id == b)) == 1


def test_writes_are_stamped_and_cross_tenant_writes_refused(client):
    a, b = _two_orgs()
    with SessionLocal() as db:
        bind_tenant(db, a)
        job = ImportJob(session_key="k", filename="x.csv", target="employees")
        db.add(job); db.commit()
        assert job.organization_id == a
        db.add(SandboxRecord(job_id=job.id, session_key="k", target="employees", record_key="E1", data={}, organization_id=b))
        with pytest.raises(TenantViolation):
            db.commit()


def test_unbound_session_must_name_the_organization(client):
    with SessionLocal() as db:
        db.add(Branch(code="X", name="No owner"))
        with pytest.raises(TenantViolation):
            db.commit()


def test_demo_api_rows_belong_to_demo_org(client):
    r = client.post("/api/v1/reportpilot/reports", json={"source": "workforce", "period": client.get("/api/v1/reportpilot/periods").json()["periods"][0]})
    assert r.status_code == 201
    with SessionLocal() as db:
        demo = db.scalar(select(Organization.id).where(Organization.slug == "public-demo"))
        assert db.scalar(select(ReportRun.organization_id).where(ReportRun.id == r.json()["id"])) == demo
