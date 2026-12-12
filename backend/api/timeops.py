"""TimeOps demo API: the engine runs on every request over the read-only demo store; rules and corrections come from the browser."""
from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from ..modules import datasets as DS
from ..modules.timeops import engine as E
from . import demos

router = APIRouter(prefix="/api/v1/demos/timeops", tags=["demos"])


@lru_cache(maxsize=1)
def source() -> tuple:
    staff = demos._rows("SELECT * FROM tm_staff")
    for s in staff:
        s["device_pin"] = str(s["device_pin"])
    raw = demos._rows("SELECT * FROM tm_punches_raw ORDER BY punched_at")
    for p in raw:
        p["device_user"] = str(p["device_user"])
    return staff, demos._rows("SELECT * FROM tm_roster"), raw, demos._rows("SELECT * FROM tm_ot_requests")


class RulesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grace_minutes: int = Field(5, ge=0, le=30)
    early_grace_minutes: int = Field(5, ge=0, le=30)
    dedupe_seconds: int = Field(120, ge=10, le=600)
    ot_min_minutes: int = Field(30, ge=0, le=120)
    ot_rounding: Literal[1, 15, 30] = 15
    require_ot_approval: bool = True
    office_break_minutes: int = Field(60, ge=0, le=90)


class CorrectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_id: str = Field(max_length=20)
    work_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    kind: Literal["set_in", "set_out", "excuse_late", "approve_ot", "mark_leave"]
    value: str | float | None = None


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rules: RulesIn = RulesIn()
    corrections: list[CorrectionIn] = Field(default_factory=list, max_length=500)


def run(body: RunIn) -> dict:
    for c in body.corrections:
        if c.kind in ("set_in", "set_out") and not (isinstance(c.value, str) and len(c.value) == 5 and c.value[2] == ":"):
            raise HTTPException(422, "Times are HH:MM.")
        if c.kind == "approve_ot" and not (isinstance(c.value, (int, float)) and 0 < float(c.value) <= 12):
            raise HTTPException(422, "Approved overtime is 0–12 hours.")
    staff, roster, raw, ot = source()
    return E.compute(staff, roster, raw, ot, E.Rules(**body.rules.model_dump()),
                     [E.Correction(**c.model_dump()) for c in body.corrections])


@router.get("/meta")
def meta():
    staff, roster, raw, _ = source()
    dates = sorted({r["work_date"] for r in roster})
    return {"window": [dates[0], dates[-1]], "staff": len(staff), "raw_punches": len(raw), "rules": RulesIn().model_dump(),
            "devices": [{"device_id": k, "punches": v, "type": next(p["device_type"] for p in raw if p["device_id"] == k)} for k, v in Counter(p["device_id"] for p in raw).items()],
            "shifts": {k: {"name": v[0], "start": v[1].strftime("%H:%M"), "end": v[2].strftime("%H:%M")} for k, v in E.SHIFTS.items()},
            "employees": [{"employee_id": s["employee_id"], "full_name": s["full_name"], "site": s["location"]} for s in staff]}


@router.post("/run")
def run_all(body: RunIn):
    r = run(body)
    emps, exc = r["employees"], r["exceptions"]
    by_type = Counter(e["type"] for e in exc)
    ot_site = defaultdict(float)
    for e in emps:
        ot_site[e["site"]] += e["ot_hours"] + e["rest_day_hours"]
    present = sum(e["present_days"] for e in emps)
    sched = sum(e["scheduled_days"] for e in emps) or 1
    tiles = [DS.tile("Attendance rate", f"{present / sched * 100:.1f}%", f"{present:,} of {sched:,} scheduled shifts", "lime"),
             DS.tile("Paid overtime", f"{sum(e['ot_hours'] + e['rest_day_hours'] for e in emps):,.1f} h", "approved and within the rules"),
             DS.tile("Overtime held back", f"{sum(e['ot_unapproved_hours'] for e in emps):,.1f} h", "worked without approval", "warn"),
             DS.tile("Open exceptions", f"{len(exc):,}", f"{r['duplicates_removed']} duplicate punches removed", "warn" if exc else "")]
    charts = [DS.hbars("Exceptions by type", [{"label": k, "value": v} for k, v in by_type.most_common()]),
              DS.hbars("Paid overtime hours by site", [{"label": k, "value": round(v, 1)} for k, v in sorted(ot_site.items(), key=lambda kv: -kv[1])])]
    return {"tiles": tiles, "charts": charts, "employees": emps, "exceptions": exc, "raw_punches": r["raw_punches"],
            "duplicates_removed": r["duplicates_removed"], "unmapped_punches": r["unmapped_punches"]}


