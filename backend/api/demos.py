"""Read-only APIs behind the two portfolio demos. Synthetic data only.

The demo store is an immutable SQLite file shipped with the app, so these endpoints
never write and cannot touch inquiry data.
"""
from __future__ import annotations

import csv
import io
import sqlite3
import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from ..config import ROOT, settings

router = APIRouter(prefix="/api/v1/demos", tags=["demos"])
DEMO_DB = ROOT / "demo_data" / "demo.sqlite"

STAGES = ["Awaiting acceptance", "Rework requested", "Ready to bill", "Invoiced", "Receipt unidentified", "Payment exception", "Paid"]
EXCEPTIONS = ["Short payment", "Partial payment", "Withholding evidence missing"]


def _con() -> sqlite3.Connection:
    if not DEMO_DB.exists():
        raise HTTPException(503, "Demo data is not available on this deployment.")
    con = sqlite3.connect(f"file:{DEMO_DB}?mode=ro&immutable=1", uri=True, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def _rows(sql: str, params: tuple = ()) -> list[dict]:
    con = _con()
    try:
        return [dict(r) for r in con.execute(sql, params).fetchall()]
    finally:
        con.close()


@lru_cache(maxsize=1)
def as_of() -> date:
    return date.fromisoformat(_rows("SELECT value FROM meta WHERE key='as_of'")[0]["value"])


def _d(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


# =========================================================================== work-to-cash
@lru_cache(maxsize=1)
def _work_orders() -> list[dict]:
    return _rows("SELECT * FROM eng_work_orders")


def _filter_wo(region: str | None, job_type: str | None) -> list[dict]:
    rows = _work_orders()
    if region:
        rows = [r for r in rows if r["region"] == region]
    if job_type:
        rows = [r for r in rows if r["job_type"] == job_type]
    return rows


def unbilled_age(r: dict, today: date) -> int | None:
    if r["stage"] != "Ready to bill" or not r["acceptance_date"]:
        return None
    return (today - _d(r["acceptance_date"])).days


def work_to_cash_summary(rows: list[dict], today: date, window: int = 90) -> dict:
    """KPIs a work-to-cash pilot would be measured on."""
    since = today - timedelta(days=window)
    lags = [(_d(r["invoice_date"]) - _d(r["completion_date"])).days for r in rows
            if r["invoice_date"] and _d(r["invoice_date"]) > since]
    ready = [r for r in rows if r["stage"] == "Ready to bill"]
    exceptions = [r for r in rows if r["stage"] == "Payment exception"]
    unidentified = [r for r in rows if r["stage"] == "Receipt unidentified"]
    open_ar = [r for r in rows if r["stage"] == "Invoiced"]
    overdue = [r for r in open_ar if _d(r["due_date"]) < today]

    age_buckets = {"0-7 days": 0.0, "8-14 days": 0.0, "15-30 days": 0.0, "31-60 days": 0.0, "Over 60 days": 0.0}
    for r in ready:
        a = unbilled_age(r, today)
        key = ("0-7 days" if a <= 7 else "8-14 days" if a <= 14 else "15-30 days" if a <= 30 else "31-60 days" if a <= 60 else "Over 60 days")
        age_buckets[key] += r["invoice_amount"]

    months = []
    first = date(today.year - 1, today.month, 1)
    for i in range(12):
        y, mth = first.year + (first.month - 1 + i + 1) // 12, (first.month - 1 + i + 1) % 12 + 1
        months.append(f"{y:04d}-{mth:02d}")
    invoiced, collected, median_lag = defaultdict(float), defaultdict(float), defaultdict(list)
    for r in rows:
        if r["invoice_date"]:
            k = r["invoice_date"][:7]
            invoiced[k] += r["invoice_amount"]
            median_lag[k].append((_d(r["invoice_date"]) - _d(r["completion_date"])).days)
        if r["payment_date"]:
            collected[r["payment_date"][:7]] += r["payment_amount"] or 0

    return {
        "as_of": today.isoformat(), "currency": "USD", "work_orders": len(rows),
        "kpis": {
            "median_days_completion_to_invoice": statistics.median(lags) if lags else None,
            "invoices_in_window": len(lags), "window_days": window,
            "invoiced_in_window": round(sum(r["invoice_amount"] for r in rows if r["invoice_date"] and _d(r["invoice_date"]) > since), 2),
            "collected_in_window": round(sum(r["payment_amount"] or 0 for r in rows if r["payment_date"] and _d(r["payment_date"]) > since), 2),
            "approved_unbilled_value": round(sum(r["invoice_amount"] for r in ready), 2),
            "approved_unbilled_count": len(ready),
            "approved_unbilled_over_14d": sum(1 for r in ready if unbilled_age(r, today) > 14),
            "open_receivables_value": round(sum(r["invoice_amount"] for r in open_ar), 2),
            "overdue_receivables_value": round(sum(r["invoice_amount"] for r in overdue), 2),
            "exceptions_count": len(exceptions),
            "exceptions_value": round(sum((r["difference_amount"] or 0) + (r["withholding_amount"] or 0) for r in exceptions), 2),
            "unidentified_count": len(unidentified),
            "unidentified_value": round(sum(r["payment_amount"] or 0 for r in unidentified), 2),
        },
        "stages": {s: sum(1 for r in rows if r["stage"] == s) for s in STAGES},
        "unbilled_aging": {k: round(v, 2) for k, v in age_buckets.items()},
        "exception_types": dict(Counter(r["match_status"] for r in exceptions)),
        "monthly": [{"month": mo, "invoiced": round(invoiced[mo], 2), "collected": round(collected[mo], 2),
                     "median_lag": statistics.median(median_lag[mo]) if median_lag[mo] else None} for mo in months],
    }


@router.get("/work-to-cash/filters")
def wtc_filters():
    rows = _work_orders()
    return {"regions": sorted({r["region"] for r in rows}), "job_types": sorted({r["job_type"] for r in rows}), "stages": STAGES,
            "as_of": as_of().isoformat()}


@router.get("/work-to-cash/summary")
def wtc_summary(region: str | None = None, job_type: str | None = None, window: int = Query(90, ge=7, le=365)):
    return work_to_cash_summary(_filter_wo(region, job_type), as_of(), window)


SORTS = {"completion_date": "completion_date", "invoice_amount": "invoice_amount", "customer_name": "customer_name",
         "work_order_id": "work_order_id", "age": "acceptance_date"}


@router.get("/work-to-cash/work-orders")
def wtc_work_orders(stage: str | None = None, region: str | None = None, job_type: str | None = None, q: str | None = None,
                    sort: str = "completion_date", direction: str = Query("desc", pattern="^(asc|desc)$"),
                    page: int = Query(1, ge=1, le=1000), size: int = Query(20, ge=5, le=100)):
    rows = _filter_wo(region, job_type)
    if stage:
        if stage not in STAGES:
            raise HTTPException(422, "Unknown stage.")
        rows = [r for r in rows if r["stage"] == stage]
    if q:
        ql = q.lower().strip()[:60]
        rows = [r for r in rows if ql in r["work_order_id"].lower() or ql in r["customer_name"].lower() or ql in (r["ar_invoice_id"] or "").lower()]
    key = SORTS.get(sort)
    if not key:
        raise HTTPException(422, "Unknown sort.")
    # "age" sorts by acceptance date: the largest age is the oldest acceptance, so the direction flips.
    reverse = (direction == "asc") if sort == "age" else (direction == "desc")
    present = [r for r in rows if r[key] is not None]
    missing = [r for r in rows if r[key] is None]
    rows = sorted(present, key=lambda r: r[key], reverse=reverse) + missing
    today = as_of()
    start = (page - 1) * size
    items = [{**r, "unbilled_age_days": unbilled_age(r, today)} for r in rows[start:start + size]]
    return {"total": len(rows), "page": page, "size": size, "items": items}


def timeline(r: dict) -> list[dict]:
    ev = [("Requested", r["request_date"]), ("Scheduled", r["schedule_date"]), ("Completed on site", r["completion_date"]),
          ("Customer accepted", r["acceptance_date"]), ("Invoiced " + (r["ar_invoice_id"] or ""), r["invoice_date"]),
          ("Payment received", r["payment_date"])]
    return [{"label": label.strip(), "date": d} for label, d in ev if d]


SUGGESTED_DECISION = {"Short payment": "Accept bank charge (write off difference)", "Partial payment": "Request balance from customer",
                      "Withholding evidence missing": "Withholding certificate received"}


def suggest_decision(r: dict) -> tuple[str, str]:
    """Rule-of-thumb suggestion for the reviewer; the reviewer decides. Thresholds documented in BUSINESS_RULES.md."""
    diff = round((r["difference_amount"] or 0) + (r["withholding_amount"] or 0), 2)
    if r["match_status"] == "Short payment":
        return (SUGGESTED_DECISION["Short payment"], f"Short by USD {diff:,.2f}, within the USD 50 bank-charge tolerance.") if diff <= 50 else \
            ("Escalate to finance manager", f"Short by USD {diff:,.2f}: above the USD 50 tolerance, so a manager decides.")
    if r["match_status"] == "Partial payment":
        return SUGGESTED_DECISION["Partial payment"], f"USD {diff:,.2f} still open; ask the customer for the balance or a payment plan."
    return "Withholding certificate received", f"USD {diff:,.2f} withheld; close it only when the customer's certificate is on file, otherwise chase it."


@router.get("/work-to-cash/review-queue")
def wtc_review_queue(queue: str = Query("ready", pattern="^(ready|exceptions)$"), page: int = Query(1, ge=1, le=200), size: int = Query(25, ge=5, le=60)):
    """The reviewer's work: accepted jobs to invoice (oldest first) or receipts that do not equal the invoice (latest receipt first)."""
    today = as_of()
    rows = _work_orders()
    ready = sorted((r for r in rows if r["stage"] == "Ready to bill"), key=lambda r: (r["acceptance_date"], r["work_order_id"]))
    exc = sorted((r for r in rows if r["stage"] == "Payment exception"), key=lambda r: (r["payment_date"] or "", r["work_order_id"]), reverse=True)
    ages = [unbilled_age(r, today) for r in ready]
    src = ready if queue == "ready" else exc
    start = (page - 1) * size
    items = []
    for r in src[start:start + size]:
        x = {k: r[k] for k in ("work_order_id", "customer_name", "region", "job_type", "invoice_amount", "acceptance_date", "ar_invoice_id", "match_status",
                               "payment_amount", "evidence_status", "coordinator_review", "customer_acceptance")}
        if queue == "ready":
            x["age_days"] = unbilled_age(r, today)
            x["checks"] = [{"label": "Evidence complete", "ok": r["evidence_status"] == "Complete"},
                           {"label": "Coordinator verified", "ok": r["coordinator_review"] == "Verified"},
                           {"label": "Customer accepted", "ok": r["customer_acceptance"] == "Accepted"}]
        else:
            x["difference"] = round((r["difference_amount"] or 0) + (r["withholding_amount"] or 0), 2)
            x["suggested"], x["why"] = suggest_decision(r)
        items.append(x)
    return {"as_of": today.isoformat(), "queue": queue, "total": len(src), "page": page, "size": size, "items": items,
            "counts": {"ready": len(ready), "exceptions": len(exc)},
            "backlog": {"median_age_days": statistics.median(ages) if ages else None, "over_90_days": sum(1 for a in ages if a > 90),
                        "ready_value": round(sum(r["invoice_amount"] for r in ready), 2),
                        "exceptions_value": round(sum((r["difference_amount"] or 0) + (r["withholding_amount"] or 0) for r in exc), 2)}}


@router.get("/work-to-cash/work-orders/{wo_id}")
def wtc_work_order(wo_id: str):
    rows = [r for r in _work_orders() if r["work_order_id"] == wo_id]
    if not rows:
        raise HTTPException(404, "Work order not found.")
    r = rows[0]
    bank = _rows("SELECT bank_line_id, statement_date, amount, payer, reference FROM eng_bank_lines WHERE ar_invoice_id_truth = ?",
                 (r["ar_invoice_id"],)) if r["ar_invoice_id"] else []
    return {**r, "timeline": timeline(r), "bank_line": bank[0] if bank else None, "unbilled_age_days": unbilled_age(r, as_of())}


def imported_bank_lines(request: Request) -> list[dict]:
    """Bank lines this browser session imported through DataBridge (target bank_lines). Empty without a database."""
    key = request.cookies.get("sqb_demo")
    if not key or not settings.storage_ready:
        return []
    from sqlalchemy import select

    from ..database import SessionLocal
    from ..models import SandboxRecord
    from ..tenancy import DEMO_ORG, bind_tenant, org_id_for
    with SessionLocal() as db:
        bind_tenant(db, org_id_for(db, DEMO_ORG))
        recs = db.scalars(select(SandboxRecord).where(SandboxRecord.session_key == key, SandboxRecord.target == "bank_lines")
                          .order_by(SandboxRecord.id)).all()
        return [{"bank_line_id": r.data["bank_line_id"], "statement_date": r.data["statement_date"], "amount": float(r.data["amount"]),
                 "payer": r.data["payer"], "reference": r.data.get("reference"), "source": "Imported"} for r in recs]


@router.get("/work-to-cash/unidentified")
def wtc_unidentified(request: Request):
    lines = _rows("SELECT bank_line_id, statement_date, amount, payer, reference FROM eng_bank_lines WHERE work_order_id IS NULL "
                  "ORDER BY statement_date DESC")
    imported = imported_bank_lines(request)
    return {"total": len(lines) + len(imported), "imported": len(imported), "items": imported + lines}


def match_candidates(line: dict, invoices: list[dict]) -> list[dict]:
    """Rank open invoices for an unreferenced receipt.

    Rules (documented in BUSINESS_RULES.md):
    - same payer name as the invoice customer, invoice dated on or before the receipt;
    - exact amount scores highest; amount equal to invoice less 2% of labour suggests withholding;
      a shortfall of up to USD 50 suggests a bank charge; 35-65% of the invoice suggests a partial payment;
    - older invoices lose a little score so the most plausible recent one ranks first.
    """
    received, paid_on = line["amount"], _d(line["statement_date"])
    out = []
    for inv in invoices:
        if inv["customer_name"] != line["payer"] or not inv["invoice_date"] or _d(inv["invoice_date"]) > paid_on:
            continue
        amt = inv["invoice_amount"]
        wht = round(inv["labour_amount"] * 0.02, 2)
        diff = round(amt - received, 2)
        if abs(diff) < 0.01:
            score, reason = 1.0, "Exact amount"
        elif abs(diff - wht) < 0.01:
            score, reason = 0.9, "Invoice less 2% withholding on labour"
        elif 0 < diff <= 50:
            score, reason = 0.8, f"Short by USD {diff:,.2f} (likely bank charge)"
        elif 0.35 <= received / amt <= 0.65:
            score, reason = 0.55, "About half of the invoice (possible partial payment)"
        else:
            continue
        days = (paid_on - _d(inv["invoice_date"])).days
        score -= min(0.2, max(0, days - 30) / 600)
        out.append({"work_order_id": inv["work_order_id"], "ar_invoice_id": inv["ar_invoice_id"], "invoice_date": inv["invoice_date"],
                    "invoice_amount": amt, "difference": diff, "score": round(score, 3), "reason": reason})
    return sorted(out, key=lambda c: -c["score"])[:5]


@router.get("/work-to-cash/unidentified/{line_id}/candidates")
def wtc_candidates(line_id: str, request: Request):
    lines = _rows("SELECT bank_line_id, statement_date, amount, payer, reference FROM eng_bank_lines WHERE bank_line_id = ? "
                  "AND work_order_id IS NULL", (line_id,)) or [x for x in imported_bank_lines(request) if x["bank_line_id"] == line_id]
    if not lines:
        raise HTTPException(404, "Unidentified bank line not found.")
    open_invoices = [r for r in _work_orders() if r["ar_invoice_id"] and r["stage"] in ("Invoiced", "Receipt unidentified")]
    return {"line": lines[0], "candidates": match_candidates(lines[0], open_invoices)}


@router.get("/work-to-cash/export.csv")
def wtc_export(view: str = Query(..., pattern="^(unbilled|exceptions)$"), region: str | None = None, job_type: str | None = None):
    rows = _filter_wo(region, job_type)
    stage = "Ready to bill" if view == "unbilled" else "Payment exception"
    rows = [r for r in rows if r["stage"] == stage]
    cols = ["work_order_id", "customer_name", "region", "job_type", "completion_date", "acceptance_date", "invoice_amount",
            "ar_invoice_id", "payment_amount", "difference_amount", "withholding_amount", "match_status"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["# SQUBECK demo export - synthetic data as of " + as_of().isoformat()])
    w.writerow(cols)
    for r in rows:
        w.writerow([r[c] if r[c] is not None else "" for c in cols])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="squbeck-demo-{view}.csv"'})


class InvoiceExportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    work_order_ids: list[str] = Field(min_length=1, max_length=200)


@router.post("/work-to-cash/invoice-export")
def wtc_invoice_export(body: InvoiceExportIn):
    """Invoice drafts as a CSV in a generic accounting-import layout (one row per invoice line).
    Only accepted, not-yet-invoiced work can be exported; anything else is rejected with its stage."""
    by_id = {r["work_order_id"]: r for r in _work_orders()}
    bad = [f"{i} ({by_id[i]['stage'] if i in by_id else 'unknown'})" for i in body.work_order_ids if by_id.get(i, {}).get("stage") != "Ready to bill"]
    if bad:
        raise HTTPException(422, "Only work in 'Ready to bill' can be invoiced: " + ", ".join(bad[:5]))
    today = as_of()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["draft_invoice_no", "invoice_date", "due_date", "customer", "reference", "line", "description", "quantity", "unit_price_usd", "amount_usd"])
    for i in dict.fromkeys(body.work_order_ids):
        r = by_id[i]
        no = "DRAFT-" + i.split("-")[-1]
        common = [no, today.isoformat(), (today + timedelta(days=30)).isoformat(), r["customer_name"], f"{i} accepted {r['acceptance_date']}"]
        w.writerow(common + [1, f"{r['job_type']} labour ({r['skill']})", r["labour_hours"], r["labour_rate"], r["labour_amount"]])
        if r["parts_cost"]:
            parts = round(r["parts_cost"] * 1.15, 2)
            w.writerow(common + [2, "Parts and materials (cost + 15%)", 1, parts, parts])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="squbeck-invoice-drafts-{today.isoformat()}.csv"'})


# =========================================================================== workforce
@lru_cache(maxsize=1)
def _employees() -> list[dict]:
    return _rows("SELECT * FROM hr_employees")


def _parse_as_of(v: str | None) -> date:
    if not v:
        return as_of()
    try:
        d = date.fromisoformat(v)
    except ValueError:
        raise HTTPException(422, "Use YYYY-MM-DD for the reporting date.")
    if not date(2015, 1, 1) <= d <= as_of():
        raise HTTPException(422, f"Reporting date must be between 2015-01-01 and {as_of().isoformat()}.")
    return d


def active_on(e: dict, d: date) -> bool:
    """Employed on date d: joined on or before d, and not yet separated (separation date is the last day... excluded)."""
    if _d(e["join_date"]) > d:
        return False
    term = _d(e["terminate_date"])
    return term is None or term > d


def headcount_snapshot(emps: list[dict], d: date) -> dict:
    active = [e for e in emps if active_on(e, d)]
    start = d - timedelta(days=365)
    hires = [e for e in emps if start < _d(e["join_date"]) <= d]
    exits = [e for e in emps if e["terminate_date"] and start < _d(e["terminate_date"]) <= d]
    hc_start = sum(1 for e in emps if active_on(e, start))
    avg_hc = (hc_start + len(active)) / 2 or 1
    tenure = [(d - _d(e["join_date"])).days / 365.25 for e in active]

    def comp(field):
        c = Counter(e[field] for e in active)
        return [{"label": k, "count": v} for k, v in c.most_common()]

    return {
        "as_of": d.isoformat(), "headcount": len(active), "headcount_12m_ago": hc_start,
        "hires_12m": len(hires), "exits_12m": len(exits),
        "turnover_rate_12m": round(len(exits) / avg_hc * 100, 1),
        "voluntary_exits_12m": sum(1 for e in exits if e["terminate_category"] == "Voluntary resignation"),
        "avg_tenure_years": round(sum(tenure) / len(tenure), 1) if tenure else None,
        "by_group": comp("group_name"), "by_department": comp("department"), "by_location": comp("location"),
        "by_employment_type": comp("employment_type"), "by_gender": comp("gender"), "by_age_band": sorted(comp("age_band"), key=lambda x: x["label"]),
        "exit_reasons_12m": [{"label": k, "count": v} for k, v in Counter(e["terminate_category"] for e in exits).most_common()],
    }


def movement(emps: list[dict], d: date, months: int = 24) -> list[dict]:
    out = []
    y, mth = d.year, d.month
    keys = []
    for _ in range(months):
        keys.append((y, mth))
        y, mth = (y, mth - 1) if mth > 1 else (y - 1, 12)
    for y, mth in reversed(keys):
        first = date(y, mth, 1)
        last = (date(y + (mth // 12), mth % 12 + 1, 1) - timedelta(days=1))
        end = min(last, d)
        out.append({"month": f"{y:04d}-{mth:02d}",
                    "hires": sum(1 for e in emps if first <= _d(e["join_date"]) <= end),
                    "exits": sum(1 for e in emps if e["terminate_date"] and first <= _d(e["terminate_date"]) <= end),
                    "headcount": sum(1 for e in emps if active_on(e, end))})
    return out


def _filter_emps(group: str | None, location: str | None) -> list[dict]:
    rows = _employees()
    if group:
        rows = [e for e in rows if e["group_name"] == group]
    if location:
        rows = [e for e in rows if e["location"] == location]
    return rows


@router.get("/workforce/filters")
def wf_filters():
    rows = _employees()
    return {"groups": sorted({e["group_name"] for e in rows}), "locations": sorted({e["location"] for e in rows}),
            "departments": sorted({e["department"] for e in rows}), "max_date": as_of().isoformat(), "min_date": "2015-01-01"}


@router.get("/workforce/summary")
def wf_summary(as_of_date: str | None = Query(None, alias="as_of"), group: str | None = None, location: str | None = None):
    d = _parse_as_of(as_of_date)
    emps = _filter_emps(group, location)
    return {**headcount_snapshot(emps, d), "movement": movement(emps, d)}


@router.get("/workforce/employees")
def wf_employees(as_of_date: str | None = Query(None, alias="as_of"), q: str | None = None, department: str | None = None,
                 location: str | None = None, group: str | None = None, status: str = Query("active", pattern="^(active|separated|all)$"),
                 page: int = Query(1, ge=1, le=1000), size: int = Query(25, ge=5, le=100)):
    d = _parse_as_of(as_of_date)
    rows = _filter_emps(group, location)
    if department:
        rows = [e for e in rows if e["department"] == department]
    if status == "active":
        rows = [e for e in rows if active_on(e, d)]
    elif status == "separated":
        rows = [e for e in rows if e["terminate_date"] and _d(e["terminate_date"]) <= d]
    else:
        rows = [e for e in rows if _d(e["join_date"]) <= d]
    if q:
        ql = q.lower().strip()[:60]
        rows = [e for e in rows if ql in e["full_name"].lower() or ql in e["employee_id"].lower() or ql in e["job_title"].lower()]
    rows.sort(key=lambda e: e["full_name"])
    start = (page - 1) * size
    items = [{**e, "tenure_years": round((min(d, _d(e["terminate_date"]) or d) - _d(e["join_date"])).days / 365.25, 1),
              "status_on_date": "Active" if active_on(e, d) else "Separated"} for e in rows[start:start + size]]
    return {"as_of": d.isoformat(), "total": len(rows), "page": page, "size": size, "items": items}


@router.get("/workforce/leave")
def wf_leave(department: str | None = None, location: str | None = None, page: int = Query(1, ge=1, le=1000), size: int = Query(20, ge=5, le=100)):
    emp = {e["employee_id"]: e for e in _employees()}
    rows = _rows("SELECT * FROM hr_leave_balances")
    rows = [{**r, "full_name": emp[r["employee_id"]]["full_name"], "department": emp[r["employee_id"]]["department"],
             "location": emp[r["employee_id"]]["location"]} for r in rows if r["employee_id"] in emp]
    if department:
        rows = [r for r in rows if r["department"] == department]
    if location:
        rows = [r for r in rows if r["location"] == location]
    for r in rows:
        # Carried-forward days expire on 31 Dec; only days not yet used are at risk (used days consume carry-forward first).
        r["carryover_at_risk"] = round(max(0.0, min(r["carried_forward_days"] - r["expired_days"] - r["used_days"], r["available_days"])), 1)
    hist = Counter(min(int(r["available_days"] // 3) * 3, 15) for r in rows)
    rows.sort(key=lambda r: (-r["carryover_at_risk"], -r["available_days"]))
    start = (page - 1) * size
    return {
        "as_of": as_of().isoformat(), "employees": len(rows),
        "total_available_days": round(sum(r["available_days"] for r in rows), 1),
        "total_carryover_at_risk": round(sum(r["carryover_at_risk"] for r in rows), 1),
        "employees_with_risk": sum(1 for r in rows if r["carryover_at_risk"] > 0),
        "employees_over_10_days": sum(1 for r in rows if r["available_days"] > 10),
        "pending_days": round(sum(r["reserved_pending_days"] for r in rows), 1),
        "distribution": [{"label": f"{k}-{k + 2.9:g}" if k < 15 else "15+", "count": hist.get(k, 0)} for k in range(0, 18, 3)],
        "total": len(rows), "page": page, "size": size, "items": rows[start:start + size],
    }
