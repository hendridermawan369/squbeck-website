"""DataBridge demo API: upload → map → validate → commit → rollback. Scoped to an anonymous demo session."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..tenancy import demo_db
from ..models import ImportJob, MappingTemplate, SandboxRecord
from ..modules.databridge import engine as E
from ..security import same_origin

router = APIRouter(prefix="/api/v1/databridge", tags=["databridge"])
COOKIE = "sqb_demo"
TTL = timedelta(hours=24)
UPLOADS_PER_HOUR = 20


def demo_session(request: Request, response: Response) -> str:
    key = request.cookies.get(COOKIE)
    if not key or len(key) != 43:
        key = secrets.token_urlsafe(32)
    response.set_cookie(COOKIE, key, max_age=int(TTL.total_seconds()), httponly=True, secure=settings.secure_cookies, samesite="lax", path="/")
    return key


def _ready():
    if not settings.storage_ready:
        raise HTTPException(503, "The import demo needs a database, which is not configured on this deployment.")


def _job(db: Session, key: str, job_id: int) -> ImportJob:
    job = db.get(ImportJob, job_id)
    if not job or job.session_key != key:
        raise HTTPException(404, "Import not found in this browser session.")
    return job


def _cleanup(db: Session) -> None:
    cutoff = datetime.now(timezone.utc) - TTL
    old = [j.id for j in db.scalars(select(ImportJob).where(ImportJob.created_at < cutoff)).all()]
    if old:
        db.execute(delete(SandboxRecord).where(SandboxRecord.job_id.in_(old)))
        db.execute(delete(ImportJob).where(ImportJob.id.in_(old)))
    db.execute(delete(MappingTemplate).where(MappingTemplate.created_at < cutoff))


def _job_out(j: ImportJob) -> dict:
    return {"id": j.id, "filename": j.filename, "target": j.target, "status": j.status, "header_row": j.header_row,
            "columns": j.columns, "mapping": j.mapping, "row_count": max(0, len(j.rows) - j.header_row - 1),
            "sample": j.rows[j.header_row + 1: j.header_row + 6], "summary": {k: v for k, v in (j.summary or {}).items() if k != "valid"},
            "created_at": j.created_at.isoformat()}


@router.get("/targets")
def targets():
    return {k: {"label": v["label"], "key": v["key"], "fields": [{x: f[x] for x in f if x != "synonyms"} for f in v["fields"]]} for k, v in E.TARGETS.items()}


@router.post("/imports", status_code=201)
async def upload(request: Request, response: Response, target: str, file: UploadFile = File(...), db: Session = Depends(demo_db), _=Depends(same_origin)):
    _ready()
    key = demo_session(request, response)
    if target not in E.TARGETS:
        raise HTTPException(422, "Unknown target.")
    since = datetime.now(timezone.utc) - timedelta(hours=1)
    if db.scalar(select(func.count()).select_from(ImportJob).where(ImportJob.session_key == key, ImportJob.created_at >= since)) >= UPLOADS_PER_HOUR:
        raise HTTPException(429, "Upload limit reached for this hour.")
    raw = await file.read(E.MAX_BYTES + 1)
    name = (file.filename or "upload").replace("\\", "/").split("/")[-1][:200]
    try:
        rows = E.parse_file(name, raw)
    except E.ImportError_ as e:
        raise HTTPException(422, str(e))
    except (UnicodeDecodeError, ValueError, KeyError, OSError):
        raise HTTPException(422, "The file could not be read. Save it as CSV (UTF-8) or .xlsx and try again.")
    header = E.detect_header(rows)
    columns = [c or f"Column {i + 1}" for i, c in enumerate(rows[header])]
    _cleanup(db)
    job = ImportJob(session_key=key, filename=name, target=target, header_row=header, columns=columns, rows=rows,
                    mapping=E.suggest_mapping(columns, target), summary={})
    db.add(job)
    db.commit()
    return _job_out(job)


class HeaderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    header_row: int = Field(ge=0, le=9)


@router.post("/imports/{job_id}/header")
def set_header(job_id: int, body: HeaderIn, request: Request, response: Response, db: Session = Depends(demo_db), _=Depends(same_origin)):
    _ready()
    job = _job(db, demo_session(request, response), job_id)
    if job.status == "Committed":
        raise HTTPException(409, "Roll back this import before changing it.")
    if body.header_row >= len(job.rows):
        raise HTTPException(422, "Row does not exist.")
    job.header_row = body.header_row
    job.columns = [c or f"Column {i + 1}" for i, c in enumerate(job.rows[body.header_row])]
    job.mapping = E.suggest_mapping(job.columns, job.target)
    job.status, job.summary = "Uploaded", {}
    db.commit()
    return _job_out(job)


class MappingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mapping: dict[str, str | None]


@router.post("/imports/{job_id}/validate")
def validate(job_id: int, body: MappingIn, request: Request, response: Response, db: Session = Depends(demo_db), _=Depends(same_origin)):
    _ready()
    key = demo_session(request, response)
    job = _job(db, key, job_id)
    if job.status == "Committed":
        raise HTTPException(409, "Already committed. Roll back to change the mapping.")
    fields = {f["name"] for f in E.TARGETS[job.target]["fields"]}
    if set(body.mapping) - fields:
        raise HTTPException(422, "Unknown target field in mapping.")
    existing = set(db.scalars(select(SandboxRecord.record_key).where(SandboxRecord.session_key == key, SandboxRecord.target == job.target)).all())
    try:
        result = E.validate(job.rows, job.header_row, job.columns, body.mapping, job.target, existing)
    except E.ImportError_ as e:
        raise HTTPException(422, str(e))
    job.mapping, job.summary, job.status = body.mapping, result, "Validated"
    db.commit()
    return {k: v for k, v in result.items() if k != "valid"} | {"status": job.status}


@router.post("/imports/{job_id}/commit")
def commit(job_id: int, request: Request, response: Response, db: Session = Depends(demo_db), _=Depends(same_origin)):
    _ready()
    key = demo_session(request, response)
    job = _job(db, key, job_id)
    if job.status != "Validated":
        raise HTTPException(409, "Validate the mapping before committing.")
    valid = (job.summary or {}).get("valid", [])
    if not valid:
        raise HTTPException(422, "No valid rows to commit.")
    spec = E.TARGETS[job.target]
    db.add_all(SandboxRecord(job_id=job.id, session_key=key, target=job.target, record_key=r[spec["key"]], data=r) for r in valid)
    job.status = "Committed"
    job.summary = {**job.summary, "committed_rows": len(valid), "committed_at": datetime.now(timezone.utc).isoformat()}
    db.commit()  # one transaction: all valid rows or none
    return _job_out(job)


@router.post("/imports/{job_id}/rollback")
def rollback(job_id: int, request: Request, response: Response, db: Session = Depends(demo_db), _=Depends(same_origin)):
    _ready()
    job = _job(db, demo_session(request, response), job_id)
    if job.status != "Committed":
        raise HTTPException(409, "Only committed imports can be rolled back.")
    n = db.execute(delete(SandboxRecord).where(SandboxRecord.job_id == job.id)).rowcount
    job.status = "Rolled back"
    job.summary = {**job.summary, "rolled_back_rows": n, "rolled_back_at": datetime.now(timezone.utc).isoformat()}
    db.commit()
    return _job_out(job)


@router.get("/imports")
def history(request: Request, response: Response, db: Session = Depends(demo_db)):
    _ready()
    key = demo_session(request, response)
    jobs = db.scalars(select(ImportJob).where(ImportJob.session_key == key).order_by(ImportJob.created_at.desc()).limit(20)).all()
    counts = dict(db.execute(select(SandboxRecord.target, func.count()).where(SandboxRecord.session_key == key).group_by(SandboxRecord.target)).all())
    return {"imports": [_job_out(j) | {"columns": None, "sample": None} for j in jobs], "records": counts}


@router.get("/records")
def records(target: str, request: Request, response: Response, db: Session = Depends(demo_db)):
    _ready()
    key = demo_session(request, response)
    rows = db.scalars(select(SandboxRecord).where(SandboxRecord.session_key == key, SandboxRecord.target == target).order_by(SandboxRecord.id).limit(100)).all()
    return {"items": [r.data for r in rows]}


class TemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=80)
    target: str
    mapping: dict[str, str | None]


@router.get("/templates")
def list_templates(request: Request, response: Response, db: Session = Depends(demo_db)):
    _ready()
    key = demo_session(request, response)
    return {"templates": [{"id": t.id, "name": t.name, "target": t.target, "mapping": t.mapping}
                          for t in db.scalars(select(MappingTemplate).where(MappingTemplate.session_key == key).order_by(MappingTemplate.id.desc())).all()]}


@router.post("/templates", status_code=201)
def save_template(body: TemplateIn, request: Request, response: Response, db: Session = Depends(demo_db), _=Depends(same_origin)):
    _ready()
    if body.target not in E.TARGETS:
        raise HTTPException(422, "Unknown target.")
    key = demo_session(request, response)
    t = MappingTemplate(session_key=key, name=body.name.strip(), target=body.target, mapping=body.mapping)
    db.add(t)
    db.commit()
    return {"id": t.id, "name": t.name}
