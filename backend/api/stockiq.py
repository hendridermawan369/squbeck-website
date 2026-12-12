"""StockIQ demo: multi-warehouse stock for an FMCG distributor (150 SKUs x 3 DCs). Valuation and ageing from FIFO cost
layers, ABC/XYZ classes, safety stock and reorder points from 26 weeks of demand, transfers before purchases, and
cycle-count reconciliation. Read-only; planning parameters come from the browser."""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import date
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ..modules import datasets as DS
from . import demos

router = APIRouter(prefix="/api/v1/demos/stockiq", tags=["demos"])
Z = {90: 1.2816, 95: 1.6449, 97: 1.8808, 98: 2.0537, 99: 2.3263}
AGE = ["0–30 days", "31–90 days", "91–180 days", "Over 180 days"]


@lru_cache(maxsize=1)
def source():
    prods = {p["sku"]: p for p in demos._rows("SELECT * FROM si_products")}
    whs = {w["warehouse_id"]: w for w in demos._rows("SELECT * FROM si_warehouses")}
    dem = defaultdict(list)
    for r in demos._rows("SELECT * FROM si_weekly_demand ORDER BY week_start"):
        dem[(r["sku"], r["warehouse_id"])].append(r["quantity"])
    layers = demos._rows("SELECT * FROM si_layers")
    pos = defaultdict(int)
    for p in demos._rows("SELECT * FROM si_open_pos"):
        pos[(p["sku"], p["warehouse_id"])] += p["quantity"]
    return prods, whs, dem, layers, pos, demos._rows("SELECT * FROM si_counts")


def age_bucket(received: str) -> str:
    d = (demos.as_of() - date.fromisoformat(received)).days
    return AGE[0] if d <= 30 else AGE[1] if d <= 90 else AGE[2] if d <= 180 else AGE[3]


def on_hand() -> dict:
    _, _, _, layers, _, _ = source()
    q, v = defaultdict(int), defaultdict(float)
    for lay in layers:
        q[(lay["sku"], lay["warehouse_id"])] += lay["quantity"]
        v[(lay["sku"], lay["warehouse_id"])] += lay["quantity"] * lay["unit_cost"]
    return {"qty": q, "value": v}


@router.get("/overview")
def overview():
    prods, whs, dem, layers, _, counts = source()
    val_wh, val_age = defaultdict(float), defaultdict(float)
    for lay in layers:
        val_wh[whs[lay["warehouse_id"]]["warehouse_name"]] += lay["quantity"] * lay["unit_cost"]
        val_age[age_bucket(lay["received_date"])] += lay["quantity"] * lay["unit_cost"]
    total = sum(val_wh.values())
    weekly_cost = sum(statistics.mean(v) * prods[k[0]]["std_cost"] for k, v in dem.items())
    acc = sum(1 for c in counts if abs(c["counted_qty"] - c["system_qty"]) <= max(1, c["system_qty"] * 0.02)) / (len(counts) or 1) * 100
    dead = sum(v for k, v in on_hand()["value"].items() if sum(dem[k][-13:]) == 0)
    return {"tiles": [DS.tile("Stock value", DS.usd(total), f"{len(prods)} SKUs in {len(whs)} distribution centers", "lime"),
                      DS.tile("Weeks of cover", f"{total / (weekly_cost or 1):.1f}", "stock value / average weekly cost of sales"),
                      DS.tile("Older than 180 days", DS.usd(val_age[AGE[3]]), f"{val_age[AGE[3]] / (total or 1) * 100:.1f}% of stock value", "warn"),
                      DS.tile("Count accuracy", f"{acc:.1f}%", "counts within ±2% of the system", "warn" if acc < 95 else ""),
                      DS.tile("No movement in 13 weeks", DS.usd(dead), "dead stock to clear", "warn" if dead else "")],
            "charts": [DS.hbars("Stock value by distribution center (USD)", [{"label": k, "value": round(v)} for k, v in sorted(val_wh.items(), key=lambda kv: -kv[1])]),
                       DS.hbars("Stock value by age (USD)", [{"label": a, "value": round(val_age[a])} for a in AGE])]}


class PlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_level: int = Field(95)
    review_weeks: int = Field(2, ge=1, le=8)
    abc_a: int = Field(80, ge=50, le=90)
    abc_b: int = Field(95, ge=85, le=99)


