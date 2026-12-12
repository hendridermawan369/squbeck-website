"""SalesPulse demo: target vs actual, pipeline funnel and weighted forecast, rep, product and regional performance, and
customer retention for a facility-services company (12 reps, 4 regions). Read-only; stage probabilities come from the browser."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ..modules import datasets as DS
from . import demos

router = APIRouter(prefix="/api/v1/demos/salespulse", tags=["demos"])
OPEN_STAGES = ["Qualified", "Site survey", "Proposal sent", "Negotiation", "Verbal commit"]
DEFAULT_P = {"Qualified": 10, "Site survey": 25, "Proposal sent": 45, "Negotiation": 70, "Verbal commit": 90}
YTD = ("2026-01", "2026-09")


@lru_cache(maxsize=1)
def source():
    return ({r["rep_id"]: r for r in demos._rows("SELECT * FROM sp_reps")}, {c["customer_id"]: c for c in demos._rows("SELECT * FROM sp_customers")},
            demos._rows("SELECT * FROM sp_orders"), demos._rows("SELECT * FROM sp_targets"), demos._rows("SELECT * FROM sp_opportunities"))


def ytd(period: str) -> bool:
    return YTD[0] <= period <= YTD[1]


def win_rate(opps, since: str) -> float:
    closed = [o for o in opps if o["stage"] in ("Won", "Lost") and o["close_date"] >= since]
    return sum(o["stage"] == "Won" for o in closed) / (len(closed) or 1) * 100


@router.get("/overview")
def overview():
    reps, custs, orders, targets, opps = source()
    act = defaultdict(float)
    for o in orders:
        act[o["order_date"][:7]] += o["amount"]
    tgt = defaultdict(float)
    for t in targets:
        tgt[t["period"]] += t["target"]
    months = sorted({o["order_date"][:7] for o in orders})
    a_ytd = sum(v for k, v in act.items() if ytd(k))
    t_ytd = sum(v for k, v in tgt.items() if ytd(k))
    reg_a, reg_t = defaultdict(float), defaultdict(float)
    for o in orders:
        if ytd(o["order_date"][:7]):
            reg_a[reps[o["rep_id"]]["region"]] += o["amount"]
    for t in targets:
        if ytd(t["period"]):
            reg_t[reps[t["rep_id"]]["region"]] += t["target"]
    open_ = [o for o in opps if o["stage"] in OPEN_STAGES]
    weighted = sum(o["amount"] * DEFAULT_P[o["stage"]] / 100 for o in open_)
    return {"tiles": [DS.tile("Revenue year to date", DS.usd(a_ytd), "January–September 2026", "lime"),
                      DS.tile("Target attainment", f"{a_ytd / (t_ytd or 1) * 100:.1f}%", f"target {DS.usd(t_ytd)}", "warn" if a_ytd < t_ytd else ""),
                      DS.tile("Weighted pipeline", DS.usd(weighted), f"{len(open_)} open opportunities"),
                      DS.tile("Win rate, last 6 months", f"{win_rate(opps, (demos.as_of() - timedelta(days=182)).isoformat()):.0f}%", "won / (won + lost)")],
            "charts": [DS.bars("Revenue vs target by month (USD)", [date.fromisoformat(m + "-01").strftime("%b %y") for m in months],
                               [{"name": "Target", "values": [round(tgt[m]) for m in months]}, {"name": "Actual", "values": [round(act[m]) for m in months]}]),
                       DS.hbars("Attainment by region, year to date (%)", [{"label": k, "value": round(reg_a[k] / (reg_t[k] or 1) * 100, 1)} for k in sorted(reg_t)])]}


class ForecastIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    probabilities: dict[str, int] = Field(default_factory=lambda: dict(DEFAULT_P))
    stale_days: int = Field(21, ge=7, le=90)


@router.post("/pipeline")
def pipeline(body: ForecastIn):
    if set(body.probabilities) != set(OPEN_STAGES) or not all(0 <= v <= 100 for v in body.probabilities.values()):
        raise HTTPException(422, "Give a probability between 0 and 100 for each open stage.")
    reps, custs, orders, targets, opps = source()
    open_ = [o for o in opps if o["stage"] in OPEN_STAGES]
    months = ["2026-10", "2026-11", "2026-12", "2027-01+"]
    by_m = {m: 0.0 for m in months}
    for o in open_:
        m = o["close_date"][:7] if o["close_date"][:7] in by_m else "2027-01+"
        by_m[m] += o["amount"] * body.probabilities[o["stage"]] / 100
    q4_target = sum(t["target"] for t in targets if t["period"] in ("2026-10", "2026-11", "2026-12"))
    recurring_lines = ("Preventive maintenance contracts", "Spare parts")
    recurring = sum(o["amount"] for o in orders if o["product_line"] in recurring_lines and "2026-07" <= o["order_date"][:7] <= "2026-09")  # last 3 months
    q4_forecast = sum(by_m[m] for m in months[:3]) + recurring
    funnel = [{"label": s, "value": round(sum(o["amount"] for o in open_ if o["stage"] == s))} for s in OPEN_STAGES]
    cutoff = (demos.as_of() - timedelta(days=body.stale_days)).isoformat()
    stale = sorted([dict(o, customer=custs[o["customer_id"]]["customer_name"], rep=reps[o["rep_id"]]["rep_name"],
                         days_idle=(demos.as_of() - date.fromisoformat(o["last_activity"])).days, weighted=round(o["amount"] * body.probabilities[o["stage"]] / 100, 2))
                    for o in open_ if o["last_activity"] < cutoff], key=lambda o: -o["weighted"])
    lost = defaultdict(float)
    for o in opps:
        if o["stage"] == "Lost":
            lost[o["loss_reason"]] += o["amount"]
    return {"tiles": [DS.tile("Q4 forecast", DS.usd(q4_forecast), f"{DS.usd(recurring)} recurring + weighted pipeline", "lime"),
                      DS.tile("Q4 target", DS.usd(q4_target), f"gap {DS.usd(q4_target - q4_forecast)}", "warn" if q4_forecast < q4_target else ""),
                      DS.tile("Stale opportunities", f"{len(stale)}", f"no activity for {body.stale_days}+ days · {DS.usd(sum(o['weighted'] for o in stale))} weighted", "warn" if stale else ""),
                      DS.tile("Open pipeline", DS.usd(sum(o['amount'] for o in open_)), f"{len(open_)} opportunities, unweighted")],
            "recurring": round(recurring), "funnel": funnel, "by_month": [{"label": m.replace("2027-01+", "Jan 2027+"), "value": round(v)} for m, v in by_m.items()],
            "lost": [{"label": k, "value": round(v)} for k, v in sorted(lost.items(), key=lambda kv: -kv[1])], "stale": stale[:60]}


def ds_reps():
    reps, custs, orders, targets, opps = source()
    a, t = defaultdict(float), defaultdict(float)
    for o in orders:
        if ytd(o["order_date"][:7]):
            a[o["rep_id"]] += o["amount"]
    for x in targets:
        if ytd(x["period"]):
            t[x["rep_id"]] += x["target"]
    rows = []
    for rid, r in reps.items():
        mine = [o for o in opps if o["rep_id"] == rid]
        att = a[rid] / (t[rid] or 1) * 100
        rows.append({"rep_id": rid, "rep_name": r["rep_name"], "region": r["region"], "actual": round(a[rid], 2), "target": round(t[rid], 2),
                     "attainment": round(att, 1), "win_rate": round(win_rate(mine, "2026-01-01"), 1),
                     "pipeline": round(sum(o["amount"] for o in mine if o["stage"] in OPEN_STAGES), 2),
                     "customers": sum(1 for c in custs.values() if c["rep_id"] == rid),
                     "status": "Above target" if att >= 100 else "Within 10%" if att >= 90 else "Below target"})
    rows.sort(key=lambda r: -r["attainment"])
    tiles = [DS.tile("Reps at or above target", f"{sum(r['attainment'] >= 100 for r in rows)} of {len(rows)}", "year to date", "lime"),
             DS.tile("Best attainment", f"{rows[0]['attainment']:.0f}%", rows[0]["rep_name"]), DS.tile("Lowest attainment", f"{rows[-1]['attainment']:.0f}%", rows[-1]["rep_name"], "warn")]
    charts = [DS.hbars("Attainment by rep, year to date (%)", [{"label": r["rep_name"], "value": r["attainment"]} for r in rows]),
              DS.hbars("Open pipeline by rep (USD)", [{"label": r["rep_name"], "value": round(r["pipeline"])} for r in sorted(rows, key=lambda r: -r["pipeline"])])]
    cols = [DS.C("rep_name", "Rep"), DS.C("region", "Region"), DS.C("actual", "Actual", "money"), DS.C("target", "Target", "money"), DS.C("attainment", "Attainment %", "num"),
            DS.C("win_rate", "Win rate %", "num"), DS.C("pipeline", "Open pipeline", "money"), DS.C("customers", "Customers", "num"), DS.C("status", "Status", "status")]
    return rows, cols, tiles, charts, ("rep_name",), "region", "Region"


def ds_products():
    reps, custs, orders, _, _ = source()
    cur, prev = defaultdict(float), defaultdict(float)
    for o in orders:
        m = o["order_date"][:7]
        key = (o["product_line"], custs[o["customer_id"]]["region"])
        if "2026-04" <= m <= "2026-09":
            cur[key] += o["amount"]
        elif "2025-10" <= m <= "2026-03":
            prev[key] += o["amount"]
    rows = []
    for key in set(cur) | set(prev):
        g = (cur[key] - prev[key]) / prev[key] * 100 if prev[key] else None
        rows.append({"product_line": key[0], "region": key[1], "last_6m": round(cur[key], 2), "prior_6m": round(prev[key], 2),
                     "growth": round(g, 1) if g is not None else None, "status": "New" if g is None else "Growing" if g > 5 else "Declining" if g < -5 else "Flat"})
    rows.sort(key=lambda r: -r["last_6m"])
    line = defaultdict(float)
    for r in rows:
        line[r["product_line"]] += r["last_6m"]
    tiles = [DS.tile("Revenue, last 6 months", DS.usd(sum(r["last_6m"] for r in rows)), "April–September 2026", "lime"),
             DS.tile("vs prior 6 months", f"{(sum(r['last_6m'] for r in rows) / (sum(r['prior_6m'] for r in rows) or 1) - 1) * 100:+.1f}%", "October 2025–March 2026"),
             DS.tile("Declining combinations", f"{sum(r['status'] == 'Declining' for r in rows)}", "product line × region", "warn")]
    charts = [DS.hbars("Revenue by product line, last 6 months (USD)", [{"label": k, "value": round(v)} for k, v in sorted(line.items(), key=lambda kv: -kv[1])]),
              DS.hbars("Growth by region (%)", [{"label": reg, "value": round((sum(r["last_6m"] for r in rows if r["region"] == reg) / (sum(r["prior_6m"] for r in rows if r["region"] == reg) or 1) - 1) * 100, 1)}
                                               for reg in sorted({r["region"] for r in rows})])]
    cols = [DS.C("product_line", "Product line"), DS.C("region", "Region"), DS.C("last_6m", "Last 6 months", "money"), DS.C("prior_6m", "Prior 6 months", "money"),
            DS.C("growth", "Growth %", "num"), DS.C("status", "Trend", "status")]
    return rows, cols, tiles, charts, ("product_line", "region"), "region", "Region"


def ds_customers():
    reps, custs, orders, _, _ = source()
    by = defaultdict(list)
    for o in orders:
        by[o["customer_id"]].append(o)
    today = demos.as_of()
    rows = []
    for cid, c in custs.items():
        os_ = sorted(by.get(cid, []), key=lambda o: o["order_date"])
        last = date.fromisoformat(os_[-1]["order_date"]) if os_ else None
        first = date.fromisoformat(os_[0]["order_date"]) if os_ else None
        months_active = len({o["order_date"][:7] for o in os_})
        idle = (today - last).days if last else None
        if not os_:
            status = "No orders"
        elif first and (today - first).days <= 182:
            status = "New"
        elif idle > 150:
            status = "Lost"
        elif idle > 75 and months_active >= 3:
            status = "At risk"
        else:
            status = "Active"
        rows.append({"customer_id": cid, "customer_name": c["customer_name"], "segment": c["segment"], "region": c["region"], "rep": reps[c["rep_id"]]["rep_name"],
                     "orders": len(os_), "revenue_12m": round(sum(o["amount"] for o in os_), 2), "last_order": last.isoformat() if last else None,
                     "days_since": idle, "status": status})
    prior = {cid for cid, os_ in by.items() if any("2025-10" <= o["order_date"][:7] <= "2026-03" for o in os_)}
    kept = {cid for cid in prior if any("2026-04" <= o["order_date"][:7] <= "2026-09" for o in by[cid])}
    rows.sort(key=lambda r: ({"At risk": 0, "Lost": 1, "New": 2, "Active": 3, "No orders": 4}[r["status"]], -r["revenue_12m"]))
    risk = [r for r in rows if r["status"] == "At risk"]
    tiles = [DS.tile("Customer retention", f"{len(kept) / (len(prior) or 1) * 100:.1f}%", "ordered in both half-years", "lime"),
             DS.tile("At risk", f"{len(risk)}", f"{DS.usd(sum(r['revenue_12m'] for r in risk))} revenue in 12 months", "warn"),
             DS.tile("Lost", f"{sum(r['status'] == 'Lost' for r in rows)}", "no order for 150+ days"), DS.tile("New", f"{sum(r['status'] == 'New' for r in rows)}", "first order in the last 6 months")]
    charts = [DS.hbars("Customers by status", DS.by(rows, "status")), DS.hbars("At-risk revenue by rep (USD)", DS.by(risk, "rep", "revenue_12m"), "warn")]
    cols = [DS.C("customer_name", "Customer"), DS.C("segment", "Segment"), DS.C("region", "Region"), DS.C("rep", "Rep"), DS.C("orders", "Orders", "num"),
            DS.C("revenue_12m", "Revenue 12 m", "money"), DS.C("last_order", "Last order", "date"), DS.C("days_since", "Days since", "num"), DS.C("status", "Status", "status")]
    return rows, cols, tiles, charts, ("customer_name", "rep"), "segment", "Segment"


VIEWS = {"reps": ds_reps, "products": ds_products, "customers": ds_customers}


@router.get("/{view}")
def view(view: str, group: str | None = None, q: str | None = None, status: str | None = None,
         page: int = Query(1, ge=1, le=2000), size: int = Query(15, ge=5, le=100)):
    if view not in VIEWS:
        raise HTTPException(404, "Unknown view.")
    rows, cols, tiles, charts, qk, gk, gl = VIEWS[view]()
    return DS.serve(rows, cols, tiles, charts, page=page, size=size, q=q, q_keys=qk, status=status, group=group, group_key=gk, group_label=gl)