@router.post("/timecard/{employee_id}")
def timecard(employee_id: str, body: RunIn):
    cards = [c for c in run(body)["cards"] if c["employee_id"] == employee_id]
    if not cards:
        raise HTTPException(404, "Employee not in the TimeOps roster.")
    staff, _, raw, _ = source()
    s = next(x for x in staff if x["employee_id"] == employee_id)
    user = s["employee_id"] if s["device_id"].startswith("FACE") else s["device_pin"]
    punches = [p for p in raw if p["device_id"] == s["device_id"] and p["device_user"] == user]
    return {"employee": s, "cards": cards, "raw": punches}


@router.post("/export.csv")
def export(body: RunIn):
    r = run(body)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["employee_id", "full_name", "department", "site", "scheduled_days", "present_days", "leave_days", "absent_days", "late_count",
                "late_minutes", "missing_punches", "ot_weekday_hours", "ot_rest_day_hours", "ot_unapproved_hours"])
    for e in r["employees"]:
        w.writerow([e["employee_id"], e["full_name"], e["department"], e["site"], e["scheduled_days"], e["present_days"], e["leave_days"],
                    e["absent_days"], e["late_count"], e["late_minutes"], e["missing_punches"], e["ot_hours"], e["rest_day_hours"], e["ot_unapproved_hours"]])
    open_items = len(r["exceptions"])
    return Response(buf.getvalue(), media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="timeops-payroll-input-2026-09-14-to-27.csv"', "X-Open-Exceptions": str(open_items)})


@router.get("/raw")
def raw_punches(group: str | None = None, q: str | None = None, status: str | None = None, page: int = Query(1, ge=1, le=1000), size: int = Query(15, ge=5, le=100)):
    staff, _, raw, _ = source()
    link = {(s["device_id"], s["device_pin"]): s for s in staff} | {(s["device_id"], s["employee_id"]): s for s in staff}
    rows = []
    for p in raw:
        s = link.get((p["device_id"], p["device_user"]))
        rows.append({**p, "employee": f"{s['employee_id']} · {s['full_name']}" if s else "Not linked", "status": "Linked" if s else "Not linked",
                     "key": {0: "In", 1: "Out"}.get(p["raw_status"], str(p["raw_status"]))})
    by_dev = DS.by(rows, "device_id")
    tiles = [DS.tile("Raw punches", f"{len(rows):,}", "two weeks, three terminals", "lime"), DS.tile("Devices", f"{len(by_dev)}", "fingerprint and face"),
             DS.tile("Not linked", f"{sum(r['status'] == 'Not linked' for r in rows)}", "device users without an employee", "warn")]
    hours = Counter(int(r["punched_at"][11:13]) for r in rows)
    charts = [DS.hbars("Punches by device", by_dev), DS.bars("Punches by hour of day", [f"{h:02d}" for h in range(24)], [{"name": "Punches", "values": [hours.get(h, 0) for h in range(24)]}])]
    cols = [DS.C("device_id", "Device"), DS.C("device_type", "Type"), DS.C("device_user", "Device user"), DS.C("punched_at", "Punched at", "date"),
            DS.C("key", "In/out key"), DS.C("employee", "Employee"), DS.C("status", "Link", "status")]
    return DS.serve(rows, cols, tiles, charts, page=page, size=size, q=q, q_keys=("device_user", "employee"), status=status,
                    group=group, group_key="device_id", group_label="Device")
