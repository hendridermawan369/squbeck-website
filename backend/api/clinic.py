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


@router.get("/{view}")
def view(view: str, group: str | None = None, q: str | None = None, status: str | None = None,
         page: int = Query(1, ge=1, le=2000), size: int = Query(15, ge=5, le=100)):
    if view not in VIEWS:
        raise HTTPException(404, "Unknown view.")
    rows, cols, tiles, charts, qk, gk, gl = VIEWS[view]()
    return DS.serve(rows, cols, tiles, charts, page=page, size=size, q=q, q_keys=qk, status=status, group=group, group_key=gk, group_label=gl)
