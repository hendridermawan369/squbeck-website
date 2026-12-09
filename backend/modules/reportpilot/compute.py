"""ReportPilot: compute frozen monthly snapshots from validated demo data. Numbers come only from here."""
from __future__ import annotations

import statistics
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta

from ...api import demos

SOURCES = {"work_to_cash": "Work order to cash — monthly management report", "workforce": "Human resources — monthly management report",
           "leave_audit": "Annual leave audit — 5-year register"}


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
    return {"work_to_cash": work_to_cash, "workforce": workforce, "leave_audit": leave_audit}[source](period)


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
    if snap.get("format") == "audit":
        return audit_narrative(snap)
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


# --------------------------------------------------------------------------- leave audit (5 years, audit-register format)
CARRY_CAP = 6.0
FINDINGS = {
    "E1": "Negative closing balance: leave used exceeds entitlement plus carried-in days",
    "E2": f"Carried-in days above the {CARRY_CAP:g}-day cap",
    "E3": "Entitlement granted before 12 months of service",
    "E4": "Closing balance above one year's entitlement (unused-leave liability)",
}


def leave_audit(period: str) -> dict:
    hist = demos._rows("SELECT * FROM hr_leave_history")
    emps = {e["employee_id"]: e for e in demos._rows("SELECT employee_id, full_name, region, job_title, department, join_date FROM hr_employees")}
    years = sorted({h["year"] for h in hist})
    register, by_year, by_region, by_job = [], {}, {}, {}
    for h in hist:
        e = emps.get(h["employee_id"])
        if not e:
            continue
        y = by_year.setdefault(h["year"], {"year": h["year"], "employees": 0, "entitlement": 0.0, "carried_in": 0.0, "used": 0.0, "expired": 0.0, "closing": 0.0, "findings": 0})
        y["employees"] += 1
        for k in ("entitlement", "carried_in", "used", "expired", "closing"):
            y[k] = round(y[k] + h[k], 1)
        codes = []
        if h["closing"] < 0:
            codes.append("E1")
        if h["carried_in"] > CARRY_CAP:
            codes.append("E2")
        service_days = (date(h["year"], 12, 31) - date.fromisoformat(e["join_date"])).days
        if h["entitlement"] > 0 and service_days < 365:
            codes.append("E3")
        if h["entitlement"] and h["closing"] > max(12.0, h["entitlement"]):
            codes.append("E4")
        for c in codes:
            y["findings"] += 1
            by_region[e["region"]] = by_region.get(e["region"], 0) + 1
            by_job[e["job_title"]] = by_job.get(e["job_title"], 0) + 1
            register.append([h["employee_id"], e["full_name"], e["region"], e["job_title"], h["year"], h["entitlement"], h["carried_in"], h["used"], h["expired"], h["closing"], c])
    register.sort(key=lambda r: (r[10], -r[4], r[0]))
    staff = {r[0] for r in register}
    kpis = [
        {"key": "employees", "label": "Employees audited", "note": "5-year leave register", "unit": "count", "value": len({h["employee_id"] for h in hist}), "previous": None, "change_pct": None, "higher_is_better": None},
        {"key": "rows", "label": "Employee-years checked", "note": "one row per employee per year", "unit": "count", "value": len(hist), "previous": None, "change_pct": None, "higher_is_better": None},
        {"key": "findings", "label": "Findings", "note": "rules E1 to E4", "unit": "count", "value": len(register), "previous": None, "change_pct": None, "higher_is_better": False},
        {"key": "staff", "label": "Employees with findings", "note": "need HR owner review", "unit": "count", "value": len(staff), "previous": None, "change_pct": None, "higher_is_better": False},
        {"key": "expired", "label": "Days expired (5 years)", "unit": "count", "value": round(sum(h["expired"] for h in hist)), "previous": None, "change_pct": None, "higher_is_better": None},
    ]
    return {
        "format": "audit", "title": "Annual leave audit — 5-year register", "period": period, "as_of": demos.as_of().isoformat(), "currency": None,
        "scope": f"Annual leave {years[0]}–{years[-1]} for all employees employed in any of those years. Rules: {', '.join(f'{k} {v.split(':')[0]}' for k, v in FINDINGS.items())}.",
        "kpis": kpis, "trend": [{"period": str(y["year"]), "entitlement": y["entitlement"], "used": y["used"], "expired": y["expired"], "findings": y["findings"]} for y in sorted(by_year.values(), key=lambda x: x["year"])],
        "by_year": sorted(by_year.values(), key=lambda x: x["year"]),
        "breakdown": {"label": "Findings by region", "rows": [{"label": k, "value": v} for k, v in sorted(by_region.items(), key=lambda kv: -kv[1])]},
        "by_job": [{"label": k, "value": v} for k, v in sorted(by_job.items(), key=lambda kv: -kv[1])[:12]],
        "findings_legend": FINDINGS,
        "detail": {"label": "Audit register (findings)", "columns": ["Employee ID", "Name", "Region", "Position (jabatan)", "Year", "Entitlement", "Carried in", "Used", "Expired", "Closing", "Code"],
                   "rows": register},
        "definitions": [("Entitlement", "12 days a year after 12 months of service; 15 days after 8 years; current year pro-rated to the data date."),
                        ("Carry-forward", f"Unused days carry into the next year up to {CARRY_CAP:g} days and expire if not used in that year."),
                        ("Data", "Synthetic 5-year leave history generated by scripts/build_demo_data_ext.py, including deliberate errors for the audit to find.")],
    }


def audit_narrative(s: dict) -> str:
    k = {x["key"]: x["value"] for x in s["kpis"]}
    worst = max(s["by_year"], key=lambda y: y["findings"]) if s["by_year"] else None
    top_region = s["breakdown"]["rows"][0] if s["breakdown"]["rows"] else None
    out = [f"The audit checked {k['rows']:,} employee-years for {k['employees']:,} employees and recorded {k['findings']:,} findings affecting {k['staff']:,} employees."]
    if worst:
        out.append(f"{worst['year']} has the most findings ({worst['findings']:,}).")
    if top_region:
        out.append(f"{top_region['label']} has the most findings by region ({top_region['value']:,}).")
    counts = {}
    for r in s["detail"]["rows"]:
        counts[r[10]] = counts.get(r[10], 0) + 1
    out.append("By rule: " + "; ".join(f"{c} {counts.get(c, 0):,}" for c in FINDINGS) + ". Each finding needs review by the HR owner before any balance is corrected.")
    return " ".join(out)
