"""Tenant export and restore (backup/recovery at the organization level).

Export: every row of every tenant table for one organization, as JSON with a SHA-256 checksum and an HMAC signature made
with SECRET_KEY, so a restore accepts only files this deployment produced and that were not edited. Secrets are left
out on purpose: password hashes, invitation hashes and API keys. After a restore, users receive new invitations and
API keys are issued again.

Restore: always into a NEW organization (never over an existing one), inactive until an admin activates it, with every
primary key renumbered and every foreign key remapped. A restore is therefore also a safe recovery test.

Whole-database backups (point-in-time recovery) are the managed PostgreSQL provider's job; see DEPLOYMENT.md.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, insert, select
from sqlalchemy.orm import Session

from ...config import settings
from ...database import Base
from ...models import ClientUser, Organization

FORMAT = "squbeck-tenant-export"
VERSION = 1
SKIP_TABLES = {"api_keys"}
SECRET_COLUMNS = {"client_users": {"password_hash", "invite_hash", "invite_expires_at"}}


class BackupError(ValueError):
    pass


def tenant_tables():
    return [t for t in Base.metadata.sorted_tables if "organization_id" in t.c and t.name not in SKIP_TABLES and t.name not in ("email_outbox", "backup_runs")]


def _plain(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sign(body: bytes) -> str:
    return hmac.new(settings.secret_key.encode(), b"tenant-export:" + body, hashlib.sha256).hexdigest()


def export(db: Session, org: Organization) -> tuple[dict, dict]:
    tables = {}
    counts = {}
    for t in tenant_tables():
        rows = db.execute(select(t).where(t.c.organization_id == org.id).order_by(*t.primary_key.columns)).mappings().all()
        hide = SECRET_COLUMNS.get(t.name, set())
        tables[t.name] = [{k: _plain(v) for k, v in r.items() if k not in hide} for r in rows]
        counts[t.name] = len(rows)
    payload = {"format": FORMAT, "version": VERSION, "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "organization": {k: _plain(getattr(org, k)) for k in ("id", "slug", "name", "kind", "timezone", "currency", "notify_emails")},
               "tables": tables}
    body = _canonical(payload)
    checksum = hashlib.sha256(body).hexdigest()
    return {"payload": payload, "checksum": checksum, "signature": sign(body)}, {"checksum": checksum, "counts": counts, "size": len(body)}


def verify(doc: dict) -> dict:
    if not isinstance(doc, dict) or not {"payload", "checksum", "signature"} <= set(doc):
        raise BackupError("This is not a SQUBECK tenant export.")
    payload = doc["payload"]
    if payload.get("format") != FORMAT or payload.get("version") != VERSION:
        raise BackupError("Unsupported export format or version.")
    body = _canonical(payload)
    if hashlib.sha256(body).hexdigest() != doc["checksum"]:
        raise BackupError("Checksum mismatch: the file was changed or is incomplete.")
    if not hmac.compare_digest(sign(body), str(doc["signature"])):
        raise BackupError("Signature mismatch: the file was not produced by this deployment or was edited.")
    return payload


def _parse(col, v):
    if v is None:
        return None
    if isinstance(col.type, DateTime):
        d = datetime.fromisoformat(v)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    if isinstance(col.type, Date):
        return date.fromisoformat(v)
    return v


def restore(db: Session, doc: dict, today: date) -> tuple[Organization, dict]:
    """Insert the export as a new, inactive organization. Caller commits."""
    payload = verify(doc)
    src = payload["organization"]
    base = f"{src['slug']}-restored"[:40]
    slug, n = base, 1
    while db.scalar(select(Organization.id).where(Organization.slug == slug)):
        n += 1
        slug = f"{base}-{n}"
    org = Organization(slug=slug, name=f"{src['name']} (restored {today:%d %b %Y})"[:160], kind="client", timezone=src["timezone"],
                       currency=src["currency"], notify_emails=src.get("notify_emails") or [], is_active=False)
    db.add(org)
    db.flush()
    idmap: dict[str, dict] = {"organizations": {src["id"]: org.id}}
    counts = {}
    for t in tenant_tables():
        rows = payload["tables"].get(t.name, [])
        pk = list(t.primary_key.columns)[0].name
        idmap[t.name] = {}
        fks = {fk.parent.name: fk.column.table.name for fk in t.foreign_keys}
        for r in rows:
            vals = {}
            for c in t.columns:
                if c.name == pk or c.name not in r:
                    continue
                v = _parse(c, r[c.name])
                if c.name in fks and v is not None:
                    target = fks[c.name]
                    if target not in idmap or v not in idmap[target]:
                        raise BackupError(f"{t.name}.{c.name} refers to a missing {target} row.")
                    v = idmap[target][v]
                vals[c.name] = v
            new_id = db.execute(insert(t).values(**vals).returning(t.c[pk])).scalar_one()
            idmap[t.name][r[pk]] = new_id
        counts[t.name] = len(rows)
    return org, counts


def pending_invites(db: Session, org: Organization) -> list[ClientUser]:
    return list(db.scalars(select(ClientUser).where(ClientUser.organization_id == org.id, ClientUser.is_active.is_(True))).all())
