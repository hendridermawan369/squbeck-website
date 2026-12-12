"""DocuFlow demo: vendor document intake, rule-based classification, human verification, completeness checklists,
approval queue with SLA timers, and licence expiry. Filenames only: no file contents are uploaded or stored.
Verification decisions and approvals come from the browser session."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ..modules import datasets as DS
from ..modules.servicetrack.sla import Calendar, business_hours
from . import demos

router = APIRouter(prefix="/api/v1/demos/docuflow", tags=["demos"])
NOW = datetime(2026, 9, 30, 15, 0)
RULES = {  # document type -> keywords (lower case, matched on word boundaries)
    "NIB": ["nib", "nomor induk berusaha", "oss", "oss rba", "business id"],
    "NPWP": ["npwp", "tax id", "kartu npwp"],
    "DEED": ["akta", "deed", "pendirian", "perubahan"],
    "BANK": ["bank", "rekening", "referensi bank", "bank reference", "bank letter"],
    "COC": ["code of conduct", "coc", "pakta integritas"],
    "ISO": ["iso", "iso9001", "iso 9001"],
    "K3": ["k3", "sio", "izin k3", "lisensi k3"],
}
STOP = {"pt", "cv", "tbk", "the", "of", "and", "services", "service", "supply", "indonesia", "solutions", "solusi", "teknik", "utama"}
SLA_H = {"Waiting for review": 16, "Waiting for approval": 8}  # business hours


@lru_cache(maxsize=1)
def source():
    vendors = {v["vendor_id"]: v for v in demos._rows("SELECT * FROM df_vendors")}
    types = {t["code"]: t for t in demos._rows("SELECT * FROM df_doc_types")}
    return vendors, types, demos._rows("SELECT * FROM df_documents"), demos._rows("SELECT * FROM df_inbox ORDER BY received_at"), demos._rows("SELECT * FROM df_packs")


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower().rsplit(".", 1)[0]).strip()


def classify(filename: str) -> dict:
    vendors, types, *_ = source()
    text = f" {norm(filename)} "
    hits = [(code, kw) for code, kws in RULES.items() for kw in kws if f" {kw} " in text]
    code = None
    if hits:
        score = Counter(c for c, _ in hits)
        code = max(score, key=lambda c: (score[c], max(len(k) for cc, k in hits if cc == c)))
    best, best_n, tie = None, 0, False
    for v in vendors.values():
        tokens = [t for t in norm(v["vendor_name"]).split() if t not in STOP and len(t) > 2]
        n = sum(1 for t in tokens if f" {t} " in text)
        if n > best_n:
            best, best_n, tie = v, n, False
        elif n and n == best_n:
            tie = True
    conf = (0.6 if code else 0) + (0.35 if best else 0) + (0.05 if code and len({c for c, _ in hits}) == 1 else 0) - (0.3 if tie else 0)
    why = []
    if code:
        why.append("keyword “" + next(k for c, k in hits if c == code) + "”")
    if best:
        why.append(f"vendor name “{best['vendor_name'].replace('PT ', '')}”" + (" (several vendors match)" if tie else ""))
    return {"type": code, "type_label": types[code]["label"] if code else None, "vendor_id": best["vendor_id"] if best else None,
            "vendor_name": best["vendor_name"] if best else None, "confidence": round(conf, 2), "reason": ", ".join(why) or "no rule matched"}


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["accept", "reject"]
    type: str | None = None
    vendor_id: str | None = None
    reason: str | None = Field(None, max_length=120)


class StateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decisions: dict[str, Decision] = Field(default_factory=dict, max_length=200)
    extra_files: list[str] = Field(default_factory=list, max_length=50)
    approvals: dict[str, Literal["approve", "return"]] = Field(default_factory=dict, max_length=50)


def intake_rows(body: StateIn) -> list[dict]:
    vendors, types, _, inbox, _ = source()
    rows = []
    for i in inbox:
        rows.append({"intake_id": i["intake_id"], "filename": i["filename"], "received_at": i["received_at"], "channel": i["channel"], **classify(i["filename"])})
    for n, f in enumerate(body.extra_files):
        clean = re.sub(r"[\x00-\x1f]", "", f)[:120]
        rows.append({"intake_id": f"UP-{n + 1:03d}", "filename": clean, "received_at": NOW.isoformat(timespec="minutes"), "channel": "Your files (name only)", **classify(clean)})
    for r in rows:
        d = body.decisions.get(r["intake_id"])
        if d:
            if d.action == "accept" and (d.type not in types or d.vendor_id not in vendors):
                raise HTTPException(422, "Choose a valid document type and vendor before accepting.")
            r["status"] = "Verified" if d.action == "accept" else "Rejected"
            r["final_type"], r["final_vendor"] = (d.type, d.vendor_id) if d.action == "accept" else (None, None)
            r["note"] = d.reason
        else:
            r["status"] = "Needs review" if r["confidence"] < 0.9 else "Auto-classified, confirm"
            r["final_type"], r["final_vendor"], r["note"] = None, None, None
    return rows


@router.post("/intake")
def intake(body: StateIn):
    rows = intake_rows(body)
    _, types, *_ = source()
    by_type = Counter(r["type_label"] or "Unclassified" for r in rows)
    tiles = [DS.tile("Files in intake", f"{len(rows)}", "email and vendor portal", "lime"),
             DS.tile("Classified automatically", f"{sum(r['confidence'] >= 0.9 for r in rows)}", "type and vendor found"),
             DS.tile("Need a person", f"{sum(r['confidence'] < 0.9 for r in rows)}", "low confidence or no match", "warn"),
             DS.tile("Verified this session", f"{sum(r['status'] == 'Verified' for r in rows)}", f"{sum(r['status'] == 'Rejected' for r in rows)} rejected")]
    return {"tiles": tiles, "items": rows, "by_type": [{"label": k, "value": v} for k, v in by_type.most_common()],
            "types": [{"code": k, "label": v["label"]} for k, v in types.items()], "vendors": [{"vendor_id": v["vendor_id"], "vendor_name": v["vendor_name"]} for v in source()[0].values()]}


def completeness(body: StateIn) -> list[dict]:
    vendors, types, docs, _, _ = source()
    have = defaultdict(dict)
    for d in docs:
        st = d["status"]
        if st == "Verified" and d["expiry_date"] and d["expiry_date"] < demos.as_of().isoformat():
            st = "Expired"
        prev = have[d["vendor_id"]].get(d["doc_type"])
        if not prev or prev["status"] != "Verified":
            have[d["vendor_id"]][d["doc_type"]] = {"status": st, "expiry": d["expiry_date"]}
    for r in intake_rows(body):
        if r["status"] == "Verified":
            have[r["final_vendor"]][r["final_type"]] = {"status": "Verified", "expiry": None, "new": True}
    out = []
    for vid, v in vendors.items():
        req = [c for c, t in types.items() if t["required"]] + (["ISO"] if v["needs_iso"] else []) + (["K3"] if v["needs_k3"] else [])
        items = {c: have[vid].get(c, {"status": "Missing"}) for c in req}
        ok = sum(1 for x in items.values() if x["status"] == "Verified")
        soon = [c for c, x in items.items() if x["status"] == "Verified" and x.get("expiry") and x["expiry"] <= (demos.as_of() + timedelta(days=60)).isoformat()]
        out.append({"vendor_id": vid, "vendor_name": v["vendor_name"], "category": v["category"], "vendor_status": v["status"], "required": len(req), "verified": ok,
                    "complete_pct": round(ok / len(req) * 100), "items": {c: x["status"] for c, x in items.items()}, "expiring": soon,
                    "status": "Complete" if ok == len(req) else "Incomplete"})
    return out


@router.post("/completeness")
def completeness_view(body: StateIn):
    rows = completeness(body)
    _, types, *_ = source()
    return {"items": sorted(rows, key=lambda r: (r["status"] == "Complete", r["complete_pct"])), "types": [{"code": k, "label": v["label"]} for k, v in types.items()],
            "tiles": [DS.tile("Vendors complete", f"{sum(r['status'] == 'Complete' for r in rows)} of {len(rows)}", "all required documents verified", "lime"),
                      DS.tile("Documents missing", f"{sum(1 for r in rows for s in r['items'].values() if s == 'Missing')}", "requested from vendors", "warn"),
                      DS.tile("Expired", f"{sum(1 for r in rows for s in r['items'].values() if s == 'Expired')}", "need renewal before payment", "warn"),
                      DS.tile("Expiring within 60 days", f"{sum(len(r['expiring']) for r in rows)}", "start renewal now")]}


@router.post("/approvals")
def approvals(body: StateIn):
    vendors, _, _, _, packs = source()
    comp = {r["vendor_id"]: r for r in completeness(body)}
    cal = Calendar()
    rows = []
    for p in packs:
        sub = datetime.fromisoformat(p["submitted_at"])
        h = business_hours(sub, NOW, cal)
        target = SLA_H.get(p["status"])
        act = body.approvals.get(p["pack_id"])
        c = comp[p["vendor_id"]]
        if act == "approve" and c["status"] != "Complete":
            raise HTTPException(409, f"{vendors[p['vendor_id']]['vendor_name']}: the pack is incomplete, so it cannot be approved.")
        status = {"approve": "Approved", "return": "Returned to vendor"}.get(act, p["status"])
        state = "–" if not target or act else "Breached" if h > target else "At risk" if h > target * 0.75 else "On time"
        rows.append({**p, "vendor_name": vendors[p["vendor_id"]]["vendor_name"], "status": status, "hours": round(h, 1), "target_h": target,
                     "sla": state, "complete_pct": c["complete_pct"], "missing": [k for k, v in c["items"].items() if v != "Verified"]})
    rows.sort(key=lambda r: ({"Breached": 0, "At risk": 1, "On time": 2, "–": 3}[r["sla"]], -r["hours"]))
    return {"items": rows, "tiles": [DS.tile("Packs in review", f"{sum(r['target_h'] is not None and r['status'] not in ('Approved', 'Returned to vendor') for r in rows)}", "onboarding and re-verification", "lime"),
                                     DS.tile("SLA breached", f"{sum(r['sla'] == 'Breached' for r in rows)}", "review 2 days, approval 1 day (business hours)", "warn"),
                                     DS.tile("Approved this session", f"{sum(r['status'] == 'Approved' for r in rows)}", "only complete packs can be approved")]}


def ds_expiry():
    vendors, types, docs, _, _ = source()
    today = demos.as_of()
    rows = []
    for d in docs:
        if not d["expiry_date"]:
            continue
        days = (date.fromisoformat(d["expiry_date"]) - today).days
        rows.append({**d, "vendor_name": vendors[d["vendor_id"]]["vendor_name"], "type_label": types[d["doc_type"]]["label"], "days_left": days,
                     "status": "Expired" if days < 0 else "Within 30 days" if days <= 30 else "31–90 days" if days <= 90 else "More than 90 days"})
    rows.sort(key=lambda r: r["days_left"])
    tiles = [DS.tile("Documents with an expiry", f"{len(rows)}", "bank letters, code of conduct, ISO, K3", "lime"),
             DS.tile("Expired", f"{sum(r['status'] == 'Expired' for r in rows)}", "block payment until renewed", "warn"),
             DS.tile("Within 30 days", f"{sum(r['status'] == 'Within 30 days' for r in rows)}", "send renewal requests now", "warn")]
    order = ["Expired", "Within 30 days", "31–90 days", "More than 90 days"]
    charts = [DS.hbars("Documents by time to expiry", [{"label": k, "value": sum(r["status"] == k for r in rows)} for k in order]),
              DS.hbars("Expiring within 90 days by type", DS.by([r for r in rows if r["days_left"] <= 90], "type_label"), "warn")]
    cols = [DS.C("vendor_name", "Vendor"), DS.C("type_label", "Document"), DS.C("filename", "File"), DS.C("received_date", "Received", "date"),
            DS.C("expiry_date", "Expires", "date"), DS.C("days_left", "Days left", "num"), DS.C("status", "Status", "status")]
    return rows, cols, tiles, charts, ("vendor_name", "type_label"), "type_label", "Document type"


@router.get("/{view}")
def view(view: str, group: str | None = None, q: str | None = None, status: str | None = None,
         page: int = Query(1, ge=1, le=2000), size: int = Query(15, ge=5, le=100)):
    if view != "expiry":
        raise HTTPException(404, "Unknown view.")
    rows, cols, tiles, charts, qk, gk, gl = ds_expiry()
    return DS.serve(rows, cols, tiles, charts, page=page, size=size, q=q, q_keys=qk, status=status, group=group, group_key=gk, group_label=gl)
