"""Clinic & pharmacy operations demo: appointments, billing and insurer claims, stock lots and expiry, FEFO dispensing
and reorder proposals. Administrative data only: patients are pseudonymous codes; no diagnoses, notes or clinical advice."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, timedelta
from functools import lru_cache
from statistics import mean

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ..modules import datasets as DS
from . import demos

router = APIRouter(prefix="/api/v1/demos/clinic", tags=["demos"])


@lru_cache(maxsize=None)
def t(name: str) -> list[dict]:
    allowed = {"cl_appointments", "cl_bills", "cl_providers", "cl_services", "ph_products", "ph_lots", "ph_usage", "ph_open_pos"}
    if name not in allowed:
        raise HTTPException(404)
    return demos._rows(f"SELECT * FROM {name}")  # allow-listed name


def today() -> date:
    return demos.as_of()


def expiry_bucket(lot: dict) -> str:
    if lot["status"] == "Quarantine":
        return "Quarantine"
    days = (date.fromisoformat(lot["expiry_date"]) - today()).days
    return "Expired" if days < 0 else "Expires within 30 days" if days <= 30 else "Expires in 31–90 days" if days <= 90 else "More than 90 days"


@lru_cache(maxsize=1)
def products() -> dict:
    return {p["sku"]: p for p in t("ph_products")}


def ds_appointments():
    prov = {p["provider_id"]: p for p in t("cl_providers")}
    rows = [{**a, "provider": prov[a["provider_id"]]["provider_name"], "role": prov[a["provider_id"]]["role"]} for a in t("cl_appointments")]
    past = [r for r in rows if r["scheduled_at"][:10] <= today().isoformat() and r["scheduled_at"][:7] == "2026-09"]
    nxt = [r for r in rows if r["scheduled_at"][:10] > today().isoformat() and r["status"] == "Booked"]
    booked = [r for r in past if r["appointment_type"] != "Walk-in"]
    done = [r for r in past if r["status"] == "Completed"]
    tiles = [DS.tile("Visits in September", f"{len(done):,}", "completed appointments", "lime"),
             DS.tile("No-show rate", f"{sum(r['status'] == 'No-show' for r in booked) / (len(booked) or 1) * 100:.1f}%", "booked and follow-up appointments", "warn"),
             DS.tile("Average wait", f"{mean(r['wait_minutes'] for r in done):.0f} min", "check-in to consultation"),
             DS.tile("Booked, next 2 weeks", f"{len(nxt):,}", "1–14 October")]
    wait = defaultdict(list)
    for r in done:
        wait[r["branch"]].append(r["wait_minutes"])
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    per_day = defaultdict(int)
    for r in done:
        per_day[date.fromisoformat(r["scheduled_at"][:10]).weekday()] += 1
    charts = [DS.bars("Completed visits by weekday (September)", days, [{"name": "Visits", "values": [per_day[i] for i in range(6)]}]),
              DS.hbars("Average wait by branch (minutes)", [{"label": k, "value": round(mean(v), 1)} for k, v in sorted(wait.items())])]
    rows.sort(key=lambda r: r["scheduled_at"], reverse=True)
    cols = [DS.C("appointment_id", "Appointment"), DS.C("scheduled_at", "Scheduled", "date"), DS.C("branch", "Branch"), DS.C("provider", "Provider"),
            DS.C("role", "Role"), DS.C("appointment_type", "Type"), DS.C("patient_ref", "Patient ref"), DS.C("payer", "Payer"), DS.C("wait_minutes", "Wait (min)", "num"), DS.C("status", "Status", "status")]
    return rows, cols, tiles, charts, ("appointment_id", "patient_ref", "provider"), "branch", "Branch"


def ds_billing():
    rows = [dict(b, status=b["claim_status"], outstanding=round((b["approved"] if b["approved"] is not None else b["billed"]) - (b["paid"] or 0), 2)) for b in t("cl_bills")]
    ins = [r for r in rows if r["payer"] != "Self-pay"]
    sep = [r for r in rows if r["visit_date"][:7] == "2026-09"]
    rej = [r for r in ins if r["claim_status"] in ("Rejected", "Partially approved")]
    tiles = [DS.tile("Billed in September", DS.usd(sum(r["billed"] for r in sep)), f"{len(sep):,} visits", "lime"),
             DS.tile("Claims awaiting payment", DS.usd(sum(r["outstanding"] for r in ins if r["claim_status"] in ("Submitted", "Approved", "Partially approved"))), "submitted or approved"),
             DS.tile("Lost to rejections", DS.usd(sum(r["billed"] - (r["approved"] or 0) for r in rej)), f"{len(rej)} claims rejected or cut", "warn"),
             DS.tile("Average days to pay", f"{mean((date.fromisoformat(r['paid_date']) - date.fromisoformat(r['visit_date'])).days for r in ins if r['paid_date']):.0f}", "insurer and corporate claims")]
    reasons = defaultdict(float)
    for r in rej:
        reasons[r["rejection_reason"]] += r["billed"] - (r["approved"] or 0)
    charts = [DS.hbars("Claim amount by status (USD)", DS.by(ins, "claim_status", "billed")),
              DS.hbars("Amount lost by rejection reason (USD)", [{"label": k, "value": round(v)} for k, v in sorted(reasons.items(), key=lambda kv: -kv[1])], "warn")]
    rows.sort(key=lambda r: r["visit_date"], reverse=True)
    cols = [DS.C("bill_id", "Bill"), DS.C("visit_date", "Visit", "date"), DS.C("branch", "Branch"), DS.C("services", "Services"), DS.C("payer", "Payer"),
            DS.C("billed", "Billed", "money"), DS.C("approved", "Approved", "money"), DS.C("paid", "Paid", "money"), DS.C("rejection_reason", "Reason"), DS.C("status", "Claim", "status")]
    return rows, cols, tiles, charts, ("bill_id", "patient_ref", "services"), "payer", "Payer"


def ds_stock():
    p = products()
    rows = []
    for lot in t("ph_lots"):
        pr = p[lot["sku"]]
        rows.append({**lot, "name": pr["name"], "category": pr["category"], "storage": pr["storage"], "value": round(lot["quantity"] * pr["unit_cost"], 2),
                     "days_left": (date.fromisoformat(lot["expiry_date"]) - today()).days, "status": expiry_bucket(lot)})
    val = lambda pred: sum(r["value"] for r in rows if pred(r))
    tiles = [DS.tile("Stock value", DS.usd(val(lambda r: True)), f"{len(rows)} lots · {len(p)} products", "lime"),
             DS.tile("Expired, still on shelf", DS.usd(val(lambda r: r["status"] == "Expired"), 2), f"{sum(r['status'] == 'Expired' for r in rows)} lots to remove", "warn"),
             DS.tile("Expiring within 90 days", DS.usd(val(lambda r: r["status"] in ("Expires within 30 days", "Expires in 31–90 days")), 2), "use first or return to vendor"),
             DS.tile("Quarantine", f"{sum(r['status'] == 'Quarantine' for r in rows)} lots", "not available for dispensing")]
    order = ["Expired", "Expires within 30 days", "Expires in 31–90 days", "More than 90 days", "Quarantine"]
    charts = [DS.hbars("Stock value by category (USD)", DS.by(rows, "category", "value")),
              DS.hbars("Stock value by expiry (USD)", [{"label": k, "value": round(val(lambda r, k=k: r["status"] == k), 2)} for k in order])]
    rows.sort(key=lambda r: r["expiry_date"])
    cols = [DS.C("lot_id", "Lot"), DS.C("sku", "SKU"), DS.C("name", "Product"), DS.C("bin", "Bin"), DS.C("received_date", "Received", "date"), DS.C("expiry_date", "Expiry", "date"),
            DS.C("days_left", "Days left", "num"), DS.C("quantity", "Units", "num"), DS.C("value", "Value", "money"), DS.C("status", "Status", "status")]
    return rows, cols, tiles, charts, ("lot_id", "sku", "name"), "category", "Category"


VIEWS = {"appointments": ds_appointments, "billing": ds_billing, "stock": ds_stock}


class FefoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(max_length=12)
    quantity: int = Field(ge=1, le=100_000)
    min_shelf_days: int = Field(30, ge=0, le=180)


@router.post("/pharmacy/fefo")
def fefo(body: FefoIn):
    """First-expiry-first-out: released lots not expiring within the minimum shelf life, earliest expiry first."""
    pr = products().get(body.sku)
    if not pr:
        raise HTTPException(404, "Unknown product.")
    lots = sorted([lot for lot in t("ph_lots") if lot["sku"] == body.sku], key=lambda lot: (lot["expiry_date"], lot["lot_id"]))
    cutoff = today() + timedelta(days=body.min_shelf_days)
    left, picks, skipped = body.quantity, [], []
    for lot in lots:
        exp = date.fromisoformat(lot["expiry_date"])
        if lot["status"] != "Released":
            skipped.append({**lot, "reason": "In quarantine"}); continue
        if exp < today():
            skipped.append({**lot, "reason": "Expired"}); continue
        if exp < cutoff:
            skipped.append({**lot, "reason": f"Expires within {body.min_shelf_days} days"}); continue
        if left <= 0 or lot["quantity"] <= 0:
            continue
        take = min(left, lot["quantity"])
        picks.append({**lot, "take": take, "days_left": (exp - today()).days})
        left -= take
    return {"product": pr, "requested": body.quantity, "allocated": body.quantity - left, "short": left, "picks": picks, "skipped": skipped}


class ReorderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    safety_days: int = Field(7, ge=0, le=60)
    cover_days: int = Field(30, ge=7, le=120)
    min_shelf_days: int = Field(30, ge=0, le=180)


@router.post("/pharmacy/reorder")
def reorder(body: ReorderIn):
    use = defaultdict(int)
    start = (today() - timedelta(days=29)).isoformat()
    for u in t("ph_usage"):
        if u["usage_date"] >= start:
            use[u["sku"]] += u["quantity"]
    usable, unusable = defaultdict(int), defaultdict(int)
    cutoff = today() + timedelta(days=body.min_shelf_days)
    for lot in t("ph_lots"):
        ok = lot["status"] == "Released" and date.fromisoformat(lot["expiry_date"]) >= cutoff
        (usable if ok else unusable)[lot["sku"]] += lot["quantity"]
    on_order = defaultdict(int)
    for po in t("ph_open_pos"):
        on_order[po["sku"]] += po["quantity"]
    rows = []
    for sku, p in products().items():
        daily = use[sku] / 30
        lead = p["lead_days"]
        rop = daily * (lead + body.safety_days)
        target = daily * (lead + body.safety_days + body.cover_days)
        position = usable[sku] + on_order[sku]
        need = max(0.0, target - position)
        pack = p["pack_size"] if p["pack_size"] > 1 else 1
        suggest = int(math.ceil(need / pack) * pack) if position < rop else 0
        cover = usable[sku] / daily if daily else None
        status = "Order now" if position < rop else "Watch" if cover is not None and cover < lead + body.safety_days + 7 else "OK"
        rows.append({"sku": sku, "name": p["name"], "category": p["category"], "vendor_name": p["vendor_name"], "lead_days": lead, "daily_use": round(daily, 1),
                     "usable": usable[sku], "not_usable": unusable[sku], "on_order": on_order[sku], "days_cover": round(cover, 1) if cover is not None else None,
                     "reorder_point": round(rop), "suggested": suggest, "order_value": round(suggest * p["unit_cost"], 2), "status": status})
    rows.sort(key=lambda r: ({"Order now": 0, "Watch": 1, "OK": 2}[r["status"]], r["days_cover"] if r["days_cover"] is not None else 9e9))
    return {"items": rows, "order_lines": sum(r["suggested"] > 0 for r in rows), "order_value": round(sum(r["order_value"] for r in rows), 2),
            "by_vendor": [{"label": k, "value": round(v, 2)} for k, v in sorted(_group(rows).items(), key=lambda kv: -kv[1]) if v > 0]}


def _group(rows):
    g = defaultdict(float)
    for r in rows:
        g[r["vendor_name"]] += r["order_value"]
    return g


@router.get("/pharmacy/products")
def product_list():
    return {"items": [{"sku": p["sku"], "name": p["name"], "form": p["form"], "storage": p["storage"]} for p in products().values()]}


# --------------------------------------------------------------------------- front desk (schedule board, visit -> bill -> claim)
DESK_DAY = date(2026, 10, 1)   # the simulated clinic day: the synthetic schedule's first fully booked day after the data cut-off

# Illustrative payer rules for the demo (not real insurer terms): which service prefixes each payer covers,
# and which documents the front desk must hold before a claim is sent. They mirror the rejection reasons in the bills.
PAYER_RULES = {
    "Sehat Sejahtera Insurance": {"kind": "Insurer", "covers": {"GP", "LAB", "DIA", "DEN", "MAT", "PHY"}, "docs": ["Eligibility confirmed with the insurer", "Itemised bill signed by the patient"],
                                  "referral_for": {"PHY"}},
    "Mitra Health TPA": {"kind": "TPA", "covers": {"GP", "LAB", "DIA", "PHY", "MAT"}, "docs": ["Eligibility confirmed with the TPA", "Guarantee letter received", "Itemised bill signed by the patient"],
                         "referral_for": {"PHY"}},
    "Corporate: Nusantara Logistics": {"kind": "Corporate", "covers": {"GP", "LAB", "DIA", "DEN", "MAT", "PHY", "MCU"}, "docs": ["Employee card checked against the company list"], "referral_for": set()},
    "Corporate: Garuda Fabrication": {"kind": "Corporate", "covers": {"GP", "LAB", "DIA", "MCU", "PHY"}, "docs": ["Employee card checked against the company list", "Company visit form signed"], "referral_for": set()},
}


@lru_cache(maxsize=1)
def services() -> dict:
    return {s["service_code"]: s for s in t("cl_services")}


def services_for(provider: dict) -> list[dict]:
    pref = set(provider["service_prefixes"].split(","))
    return [s for s in services().values() if s["service_code"].split("-")[0] in pref]


def default_service(provider: dict, appt: dict) -> str:
    role = provider["role"]
    if role == "Dentist":
        return "DEN-01"
    if role == "Midwife":
        return "MAT-01"
    if role == "Physiotherapist":
        return "PHY-01"
    return "GP-02" if appt["appointment_type"] == "Follow-up" else "GP-01"


@router.get("/desk/day")
def desk_day(branch: str = Query("Kemayoran Clinic", max_length=60)):
    prov = {p["provider_id"]: p for p in t("cl_providers")}
    branches = sorted({p["branch"] for p in prov.values()})
    if branch not in branches:
        raise HTTPException(404, "Unknown branch.")
    day = DESK_DAY.isoformat()
    appts = sorted((a for a in t("cl_appointments") if a["scheduled_at"][:10] == day and a["branch"] == branch), key=lambda a: (a["scheduled_at"], a["appointment_id"]))
    providers = [p for p in prov.values() if p["branch"] == branch]
    providers.sort(key=lambda p: ({"General practitioner": 0, "Dentist": 1, "Midwife": 2, "Physiotherapist": 3}[p["role"]], p["provider_name"]))
    items = [{"appointment_id": a["appointment_id"], "time": a["scheduled_at"][11:16], "provider_id": a["provider_id"], "patient_ref": a["patient_ref"],
              "type": a["appointment_type"], "payer": a["payer"], "payer_kind": PAYER_RULES.get(a["payer"], {}).get("kind", "Self-pay"),
              "booked_status": a["status"], "service": default_service(prov[a["provider_id"]], a)} for a in appts]
    month = (DESK_DAY - timedelta(days=45)).isoformat()
    fix = sorted((b for b in t("cl_bills") if b["branch"] == branch and b["claim_status"] in ("Rejected", "Partially approved") and b["visit_date"] >= month),
                 key=lambda b: b["visit_date"], reverse=True)[:6]
    return {"date": day, "branch": branch, "branches": branches,
            "providers": [{**p, "services": services_for(p)} for p in providers], "appointments": items,
            "claims_to_fix": [{k: b[k] for k in ("bill_id", "visit_date", "patient_ref", "services", "payer", "billed", "approved", "claim_status", "rejection_reason")} for b in fix]}


class CloseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    appointment_id: str = Field(max_length=12)
    services: list[str] = Field(min_length=1, max_length=8)


def bill_for(appt: dict, provider: dict, codes: list[str]) -> dict:
    """Price the visit and split it between payer and patient under the illustrative payer rules."""
    allowed = {s["service_code"] for s in services_for(provider)}
    rule = PAYER_RULES.get(appt["payer"])
    lines, docs = [], []
    for code in codes:
        s = services().get(code)
        if not s or code not in allowed:
            raise HTTPException(422, f"{code} is not a service this provider gives.")
        prefix = code.split("-")[0]
        covered = bool(rule and prefix in rule["covers"])
        lines.append({"code": code, "name": s["service_name"], "fee": float(s["fee"]), "covered": covered,
                      "payer_amount": float(s["fee"]) if covered else 0.0, "patient_amount": 0.0 if covered else float(s["fee"]),
                      "note": "" if covered or not rule else f"Not covered by {appt['payer']}: patient pays"})
        if rule and prefix in rule["referral_for"] and "Referral letter on file" not in docs:
            docs.append("Referral letter on file")
    if rule:
        docs = rule["docs"] + docs
    total = round(sum(x["fee"] for x in lines), 2)
    payer_total = round(sum(x["payer_amount"] for x in lines), 2)
    return {"appointment_id": appt["appointment_id"], "patient_ref": appt["patient_ref"], "payer": appt["payer"], "payer_kind": rule["kind"] if rule else "Self-pay",
            "lines": lines, "total": total, "payer_total": payer_total, "patient_total": round(total - payer_total, 2),
            "claim_needed": payer_total > 0, "required_documents": docs}


@router.post("/desk/close-visit")
def close_visit(body: CloseIn):
    appt = next((a for a in t("cl_appointments") if a["appointment_id"] == body.appointment_id), None)
    if not appt or appt["scheduled_at"][:10] != DESK_DAY.isoformat():
        raise HTTPException(404, "Appointment not on today's board.")
    prov = {p["provider_id"]: p for p in t("cl_providers")}[appt["provider_id"]]
    if len(set(body.services)) != len(body.services):
        raise HTTPException(422, "Each service once per visit.")
    return bill_for(appt, prov, body.services)


@router.get("/pharmacy/expiry-board")
def expiry_board(within_days: int = Query(90, ge=7, le=365)):
    """Lots to act on, grouped by product in first-expiry-first-out order: expired, quarantined or expiring soon."""
    p, horizon = products(), today() + timedelta(days=within_days)
    by = defaultdict(list)
    for lot in sorted(t("ph_lots"), key=lambda x: (x["expiry_date"], x["lot_id"])):
        by[lot["sku"]].append(lot)
    groups = []
    for sku, lots in by.items():
        flagged = [x for x in lots if x["status"] != "Released" or date.fromisoformat(x["expiry_date"]) <= horizon]
        if not flagged:
            continue
        pr = p[sku]
        rows = []
        for i, lot in enumerate(lots):
            exp = date.fromisoformat(lot["expiry_date"])
            days = (exp - today()).days
            action = ("Remove from shelf" if days < 0 else "Hold: quarantine" if lot["status"] != "Released"
                      else "Dispense first" if days <= 30 else "Use next" if days <= within_days else "Later")
            rows.append({**lot, "days_left": days, "value": round(lot["quantity"] * pr["unit_cost"], 2), "action": action, "fefo_rank": i + 1})
        worst = min(r["days_left"] for r in rows)
        groups.append({"sku": sku, "name": pr["name"], "form": pr["form"], "category": pr["category"], "storage": pr["storage"], "vendor_name": pr["vendor_name"],
                       "lots": rows, "at_risk_value": round(sum(r["value"] for r in rows if r["action"] in ("Remove from shelf", "Dispense first", "Use next", "Hold: quarantine")), 2),
                       "worst_days": worst})
    groups.sort(key=lambda g: g["worst_days"])
    vals = lambda pred: round(sum(r["value"] for g in groups for r in g["lots"] if pred(r)), 2)
    return {"as_of": today().isoformat(), "within_days": within_days, "groups": groups,
            "totals": {"expired_value": vals(lambda r: r["days_left"] < 0), "within_30_value": vals(lambda r: 0 <= r["days_left"] <= 30 and r["status"] == "Released"),
                       "within_window_value": vals(lambda r: 30 < r["days_left"] <= within_days and r["status"] == "Released"),
                       "quarantine_lots": sum(1 for g in groups for r in g["lots"] if r["status"] != "Released")}}


@router.get("/{view}")
def view(view: str, group: str | None = None, q: str | None = None, status: str | None = None,
         page: int = Query(1, ge=1, le=2000), size: int = Query(15, ge=5, le=100)):
    if view not in VIEWS:
        raise HTTPException(404, "Unknown view.")
    rows, cols, tiles, charts, qk, gk, gl = VIEWS[view]()
    return DS.serve(rows, cols, tiles, charts, page=page, size=size, q=q, q_keys=qk, status=status, group=group, group_key=gk, group_label=gl)
