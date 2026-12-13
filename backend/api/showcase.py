"""Read-only APIs for the Events and Distributor Ordering demos. Synthetic data; nothing is stored server-side."""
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
@lru_cache(maxsize=1)
def _products():
    return {p["sku"]: p for p in demos._rows("SELECT * FROM ec_products")}


@lru_cache(maxsize=1)
def _distributors():
    return {d["code"]: d for d in demos._rows("SELECT * FROM ec_distributors")}


PRODUCT_TYPES = ["Air freshener", "Baby lotion", "Bar soap", "Bathroom cleaner", "Biscuits", "Body wash", "Canned sardines", "Chili sauce", "Conditioner",
                 "Cooking oil", "Deodorant roll-on", "Detergent powder", "Dishwashing liquid", "Fabric softener", "Face wash", "Floor cleaner", "Garbage bags",
                 "Glass cleaner", "Hair oil", "Hand soap", "Insect spray", "Instant coffee", "Instant noodles", "Liquid detergent", "Mineral water", "Rice crackers",
                 "Sanitary pads", "Shampoo", "Sweet soy sauce", "Sweetened condensed milk", "Tea bags", "Tissue box", "Toilet cleaner", "Toothpaste", "Wafer"]


def product_type(name: str) -> str:
    return next((t for t in sorted(PRODUCT_TYPES, key=len, reverse=True) if name.startswith(t)), "Other")


@router.get("/ordering/catalog")
def catalog(category: str | None = None, q: str | None = None, sort: str = Query("name", pattern="^(featured|name|price|stock)$"),
            type: str | None = Query(None, max_length=40), in_stock: bool = False,
            page: int = Query(1, ge=1, le=100), size: int = Query(24, ge=6, le=60)):
    rows = [{**p, "type": product_type(p["name"])} for p in _products().values()]
    if category:
        rows = [p for p in rows if p["category"] == category]
    types = Counter(p["type"] for p in rows)
    if type:
        rows = [p for p in rows if p["type"] == type]
    if in_stock:
        rows = [p for p in rows if p["available_units"] >= p["min_order"]]
    if q:
        ql = q.lower().strip()[:60]
        rows = [p for p in rows if ql in (p["name"] + " " + p["brand"] + " " + p["sku"]).lower()]
    rows.sort(key={"featured": lambda p: zlib.crc32(p["sku"].encode()), "name": lambda p: p["name"], "price": lambda p: p["price"],
                   "stock": lambda p: -p["available_units"]}[sort])
    start = (page - 1) * size
    return {"categories": sorted({p["category"] for p in _products().values()}),
            "category_counts": dict(Counter(p["category"] for p in _products().values())),
            "types": [{"label": k, "count": v} for k, v in sorted(types.items())],
            "total": len(rows), "page": page, "size": size, "items": rows[start:start + size]}


@router.get("/ordering/distributors")
def distributors():
    return {"items": sorted(_distributors().values(), key=lambda d: d["name"])}


@router.get("/ordering/orders")
def order_history(distributor: str):
    if distributor not in _distributors():
        raise HTTPException(404, "Unknown distributor.")
    rows = demos._rows("SELECT * FROM ec_orders WHERE distributor_code = ? ORDER BY order_date DESC LIMIT 40", (distributor,))
    p = _products()
    return {"items": [{**r, "name": p.get(r["sku"], {}).get("name", r["sku"])} for r in rows],
            "open_value": round(sum(r["value"] for r in rows if r["status"] != "Delivered"), 2)}


class Line(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str
    quantity: int = Field(ge=1, le=100000)


class QuoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    distributor: str
    lines: list[Line] = Field(min_length=1, max_length=60)


def price_order(dist: dict, lines: list[Line], open_value: float) -> dict:
    """Server-side order rules: multiples of the minimum order quantity, stock, volume discount, credit limit."""
    prods, out, problems = _products(), [], []
    for ln in lines:
        p = prods.get(ln.sku)
        if not p:
            problems.append(f"{ln.sku}: unknown product"); continue
        if ln.quantity % p["min_order"]:
            problems.append(f"{p['name']}: order in multiples of {p['min_order']}")
        if ln.quantity > p["available_units"]:
            problems.append(f"{p['name']}: only {p['available_units']} units available")
        out.append({"sku": p["sku"], "name": p["name"], "quantity": ln.quantity, "unit_price": p["price"], "amount": round(p["price"] * ln.quantity, 2)})
    subtotal = round(sum(x["amount"] for x in out), 2)
    discount = round(subtotal * (0.03 if subtotal >= 5000 else 0.015 if subtotal >= 2000 else 0), 2)
    total = round(subtotal - discount, 2)
    if open_value + total > dist["credit_limit"]:
        problems.append(f"Order would exceed the credit limit (USD {dist['credit_limit']:,.0f}; open orders USD {open_value:,.0f})")
    return {"lines": out, "subtotal": subtotal, "discount": discount, "total": total, "problems": problems,
            "delivery_by": (demos.as_of() + timedelta(days=int(dist["lead_days"]))).isoformat(), "can_submit": not problems}


@router.post("/ordering/quote")
def quote(body: QuoteIn):
    d = _distributors().get(body.distributor)
    if not d:
        raise HTTPException(404, "Unknown distributor.")
    return price_order(d, body.lines, order_history(body.distributor)["open_value"])
