"""Read-only APIs for the Events and Distributor Ordering demos. Example data; nothing is stored server-side."""
from __future__ import annotations

import zlib
from collections import Counter
from datetime import datetime, timedelta
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from . import demos

router = APIRouter(prefix="/api/v1/demos", tags=["demos"])


# --------------------------------------------------------------------------- events
@lru_cache(maxsize=1)
def _events():
    return demos._rows("SELECT * FROM ev_events ORDER BY starts_at")


@router.get("/events")
def events(kind: str | None = None, when: str = Query("upcoming", pattern="^(upcoming|past|all)$"), q: str | None = None):
    now = datetime.combine(demos.as_of(), datetime.min.time())
    rows = _events()
    up = [e for e in rows if datetime.fromisoformat(e["starts_at"]) >= now]
    past = [e for e in rows if datetime.fromisoformat(e["starts_at"]) < now]
    sel = {"upcoming": up, "past": past, "all": rows}[when]
    if kind:
        sel = [e for e in sel if e["kind"] == kind]
    if q:
        sel = [e for e in sel if q.lower().strip()[:60] in (e["title"] + " " + e["venue"]).lower()]
    att = sum(e["checked_in"] for e in past) / (sum(e["registered"] for e in past) or 1) * 100
    items = [{**e, "seats_left": max(0, e["capacity"] - e["registered"]), "fill_pct": round(e["registered"] / e["capacity"] * 100),
              "ends_at": (datetime.fromisoformat(e["starts_at"]) + timedelta(hours=e["duration_h"])).isoformat(timespec="minutes")} for e in sel]
    return {"as_of": demos.as_of().isoformat(), "kinds": sorted({e["kind"] for e in rows}), "items": items,
            "tiles": [{"label": "Upcoming sessions", "value": f"{len(up)}", "sub": "next 75 days", "tone": "lime"},
                      {"label": "Seats available", "value": f"{sum(max(0, e['capacity'] - e['registered']) for e in up):,}", "sub": "across upcoming sessions"},
                      {"label": "Full sessions", "value": f"{sum(1 for e in up if e['registered'] >= e['capacity'])}", "sub": "waitlist only", "tone": "warn"},
                      {"label": "Attendance rate", "value": f"{att:.0f}%", "sub": "checked in ÷ registered, past 45 days"}],
            "by_kind": [{"label": k, "value": v} for k, v in Counter(e["kind"] for e in up).most_common()]}


# --------------------------------------------------------------------------- distributor ordering (B2B e-commerce)
# One market and one currency: Indonesian rupiah, whole cases, six named distributors. Data: backend/api/ordering_data.py
from . import ordering_data as OD  # noqa: E402

PRODUCT_TYPES = sorted({p["type"] for p in OD.products().values()})


def product_type(name: str) -> str:
    return next((t for t in sorted(PRODUCT_TYPES, key=len, reverse=True) if name.startswith(t)), "Other")


@router.get("/ordering/catalog")
def catalog(category: str | None = None, q: str | None = None, sort: str = Query("featured", pattern="^(featured|name|price|stock)$"),
            type: str | None = Query(None, max_length=40), in_stock: bool = False,
            page: int = Query(1, ge=1, le=100), size: int = Query(24, ge=6, le=60)):
    rows = list(OD.products().values())
    if category:
        rows = [p for p in rows if p["category"] == category]
    types = Counter(p["type"] for p in rows)
    if type:
        rows = [p for p in rows if p["type"] == type]
    if in_stock:
        rows = [p for p in rows if p["available_cases"] > 0]
    if q:
        ql = q.lower().strip()[:60]
        rows = [p for p in rows if ql in (p["name"] + " " + p["brand"] + " " + p["sku"] + " " + p["category"]).lower()]
    rows.sort(key={"featured": lambda p: zlib.crc32(p["sku"].encode()), "name": lambda p: p["name"], "price": lambda p: p["case_price"],
                   "stock": lambda p: -p["available_cases"]}[sort])
    start = (page - 1) * size
    allp = OD.products().values()
    return {"market": OD.MARKET, "currency": OD.CURRENCY, "categories": OD.CATEGORIES,
            "category_counts": dict(Counter(p["category"] for p in allp)),
            "types": [{"label": k, "count": v} for k, v in sorted(types.items())],
            "total": len(rows), "page": page, "size": size, "items": rows[start:start + size]}


@router.get("/ordering/distributors")
def distributors():
    return {"currency": OD.CURRENCY, "discounts": [{"from": t, "rate": r} for t, r in sorted(OD.DISCOUNTS)], "items": OD.ACCOUNTS}


@router.get("/ordering/orders")
def order_history(distributor: str):
    if not OD.account(distributor):
        raise HTTPException(404, "Unknown distributor.")
    rows = OD.history(distributor)
    usual = Counter(r["sku"] for r in rows)
    return {"currency": OD.CURRENCY, "items": rows, "open_value": OD.open_value(distributor),
            "usual": [OD.products()[k] for k, _ in usual.most_common(4)]}


class Line(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str
    quantity: int = Field(ge=1, le=100000)  # units; must be whole cases


class QuoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    distributor: str
    lines: list[Line] = Field(min_length=1, max_length=60)


def price_order(dist: dict, lines: list[Line], open_value: int) -> dict:
    """Server-side order rules: whole cases, stock, volume discount, credit limit. Amounts in rupiah."""
    prods, out, problems = OD.products(), [], []
    # one product on several lines counts as one line: case size, stock, subtotal and credit are checked on the total
    merged: dict[str, int] = {}
    for ln in lines:
        merged[ln.sku] = merged.get(ln.sku, 0) + ln.quantity
    for sku, qty in merged.items():
        p = prods.get(sku)
        if not p:
            problems.append(f"{sku}: unknown product"); continue
        if qty % p["case_size"]:
            problems.append(f"{p['name']}: order in multiples of {p['case_size']} (one case)")
        if qty > p["available_units"]:
            problems.append(f"{p['name']}: only {p['available_units']} units available" if p["available_units"] else f"{p['name']}: out of stock")
        out.append({"sku": p["sku"], "name": p["name"], "quantity": qty, "cases": qty / p["case_size"],
                    "unit_price": p["unit_price"], "amount": p["unit_price"] * qty})
    subtotal = sum(x["amount"] for x in out)
    rate = OD.discount_rate(subtotal)
    discount = round(subtotal * rate)
    total = subtotal - discount
    if open_value + total > dist["credit_limit"]:
        problems.append(f"Order would exceed the credit limit (IDR {dist['credit_limit']:,.0f}; open orders IDR {open_value:,.0f})")
    return {"currency": OD.CURRENCY, "lines": out, "subtotal": subtotal, "discount_rate": rate, "discount": discount, "total": total,
            "problems": problems, "delivery_by": (OD.AS_OF + timedelta(days=int(dist["lead_days"]))).isoformat(), "can_submit": not problems}


@router.post("/ordering/quote")
def quote(body: QuoteIn):
    d = OD.account(body.distributor)
    if not d:
        raise HTTPException(404, "Unknown distributor.")
    return price_order(d, body.lines, OD.open_value(body.distributor))
