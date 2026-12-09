"""ReportPilot: compute frozen monthly snapshots from validated demo data. Numbers come only from here."""
from __future__ import annotations

import statistics
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta

from ...api import demos

SOURCES = {"work_to_cash": "Work order to cash — monthly management report", "workforce": "Workforce — monthly management report"}


def month_bounds(period: str) -> tuple[date, date]:
    y, m = (int(x) for x in period.split("-"))
    return date(y, m, 1), date(y, m, monthrange(y, m)[1])


def shift(period: str, n: int) -> str:
    y, m = (int(x) for x in period.split("-"))
    k = y * 12 + (m - 1) + n
    return f"{k // 12:04d}-{k % 12 + 1:02d}"


def available_periods() -> list[str]:
    last = demos.as_of().strftime("%Y-%m")
    return [shift(last, -i) for i in range(12)]


def _d(s):
    return date.fromisoformat(s) if s else None


def _pct(a, b):
    return None if not b else round((a - b) / b * 100, 1)


# --------------------------------------------------------------------------- work to cash
def _wtc_month(rows, period):
    start, end = month_bounds(period)
    inv = [r for r in rows if r["invoice_date"] and start <= _d(r["invoice_date"]) <= end]
    paid = [r for r in rows if r["payment_date"] and start <= _d(r["payment_date"]) <= end]
    unbilled = [r for r in rows if r["acceptance_date"] and _d(r["acceptance_date"]) <= end and (not r["invoice_date"] or _d(r["invoice_date"]) > end)]
    exc = [r for r in paid if r["stage"] == "Payment exception"]
    lags = [(_d(r["invoice_date"]) - _d(r["completion_date"])).days for r in inv]
    return {
        "invoices": len(inv), "invoiced": round(sum(r["invoice_amount"] for r in inv), 2),
        "collected": round(sum(r["payment_amount"] or 0 for r in paid), 2),
        "median_days": statistics.median(lags) if lags else None,
        "unbilled_count": len(unbilled), "unbilled_value": round(sum(r["invoice_amount"] for r in unbilled), 2),
        "unbilled_over_14": sum(1 for r in unbilled if (end - _d(r["acceptance_date"])).days > 14),
        "exceptions": len(exc), "exception_value": round(sum((r["difference_amount"] or 0) + (r["withholding_amount"] or 0) for r in exc), 2),
        "_inv": inv, "_unbilled": unbilled, "_end": end,
    }


def work_to_cash(period: str) -> dict:
    rows = demos._work_orders()
    cur, prev = _wtc_month(rows, period), _wtc_month(rows, shift(period, -1))
    kpis = []
    for key, label, unit in [("invoiced", "Invoiced", "usd"), ("collected", "Collected", "usd"), ("invoices", "Invoices issued", "count"),
                             ("median_days", "Median days, completion to invoice", "days"), ("unbilled_value", "Approved, not invoiced at month end", "usd"),
                             ("unbilled_over_14", "Unbilled jobs waiting > 14 days", "count"), ("exceptions", "Payment exceptions received", "count"),
                             ("exception_value", "Exception value to classify", "usd")]:
        kpis.append({"key": key, "label": label, "unit": unit, "value": cur[key], "previous": prev[key],
                     "change_pct": _pct(cur[key] or 0, prev[key] or 0) if cur[key] is not None and prev[key] is not None else None,
                     "higher_is_better": key in ("invoiced", "collected", "invoices")})
    trend = []
    for i in range(5, -1, -1):
        p = shift(period, -i)
        m = _wtc_month(rows, p)
        trend.append({"period": p, "invoiced": m["invoiced"], "collected": m["collected"], "median_days": m["median_days"]})
    by_job = defaultdict(float)
    for r in cur["_inv"]:
        by_job[r["job_type"]] += r["invoice_amount"]
    oldest = sorted(cur["_unbilled"], key=lambda r: r["acceptance_date"])[:10]
    return {
        "title": SOURCES["work_to_cash"], "period": period, "as_of": cur["_end"].isoformat(), "currency": "USD", "kpis": kpis, "trend": trend,
        "breakdown": {"label": "Invoiced by job type", "rows": [{"label": k, "value": round(v, 2)} for k, v in sorted(by_job.items(), key=lambda kv: -kv[1])]},
        "detail": {"label": "Oldest approved work not invoiced at month end", "columns": ["Work order", "Customer", "Accepted", "Days waiting", "Amount (USD)"],
                   "rows": [[r["work_order_id"], r["customer_name"], r["acceptance_date"], (cur["_end"] - _d(r["acceptance_date"])).days, r["invoice_amount"]] for r in oldest]},
        "definitions": [
            ("Invoiced", "Sum of invoice amounts with an invoice date in the month."),
            ("Collected", "Sum of bank receipts dated in the month, matched or not."),
            ("Median days, completion to invoice", "Median of invoice date minus completion date for invoices issued in the month."),
            ("Approved, not invoiced", "Jobs accepted on or before month end without an invoice dated on or before month end."),
            ("Payment exceptions", "Receipts in the month that differ from the invoice: bank charge, partial payment, or withholding without certificate."),
            ("Data", "Synthetic demo data generated by scripts/build_demo_data.py. Not client data."),
        ],
    }


