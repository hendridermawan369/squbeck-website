"""FinSight demo: cash position, 13-week cash forecast with scenarios, receivables and payables aging, budget vs actual,
and the month-end close checklist. One synthetic engineering-services company; read-only store."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ..modules import datasets as DS
from . import demos

router = APIRouter(prefix="/api/v1/demos/finsight", tags=["demos"])
BUCKETS = ["Not yet due", "1–30 days", "31–60 days", "61–90 days", "Over 90 days"]


@lru_cache(maxsize=None)
def t(name: str) -> list[dict]:
    if name not in {"fn_accounts", "fn_cash_daily", "fn_customers", "fn_ar_invoices", "fn_ap_bills", "fn_budget", "fn_close_tasks"}:
        raise HTTPException(404)
    return demos._rows(f"SELECT * FROM {name}")  # allow-listed name


def today() -> date:
    return demos.as_of()


def bucket(due: str) -> str:
    d = (today() - date.fromisoformat(due)).days
    return BUCKETS[0] if d <= 0 else BUCKETS[1] if d <= 30 else BUCKETS[2] if d <= 60 else BUCKETS[3] if d <= 90 else BUCKETS[4]


def cash_on(day: str) -> dict[str, float]:
    return {r["account_id"]: r["closing_balance"] for r in t("fn_cash_daily") if r["balance_date"] == day}


@router.get("/summary")
def summary():
    now = cash_on(today().isoformat())
    prev = cash_on((today() - timedelta(days=30)).isoformat())
    total, before = sum(now.values()), sum(prev.values())
    ar_open = [r for r in t("fn_ar_invoices") if not r["paid_date"]]
    ap_open = [r for r in t("fn_ap_bills") if not r["paid_date"]]
    start90 = (today() - timedelta(days=90)).isoformat()
    sales90 = sum(r["amount"] for r in t("fn_ar_invoices") if r["invoice_date"] > start90)
    buy90 = sum(r["amount"] for r in t("fn_ap_bills") if r["bill_date"] > start90)
    ytd = [b for b in t("fn_budget") if b["period"] <= today().strftime("%Y-%m")]
    used = sum(b["actual"] or 0 for b in ytd) / (sum(b["budget"] for b in ytd) or 1) * 100
    weekly = defaultdict(float)
    for r in t("fn_cash_daily"):
        d = date.fromisoformat(r["balance_date"])
        if d.weekday() == 4 or d == today():
            weekly[r["balance_date"]] += r["closing_balance"]
    labels = sorted(weekly)
    names = {a["account_id"]: a["account_name"] for a in t("fn_accounts")}
    return {"tiles": [DS.tile("Cash today", DS.usd(total), f"{'+' if total >= before else '−'}{DS.usd(abs(total - before))} vs 30 days ago", "lime"),
                      DS.tile("Receivables open", DS.usd(sum(r['amount'] for r in ar_open)), f"DSO {sum(r['amount'] for r in ar_open) / (sales90 or 1) * 90:.0f} days"),
                      DS.tile("Payables open", DS.usd(sum(r['amount'] for r in ap_open)), f"DPO {sum(r['amount'] for r in ap_open) / (buy90 or 1) * 90:.0f} days"),
                      DS.tile("Budget used to date", f"{used:.1f}%", "of the January–September budget", "warn" if used > 100 else "")],
            "charts": [DS.area("Total cash, Friday closing (USD)", [date.fromisoformat(d).strftime("%d %b") for d in labels], [{"name": "Cash", "values": [round(weekly[d]) for d in labels]}]),
                       DS.hbars("Cash by account (USD)", [{"label": names[k], "value": round(v)} for k, v in sorted(now.items(), key=lambda kv: -kv[1])])],
            "as_of": today().isoformat()}


class ForecastIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    collection_delay_days: int = Field(0, ge=-15, le=60)
    defer_payables_days: int = Field(0, ge=0, le=30)
    min_cash: float = Field(2_500_000, ge=0, le=20_000_000)
    include_run_rate: bool = True


@router.post("/forecast")
def forecast(body: ForecastIn):
    """13 weeks from the day after the data date. Open receivables arrive at due date + the customer's usual delay + the
    scenario delay; open payables leave at due date + deferral; payroll on the 24th and tax on the 12th of each month;
    new business at the trailing 12-week run-rate once current invoices would have been collected."""
    start = today() + timedelta(days=1)
    weeks = [(start + timedelta(days=7 * i), start + timedelta(days=7 * i + 6)) for i in range(13)]
    late = {c["customer_id"]: c["avg_days_late"] for c in t("fn_customers")}
    terms = {c["customer_id"]: c["terms_days"] for c in t("fn_customers")}
    flows = [defaultdict(float) for _ in weeks]

    def put(day: date, key: str, amount: float):
        for i, (a, b) in enumerate(weeks):
            if a <= day <= b:
                flows[i][key] += amount
                return
        if day < start:
            flows[0][key] += amount  # overdue items assumed to land in week 1

    for r in t("fn_ar_invoices"):
        if not r["paid_date"]:
            put(date.fromisoformat(r["due_date"]) + timedelta(days=late[r["customer_id"]] + body.collection_delay_days), "in_ar", r["amount"])
    for r in t("fn_ap_bills"):
        if not r["paid_date"]:
            put(date.fromisoformat(r["due_date"]) + timedelta(days=body.defer_payables_days), "out_ap", r["amount"])
    m = start.replace(day=1)
    for _ in range(4):
        put(m.replace(day=24), "out_payroll", 720_000)
        put(m.replace(day=12), "out_tax", 160_000)
        m = (m + timedelta(days=32)).replace(day=1)
    trail = today() - timedelta(days=84)
    run_in = sum(r["amount"] for r in t("fn_ar_invoices") if r["paid_date"] and r["paid_date"] > trail.isoformat()) / 12
    run_out = sum(r["amount"] for r in t("fn_ap_bills") if r["paid_date"] and r["paid_date"] > trail.isoformat()) / 12
    lag_in = int((sum(terms.values()) / len(terms) + sum(late.values()) / len(late) + body.collection_delay_days) // 7) + 1
    lag_out = int((30 + body.defer_payables_days) // 7) + 1
    if body.include_run_rate:
        for i in range(13):
            if i >= lag_in:
                flows[i]["in_run"] += run_in
            if i >= lag_out:
                flows[i]["out_run"] += run_out
    opening = sum(cash_on(today().isoformat()).values())
    rows, bal = [], opening
    for (a, b), f in zip(weeks, flows):
        inflow = f["in_ar"] + f["in_run"]
        outflow = f["out_ap"] + f["out_payroll"] + f["out_tax"] + f["out_run"]
        close = bal + inflow - outflow
        rows.append({"week": f"{a:%d %b} – {b:%d %b}", "opening": round(bal), "in_ar": round(f["in_ar"]), "in_run": round(f["in_run"]),
                     "out_ap": round(f["out_ap"]), "out_payroll": round(f["out_payroll"]), "out_tax": round(f["out_tax"]), "out_run": round(f["out_run"]),
                     "closing": round(close), "status": "Below minimum" if close < body.min_cash else "OK"})
        bal = close
    low = min(rows, key=lambda r: r["closing"])
    return {"weeks": rows, "opening": round(opening), "closing": rows[-1]["closing"], "lowest": low, "breaches": [r["week"] for r in rows if r["status"] != "OK"],
            "assumptions": {"run_rate_in": round(run_in), "run_rate_out": round(run_out), "run_rate_in_from_week": lag_in + 1 if body.include_run_rate else None,
                            "payroll": 720_000, "tax": 160_000}}


def ds_receivables():
    rows = [dict(r, bucket=bucket(r["due_date"]), days_past_due=max(0, (today() - date.fromisoformat(r["due_date"])).days)) for r in t("fn_ar_invoices") if not r["paid_date"]]
    for r in rows:
        r["status"] = r["bucket"]
    late = {c["customer_name"]: c["avg_days_late"] for c in t("fn_customers")}
    od = [r for r in rows if r["days_past_due"] > 0]
    tiles = [DS.tile("Open receivables", DS.usd(sum(r["amount"] for r in rows)), f"{len(rows)} invoices", "lime"),
             DS.tile("Overdue", DS.usd(sum(r["amount"] for r in od)), f"{len(od)} invoices", "warn"),
             DS.tile("Over 90 days", DS.usd(sum(r["amount"] for r in rows if r["bucket"] == BUCKETS[4])), "provision review"),
             DS.tile("Slowest payer", max(late, key=late.get), f"usually {max(late.values())} days after due date")]
    charts = [DS.hbars("Open receivables by age (USD)", [{"label": b, "value": round(sum(r["amount"] for r in rows if r["bucket"] == b))} for b in BUCKETS]),
              DS.hbars("Overdue by customer (USD)", DS.by(od, "customer_name", "amount", top=8), "warn")]
    for r in rows:
        r["usual_delay"] = late[r["customer_name"]]
    rows.sort(key=lambda r: -r["days_past_due"])
    cols = [DS.C("invoice_id", "Invoice"), DS.C("customer_name", "Customer"), DS.C("invoice_date", "Invoiced", "date"), DS.C("due_date", "Due", "date"),
            DS.C("days_past_due", "Days past due", "num"), DS.C("usual_delay", "Usual delay (d)", "num"), DS.C("amount", "Amount", "money"), DS.C("status", "Age", "status")]
    return rows, cols, tiles, charts, ("invoice_id", "customer_name"), "customer_name", "Customer"


def ds_payables():
    rows = [dict(r, status=bucket(r["due_date"]), days_past_due=max(0, (today() - date.fromisoformat(r["due_date"])).days),
                 due_in=(date.fromisoformat(r["due_date"]) - today()).days) for r in t("fn_ap_bills") if not r["paid_date"]]
    nxt = [r for r in rows if 0 <= r["due_in"] <= 14]
    tiles = [DS.tile("Open payables", DS.usd(sum(r["amount"] for r in rows)), f"{len(rows)} bills", "lime"),
             DS.tile("Due in the next 14 days", DS.usd(sum(r["amount"] for r in nxt)), f"{len(nxt)} bills"),
             DS.tile("Overdue", DS.usd(sum(r["amount"] for r in rows if r["days_past_due"] > 0)), "late fees and supplier risk", "warn"),
             DS.tile("Suppliers", f"{len({r['supplier_name'] for r in rows})}", "with open bills")]
    charts = [DS.hbars("Open payables by age (USD)", [{"label": b, "value": round(sum(r["amount"] for r in rows if r["status"] == b))} for b in BUCKETS]),
              DS.hbars("Open payables by cost center (USD)", DS.by(rows, "cost_center", "amount"))]
    rows.sort(key=lambda r: r["due_date"])
    cols = [DS.C("bill_id", "Bill"), DS.C("supplier_name", "Supplier"), DS.C("cost_center", "Cost center"), DS.C("bill_date", "Billed", "date"), DS.C("due_date", "Due", "date"),
            DS.C("due_in", "Due in (d)", "num"), DS.C("amount", "Amount", "money"), DS.C("status", "Age", "status")]
    return rows, cols, tiles, charts, ("bill_id", "supplier_name"), "supplier_name", "Supplier"


def ds_budget():
    ym = today().strftime("%Y-%m")
    agg = defaultdict(lambda: {"budget_ytd": 0.0, "actual_ytd": 0.0, "budget_fy": 0.0, "committed": 0.0})
    for b in t("fn_budget"):
        k = (b["cost_center"], b["account_code"], b["account_name"])
        a = agg[k]
        a["budget_fy"] += b["budget"]
        a["committed"] += b["committed"] or 0
        if b["period"] <= ym:
            a["budget_ytd"] += b["budget"]; a["actual_ytd"] += b["actual"] or 0
    rows = []
    for (cc, code, acc), a in agg.items():
        var = a["actual_ytd"] - a["budget_ytd"]
        pct = round(var / (a["budget_ytd"] or 1) * 100, 1)
        rows.append({"cost_center": cc, "account_code": code, "account_name": acc, "budget_ytd": round(a["budget_ytd"], 2), "actual_ytd": round(a["actual_ytd"], 2),
                     "variance": round(var, 2), "variance_pct": round(pct, 1), "committed": round(a["committed"], 2), "budget_fy": round(a["budget_fy"], 2),
                     "remaining": round(a["budget_fy"] - a["actual_ytd"] - a["committed"], 2),
                     "status": "Over budget" if pct > 5 else "Watch" if pct > 0 else "Within budget"})
    over = [r for r in rows if r["status"] == "Over budget"]
    cc = defaultdict(float)
    for r in rows:
        cc[r["cost_center"]] += r["variance"]
    tiles = [DS.tile("Budget to date", DS.usd(sum(r["budget_ytd"] for r in rows)), "January–September 2026", "lime"),
             DS.tile("Actual to date", DS.usd(sum(r["actual_ytd"] for r in rows)), f"variance {DS.usd(sum(r['variance'] for r in rows))}"),
             DS.tile("Lines over budget", f"{len(over)}", "more than 5% above budget", "warn"),
             DS.tile("Committed, not yet spent", DS.usd(sum(r["committed"] for r in rows)), "open purchase orders, Q4")]
    charts = [DS.hbars("Variance by cost center (USD, + is overspend)", [{"label": k, "value": round(v)} for k, v in sorted(cc.items(), key=lambda kv: -kv[1])], "invert"),
              DS.hbars("Largest overspends (USD)", [{"label": f"{r['cost_center']} · {r['account_name']}", "value": round(r["variance"])} for r in sorted(over, key=lambda r: -r["variance"])[:6]], "warn")]
    rows.sort(key=lambda r: -r["variance_pct"])
    cols = [DS.C("cost_center", "Cost center"), DS.C("account_code", "Account"), DS.C("account_name", "Name"), DS.C("budget_ytd", "Budget to date", "money"),
            DS.C("actual_ytd", "Actual to date", "money"), DS.C("variance", "Variance", "money"), DS.C("variance_pct", "Variance %", "num"),
            DS.C("committed", "Committed", "money"), DS.C("remaining", "Left for the year", "money"), DS.C("status", "Status", "status")]
    return rows, cols, tiles, charts, ("account_code", "account_name", "cost_center"), "cost_center", "Cost center"


def ds_close():
    rows = t("fn_close_tasks")
    done = sum(r["status"] == "Done" for r in rows)
    tiles = [DS.tile("Close progress", f"{done / len(rows) * 100:.0f}%", f"{done} of {len(rows)} tasks done · September 2026", "lime"),
             DS.tile("In review", f"{sum(r['status'] == 'In review' for r in rows)}", "evidence submitted"),
             DS.tile("Blocked", f"{sum(r['status'] == 'Blocked' for r in rows)}", "need a decision", "warn"),
             DS.tile("Due by workday 3", f"{sum(r['due_workday'] <= 3 and r['status'] != 'Done' for r in rows)} open", "bank, payroll, accruals")]
    charts = [DS.hbars("Tasks by status", DS.by(rows, "status")),
              DS.bars("Tasks by due workday", [f"WD{i}" for i in range(2, 8)], [{"name": "Done", "values": [sum(r["due_workday"] == i and r["status"] == "Done" for r in rows) for i in range(2, 8)]},
                                                                           {"name": "Not done", "values": [sum(r["due_workday"] == i and r["status"] != "Done" for r in rows) for i in range(2, 8)]}])]
    cols = [DS.C("task_id", "Task"), DS.C("task", "Description"), DS.C("owner_role", "Owner"), DS.C("due_workday", "Due (workday)", "num"), DS.C("evidence_ref", "Evidence"), DS.C("status", "Status", "status")]
    return rows, cols, tiles, charts, ("task", "owner_role"), "owner_role", "Owner"


VIEWS = {"receivables": ds_receivables, "payables": ds_payables, "budget": ds_budget, "close": ds_close}


@router.get("/{view}")
def view(view: str, group: str | None = None, q: str | None = None, status: str | None = None,
         page: int = Query(1, ge=1, le=2000), size: int = Query(15, ge=5, le=100)):
    if view not in VIEWS:
        raise HTTPException(404, "Unknown view.")
    rows, cols, tiles, charts, qk, gk, gl = VIEWS[view]()
    return DS.serve(rows, cols, tiles, charts, page=page, size=size, q=q, q_keys=qk, status=status, group=group, group_key=gk, group_label=gl)