def plan_rows(body: PlanIn) -> tuple[list[dict], dict]:
    if body.service_level not in Z:
        raise HTTPException(422, "Service level must be 90, 95, 97, 98 or 99.")
    if body.abc_b <= body.abc_a:
        raise HTTPException(422, "The B threshold must be above the A threshold.")
    prods, whs, dem, _, pos, _ = source()
    oh = on_hand()["qty"]
    annual = defaultdict(float)
    for (sku, _), v in dem.items():
        annual[sku] += sum(v) * 2 * prods[sku]["std_cost"]
    ranked = sorted(annual.items(), key=lambda kv: -kv[1])
    tot, run, abc = sum(annual.values()) or 1, 0.0, {}
    for sku, v in ranked:
        run += v
        abc[sku] = "A" if run / tot * 100 <= body.abc_a else "B" if run / tot * 100 <= body.abc_b else "C"
    z = Z[body.service_level]
    rows = []
    for (sku, wh), hist in dem.items():
        mean = statistics.mean(hist)
        sd = statistics.pstdev(hist)
        cv = sd / mean if mean else None
        xyz = "Z" if cv is None or cv >= 1 else "Y" if cv >= 0.5 else "X"
        lead_w = whs[wh]["lead_days"] / 7
        safety = z * sd * math.sqrt(lead_w + body.review_weeks)
        rop = mean * lead_w + safety
        mx = rop + mean * body.review_weeks
        position = oh[(sku, wh)] + pos[(sku, wh)]
        rows.append({"sku": sku, "name": prods[sku]["name"], "warehouse_id": wh, "warehouse": whs[wh]["warehouse_name"], "abc": abc[sku], "xyz": xyz,
                     "class": abc[sku] + xyz, "weekly": round(mean, 1), "cv": round(cv, 2) if cv is not None else None, "safety": math.ceil(safety),
                     "rop": math.ceil(rop), "max": math.ceil(mx), "on_hand": oh[(sku, wh)], "on_order": pos[(sku, wh)], "position": position,
                     "cover_weeks": round(oh[(sku, wh)] / mean, 1) if mean else None, "unit_cost": prods[sku]["std_cost"]})
    # transfers first: a DC below its reorder point takes stock that another DC holds above its maximum
    by_sku = defaultdict(list)
    for r in rows:
        by_sku[r["sku"]].append(r)
    transfers = []
    for sku, rs in by_sku.items():
        for need in sorted([r for r in rs if r["position"] < r["rop"]], key=lambda r: r["position"] - r["rop"]):
            short = need["max"] - need["position"]
            for donor in sorted(rs, key=lambda r: -(r["on_hand"] - r["max"])):
                spare = donor["on_hand"] - donor["max"]
                if donor is need or spare <= 0 or short <= 0:
                    continue
                qty = min(spare, short)
                transfers.append({"sku": sku, "name": need["name"], "from": donor["warehouse"], "to": need["warehouse"], "quantity": qty,
                                  "value": round(qty * need["unit_cost"], 2)})
                donor["on_hand"] -= qty; donor["position"] -= qty
                need["position"] += qty; short -= qty
    for r in rows:
        r["order_qty"] = max(0, r["max"] - r["position"]) if r["position"] < r["rop"] else 0
        r["order_value"] = round(r["order_qty"] * r["unit_cost"], 2)
        r["excess"] = max(0, r["on_hand"] - r["max"] * 2) if r["weekly"] else r["on_hand"]
        r["status"] = "Order" if r["order_qty"] else "Excess" if r["excess"] else "Below reorder point" if r["position"] < r["rop"] else "OK"
    matrix = {f"{a}{x}": {"count": 0, "value": 0.0} for a in "ABC" for x in "XYZ"}
    seen = set()
    for r in rows:
        if r["sku"] in seen:
            continue
        seen.add(r["sku"])
        key = r["abc"] + max((q["xyz"] for q in by_sku[r["sku"]]), key="XYZ".index)
        matrix[key]["count"] += 1
        matrix[key]["value"] += annual[r["sku"]]
    return rows, {"transfers": transfers, "matrix": matrix}


@router.post("/plan")
def plan(body: PlanIn):
    rows, extra = plan_rows(body)
    orders = [r for r in rows if r["order_qty"]]
    return {"tiles": [DS.tile("Purchase proposals", f"{len(orders)}", DS.usd(sum(r['order_value'] for r in orders)), "lime"),
                      DS.tile("Transfers between DCs", f"{len(extra['transfers'])}", DS.usd(sum(t['value'] for t in extra['transfers'])) + " moved instead of bought"),
                      DS.tile("Below reorder point", f"{sum(r['position'] < r['rop'] for r in rows)}", "after transfers and open orders", "warn"),
                      DS.tile("Excess positions", f"{sum(r['status'] == 'Excess' for r in rows)}", "more than twice the maximum")],
            "rows": sorted(rows, key=lambda r: ({"Order": 0, "Below reorder point": 1, "Excess": 2, "OK": 3}[r["status"]], r["sku"])),
            "transfers": extra["transfers"], "matrix": {k: {"count": v["count"], "value": round(v["value"])} for k, v in extra["matrix"].items()}}


