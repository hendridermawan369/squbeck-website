"""Tenant isolation.

A database session bound to an organization (``bind_tenant``) gets two guarantees from SQLAlchemy events:
- every ORM SELECT, UPDATE and DELETE on a tenant table is filtered to that organization (``with_loader_criteria``);
- every new or changed tenant row is stamped with, and checked against, that organization before flush.
Sessions without a tenant (admin/platform code) see all organizations and must set organization_id explicitly.
"""
from __future__ import annotations


from sqlalchemy import event, select
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from .models import Organization, TenantMixin

DEMO_ORG = "public-demo"
INTERNAL_ORG = "squbeck"


class TenantViolation(RuntimeError):
    pass


def bind_tenant(db: Session, org_id: int) -> Session:
    db.info["org_id"] = org_id
    return db


def tenant_of(db: Session) -> int | None:
    return db.info.get("org_id")


@event.listens_for(Session, "do_orm_execute")
def _filter_by_tenant(state: ORMExecuteState) -> None:
    org_id = state.session.info.get("org_id")
    if org_id is None or state.is_column_load or state.is_relationship_load:
        return
    if state.is_select or state.is_update or state.is_delete:
        state.statement = state.statement.options(
            with_loader_criteria(TenantMixin, lambda cls: cls.organization_id == org_id, include_aliases=True))


@event.listens_for(Session, "before_flush")
def _stamp_tenant(session: Session, flush_context, instances) -> None:
    org_id = session.info.get("org_id")
    if org_id is None:
        for obj in session.new:
            if isinstance(obj, TenantMixin) and obj.organization_id is None:
                raise TenantViolation(f"{type(obj).__name__} needs an organization_id.")
        return
    for obj in list(session.new) + list(session.dirty):
        if isinstance(obj, TenantMixin):
            if obj.organization_id is None:
                obj.organization_id = org_id
            elif obj.organization_id != org_id:
                raise TenantViolation(f"{type(obj).__name__} belongs to another organization.")


_ids: dict[str, int] = {}


def org_id_for(db: Session, slug: str) -> int:
    """Organization id by slug, cached per process (organizations are seeded by migration and never renumbered)."""
    if slug not in _ids:
        oid = db.scalar(select(Organization.id).where(Organization.slug == slug))
        if oid is None:
            raise RuntimeError(f"Organization '{slug}' is missing; run the migrations.")
        _ids[slug] = oid
    return _ids[slug]


def reset_cache() -> None:
    _ids.clear()


def ensure_organizations(db: Session) -> None:
    """Create the two built-in organizations if a database was created without migrations (tests, scratch DBs)."""
    have = set(db.scalars(select(Organization.slug)).all())
    for slug, name, kind in ((INTERNAL_ORG, "SQUBECK", "internal"), (DEMO_ORG, "Public demo (anonymous visitors)", "demo")):
        if slug not in have:
            db.add(Organization(slug=slug, name=name, kind=kind, notify_emails=[]))
    db.commit()


def demo_db():
    """FastAPI dependency: a session bound to the public-demo organization."""
    from .database import get_db
    gen = get_db()
    db = next(gen)
    try:
        bind_tenant(db, org_id_for(db, DEMO_ORG))
        yield db
    finally:
        gen.close()