# --------------------------------------------------------------------------- workforce
def workforce(period: str) -> dict:
    emps = demos._employees()
    start, end = month_bounds(period)
    end = min(end, demos.as_of())
    prev_end = start - timedelta(days=1)
    cur, prev = demos.headcount_snapshot(emps, end), demos.headcount_snapshot(emps, prev_end)
    hires = sum(1 for e in emps if start <= _d(e["join_date"]) <= end)
    exits = sum(1 for e in emps if e["terminate_date"] and start <= _d(e["terminate_date"]) <= end)
    p_start, p_end = month_bounds(shift(period, -1))
    p_hires = sum(1 for e in emps if p_start <= _d(e["join_date"]) <= p_end)
    p_exits = sum(1 for e in emps if e["terminate_date"] and p_start <= _d(e["terminate_date"]) <= p_end)
    kpis = [
        {"key": "headcount", "label": "Headcount at month end", "unit": "count", "value": cur["headcount"], "previous": prev["headcount"], "higher_is_better": None},
        {"key": "hires", "label": "Hires in the month", "unit": "count", "value": hires, "previous": p_hires, "higher_is_better": None},
        {"key": "exits", "label": "Exits in the month", "unit": "count", "value": exits, "previous": p_exits, "higher_is_better": False},
        {"key": "turnover", "label": "Turnover, trailing 12 months (%)", "unit": "pct", "value": cur["turnover_rate_12m"], "previous": prev["turnover_rate_12m"], "higher_is_better": False},
        {"key": "tenure", "label": "Average tenure (years)", "unit": "years", "value": cur["avg_tenure_years"], "previous": prev["avg_tenure_years"], "higher_is_better": None},
    ]
    for k in kpis:
        k["change_pct"] = _pct(k["value"] or 0, k["previous"] or 0)
    trend = []
    for i in range(5, -1, -1):
        p = shift(period, -i)
        s, e = month_bounds(p)
        e = min(e, demos.as_of())
        trend.append({"period": p, "headcount": sum(1 for x in emps if demos.active_on(x, e)),
                      "hires": sum(1 for x in emps if s <= _d(x["join_date"]) <= e),
                      "exits": sum(1 for x in emps if x["terminate_date"] and s <= _d(x["terminate_date"]) <= e)})
    return {
        "title": SOURCES["workforce"], "period": period, "as_of": end.isoformat(), "currency": None, "kpis": kpis, "trend": trend,
        "breakdown": {"label": "Headcount by department at month end", "rows": [{"label": x["label"], "value": x["count"]} for x in cur["by_department"]]},
        "detail": {"label": "Headcount by location at month end", "columns": ["Location", "Headcount"], "rows": [[x["label"], x["count"]] for x in cur["by_location"]]},
        "definitions": [
            ("Headcount", "Employees with join date on or before month end and no separation on or before month end."),
            ("Turnover", "Exits in the 12 months to month end divided by the average of opening and closing headcount."),
            ("Data", "Synthetic employees. Personal identifiers are not part of the demo data."),
        ],
    }


def build(source: str, period: str) -> dict:
    return work_to_cash(period) if source == "work_to_cash" else workforce(period)


def fmt(v, unit):
    if v is None:
        return "n/a"
    if unit == "usd":
        return f"USD {v:,.0f}"
    if unit == "pct":
        return f"{v:.1f}%"
    if unit == "days":
        return f"{v:g} days"
    if unit == "years":
        return f"{v:.1f} years"
    return f"{v:,.0f}" if isinstance(v, (int, float)) else str(v)


def narrative(snap: dict) -> str:
    """Deterministic summary. Each sentence states computed values only; no causes are inferred."""
    from datetime import datetime
    label = datetime.strptime(snap["period"], "%Y-%m").strftime("%B %Y")
    out = []
    for k in snap["kpis"][:4]:
        if k["value"] is None:
            continue
        s = f"{k['label']} was {fmt(k['value'], k['unit'])} in {label}"
        if k["previous"] not in (None, 0) and k.get("change_pct") is not None:
            direction = "up" if k["change_pct"] > 0 else "down" if k["change_pct"] < 0 else "unchanged"
            s += f", {direction} {abs(k['change_pct']):.1f}% from {fmt(k['previous'], k['unit'])} the month before" if direction != "unchanged" else ", unchanged from the month before"
        out.append(s + ".")
    if snap["detail"]["rows"]:
        out.append(f"The detail section lists {len(snap['detail']['rows'])} items under “{snap['detail']['label'].lower()}”.")
    out.append("Figures are calculated from the frozen data snapshot attached to this report; reasons for changes need review by the report owner.")
    return " ".join(out)