def ds_ageing():
    prods, whs, dem, layers, _, _ = source()
    rows = []
    for lay in layers:
        k = (lay["sku"], lay["warehouse_id"])
        rows.append({**lay, "name": prods[lay["sku"]]["name"], "warehouse": whs[lay["warehouse_id"]]["warehouse_name"], "value": round(lay["quantity"] * lay["unit_cost"], 2),
                     "age_days": (demos.as_of() - date.fromisoformat(lay["received_date"])).days, "status": age_bucket(lay["received_date"]),
                     "moving": "No movement 13 weeks" if sum(dem[k][-13:]) == 0 else "Moving"})
    rows.sort(key=lambda r: -r["age_days"])
    old = [r for r in rows if r["status"] == AGE[3]]
    tiles = [DS.tile("Cost layers", f"{len(rows)}", "FIFO receipts still on hand", "lime"), DS.tile("Over 180 days", DS.usd(sum(r["value"] for r in old)), f"{len(old)} layers", "warn"),
             DS.tile("Not moving", DS.usd(sum(r["value"] for r in rows if r["moving"] != "Moving")), "no issues in 13 weeks", "warn")]
    charts = [DS.hbars("Value by age (USD)", [{"label": a, "value": round(sum(r["value"] for r in rows if r["status"] == a))} for a in AGE]),
              DS.hbars("Old stock by category (USD)", DS.by([dict(r, category=prods[r["sku"]]["category"]) for r in old], "category", "value"), "warn")]
    cols = [DS.C("sku", "SKU"), DS.C("name", "Product"), DS.C("warehouse", "DC"), DS.C("received_date", "Received", "date"), DS.C("age_days", "Age (days)", "num"),
            DS.C("quantity", "Units", "num"), DS.C("value", "Value", "money"), DS.C("moving", "Movement"), DS.C("status", "Age", "status")]
    return rows, cols, tiles, charts, ("sku", "name"), "warehouse", "Distribution center"


def ds_counts():
    prods, whs, _, _, _, counts = source()
    rows = []
    for c in counts:
        var = c["counted_qty"] - c["system_qty"]
        tol = max(1, c["system_qty"] * 0.02)
        rows.append({**c, "name": prods[c["sku"]]["name"], "warehouse": whs[c["warehouse_id"]]["warehouse_name"], "variance": var,
                     "variance_value": round(var * c["unit_cost"], 2), "status": "Within tolerance" if abs(var) <= tol else "Investigate" if abs(var) * c["unit_cost"] > 25 else "Adjust"})
    rows.sort(key=lambda r: r["variance_value"])
    tiles = [DS.tile("Counts in the last 60 days", f"{len(rows)}", "cycle counts", "lime"),
             DS.tile("Accuracy", f"{sum(r['status'] == 'Within tolerance' for r in rows) / (len(rows) or 1) * 100:.1f}%", "within ±2%"),
             DS.tile("Net variance", DS.usd(sum(r["variance_value"] for r in rows), 2), "counted − system, at cost", "warn"),
             DS.tile("To investigate", f"{sum(r['status'] == 'Investigate' for r in rows)}", "variance above USD 25", "warn")]
    charts = [DS.hbars("Counts by result", DS.by(rows, "status")), DS.hbars("Variance value by DC (USD)", DS.by(rows, "warehouse", "variance_value"))]
    cols = [DS.C("count_id", "Count"), DS.C("count_date", "Date", "date"), DS.C("sku", "SKU"), DS.C("name", "Product"), DS.C("warehouse", "DC"), DS.C("system_qty", "System", "num"),
            DS.C("counted_qty", "Counted", "num"), DS.C("variance", "Variance", "num"), DS.C("variance_value", "Value", "money"), DS.C("status", "Result", "status")]
    return rows, cols, tiles, charts, ("sku", "name"), "warehouse", "Distribution center"


VIEWS = {"ageing": ds_ageing, "counts": ds_counts}


@router.get("/{view}")
def view(view: str, group: str | None = None, q: str | None = None, status: str | None = None,
         page: int = Query(1, ge=1, le=2000), size: int = Query(15, ge=5, le=100)):
    if view not in VIEWS:
        raise HTTPException(404, "Unknown view.")
    rows, cols, tiles, charts, qk, gk, gl = VIEWS[view]()
    return DS.serve(rows, cols, tiles, charts, page=page, size=size, q=q, q_keys=qk, status=status, group=group, group_key=gk, group_label=gl)
