"""HRIS demo modules (Core HR, Time, Payroll, Claims & Loans, Talent, Recruitment) on synthetic data. Read-only.

Each dataset returns the same shape so one front-end component can render it:
{title, period?, periods?, tiles:[{label,value,sub,tone}], charts:[{type,title,items|labels+series}], columns:[{key,label,num}], total, page, size, items}
"""
from __future__ import annotations

import zlib

import statistics
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query

from . import demos

router = APIRouter(prefix="/api/v1/demos/hris", tags=["demos"])


@lru_cache(maxsize=None)
def table(name: str) -> list[dict]:
    allowed = {"hr_attendance", "hr_overtime", "hr_leave_requests", "hr_leave_history", "hr_payroll", "hr_claims", "hr_loans",
               "hr_performance", "hr_training", "hr_career", "hr_vacancies", "hr_employees"}
    if name not in allowed:
        raise HTTPException(404)
    return demos._rows(f"SELECT * FROM {name}")  # name is from the allow-list above


@lru_cache(maxsize=1)
def emp_index() -> dict[str, dict]:
    return {e["employee_id"]: e for e in table("hr_employees")}


def joined(name: str) -> list[dict]:
    idx = emp_index()
    out = []
    for r in table(name):
        e = idx.get(r.get("employee_id"))
        if e:
            out.append({**r, "full_name": e["full_name"], "department": e["department"], "location": e["location"], "region": e["region"], "job_title": e["job_title"]})
    return out


def tile(label, value, sub="", tone=""):
    return {"label": label, "value": value, "sub": sub, "tone": tone}


def money(v):
    return f"USD {v:,.0f}"


def by(rows, key, val=None):
    c = defaultdict(float)
    for r in rows:
        c[r[key]] += (r[val] or 0) if val else 1
    return [{"label": k, "value": round(v, 2)} for k, v in sorted(c.items(), key=lambda kv: -kv[1])]


# --------------------------------------------------------------------------- dataset definitions
def ds_attendance(rows, period):
    rows = [r for r in rows if r["period"] == period]
    sched = sum(r["scheduled_days"] for r in rows) or 1
    present = sum(r["present_days"] for r in rows)
    dept = defaultdict(lambda: [0, 0])
    for r in rows:
        dept[r["department"]][0] += r["present_days"]; dept[r["department"]][1] += r["scheduled_days"]
    return rows, [tile("Attendance rate", f"{present / sched * 100:.1f}%", f"{len(rows):,} employees · {period}", "lime"),
                  tile("Absent days", f"{sum(r['absent_days'] for r in rows):,}", "unplanned"),
                  tile("Late arrivals", f"{sum(r['late_count'] for r in rows):,}", "clock-ins after shift start"),
                  tile("Overtime hours", f"{sum(r['overtime_hours'] for r in rows):,.0f}", "from approved schedules"),
                  tile("Missing punches", f"{sum(r['missing_punches'] for r in rows):,}", "need correction", "warn")], [
        {"type": "hbars", "title": "Attendance rate by department (%)", "items": sorted([{"label": k, "value": round(v[0] / v[1] * 100, 1)} for k, v in dept.items()], key=lambda x: x["value"])},
        {"type": "hbars", "title": "Overtime hours by department", "items": by(rows, "department", "overtime_hours")[:10]}]


def ds_payroll(rows, period):
    rows = [r for r in rows if r["period"] == period]
    gross, net = sum(r["gross_pay"] for r in rows), sum(r["net_pay"] for r in rows)
    trend = defaultdict(float)
    for r in table("hr_payroll"):
        trend[r["period"]] += r["gross_pay"]
    labels = sorted(trend)
    return rows, [tile("Gross payroll", money(gross), f"{len(rows):,} employees · {period}", "lime"), tile("Net pay", money(net), "after deductions"),
                  tile("Overtime pay", money(sum(r["overtime_pay"] for r in rows)), f"{sum(r['overtime_pay'] for r in rows) / (gross or 1) * 100:.1f}% of gross"),
                  tile("Exceptions", f"{sum(1 for r in rows if r['status'] == 'Exception'):,}", "held for review", "warn")], [
        {"type": "bars", "title": "Gross payroll, last 6 months (USD)", "labels": labels, "series": [{"name": "Gross", "values": [round(trend[p], 2) for p in labels]}]},
        {"type": "hbars", "title": "Gross payroll by department (USD)", "items": by(rows, "department", "gross_pay")[:10]}]


def ds_overtime(rows, _):
    pend = [r for r in rows if r["status"] == "Pending"]
    return rows, [tile("Overtime claims", f"{len(rows):,}", "last 12 months", "lime"), tile("Hours claimed", f"{sum(r['hours'] for r in rows):,.0f}", "all statuses"),
                  tile("Pending approval", f"{len(pend):,}", f"{sum(r['hours'] for r in pend):,.0f} hours", "warn"),
                  tile("Rest-day claims", f"{sum(1 for r in rows if r['day_type'] == 'Rest day'):,}", "higher multiplier")], [
        {"type": "hbars", "title": "Claims by status", "items": by(rows, "status")}, {"type": "hbars", "title": "Hours by department", "items": by(rows, "department", "hours")[:10]}]


def ds_leave_requests(rows, _):
    waiting = [r for r in rows if r["status"].startswith("Waiting")]
    return rows, [tile("Leave requests", f"{len(rows):,}", "last 12 months", "lime"), tile("Days requested", f"{sum(r['days'] for r in rows):,}", "all types"),
                  tile("Waiting approval", f"{len(waiting):,}", "supervisor or manager", "warn"),
                  tile("Sick leave requests", f"{sum(1 for r in rows if r['leave_type'] == 'Sick leave'):,}", "medical certificate per policy")], [
        {"type": "hbars", "title": "Requests by leave type", "items": by(rows, "leave_type")}, {"type": "hbars", "title": "Requests by status", "items": by(rows, "status")}]


def ds_claims(rows, _):
    return rows, [tile("Claims", f"{len(rows):,}", "last 12 months", "lime"), tile("Claimed", money(sum(r["amount"] for r in rows)), "all statuses"),
                  tile("Approved", money(sum(r["approved_amount"] for r in rows)), "paid or verified"),
                  tile("Needs receipt", f"{sum(1 for r in rows if r['status'] == 'Needs receipt'):,}", "returned to employee", "warn")], [
        {"type": "hbars", "title": "Claimed amount by category (USD)", "items": by(rows, "category", "amount")}, {"type": "hbars", "title": "Claims by status", "items": by(rows, "status")}]


def ds_loans(rows, _):
    act = [r for r in rows if r["status"] == "Active"]
    return rows, [tile("Active loans", f"{len(act):,}", f"of {len(rows):,} issued", "lime"), tile("Outstanding", money(sum(r["outstanding"] for r in act)), "to be deducted"),
                  tile("Monthly deductions", money(sum(r["monthly_deduction"] for r in act)), "feeds payroll"),
                  tile("Settled", f"{len(rows) - len(act):,}", "fully repaid")], [
        {"type": "hbars", "title": "Outstanding by loan type (USD)", "items": by(act, "loan_type", "outstanding")}, {"type": "hbars", "title": "Loans by department", "items": by(rows, "department")[:10]}]


def ds_performance(rows, _):
    dist = Counter(r["manager_rating"] for r in rows)
    return rows, [tile("Reviews", f"{len(rows):,}", "cycle 2026", "lime"), tile("Average rating", f"{statistics.mean(r['manager_rating'] for r in rows):.2f}", "manager score, 1–5"),
                  tile("Calibrated", f"{sum(1 for r in rows if r['calibration_status'] == 'Calibrated') / (len(rows) or 1) * 100:.0f}%", "of reviews"),
                  tile("Self above manager", f"{sum(1 for r in rows if r['self_rating'] > r['manager_rating']):,}", "discussion needed", "warn")], [
        {"type": "bars", "title": "Rating distribution (manager)", "labels": [str(i) for i in range(1, 6)], "series": [{"name": "Employees", "values": [dist.get(i, 0) for i in range(1, 6)]}]},
        {"type": "hbars", "title": "Reviews by goal type", "items": by(rows, "goal_type")}]


def ds_training(rows, _):
    done = [r for r in rows if r["status"] == "Completed"]
    return rows, [tile("Training records", f"{len(rows):,}", "last 12 months + upcoming", "lime"), tile("Learning hours", f"{sum(r['hours'] for r in done):,}", "completed"),
                  tile("Training cost", money(sum(r["cost"] for r in done)), "completed sessions"),
                  tile("No-shows", f"{sum(1 for r in rows if r['status'] == 'No show'):,}", "registered, not attended", "warn")], [
        {"type": "hbars", "title": "Hours by course", "items": by(done, "title", "hours")}, {"type": "hbars", "title": "Records by format", "items": by(rows, "training_type")}]


def ds_career(rows, _):
    return rows, [tile("Movements", f"{len(rows):,}", "last 12 months", "lime"), tile("Promotions", f"{sum(1 for r in rows if r['event_type'] == 'Promotion'):,}", ""),
                  tile("Transfers", f"{sum(1 for r in rows if r['event_type'] == 'Transfer'):,}", ""), tile("Acting assignments", f"{sum(1 for r in rows if r['event_type'] == 'Acting assignment'):,}", "")], [
        {"type": "hbars", "title": "Movements by type", "items": by(rows, "event_type")}, {"type": "hbars", "title": "Movements by department", "items": by(rows, "department")[:10]}]


def ds_recruitment(rows, _):
    tot = lambda k: sum(r[k] for r in rows)
    open_ = [r for r in rows if r["status"] != "Filled"]
    return rows, [tile("Open vacancies", f"{len(open_):,}", f"{sum(r['openings'] for r in open_)} openings", "lime"), tile("Applicants", f"{tot('applicants'):,}", "all vacancies"),
                  tile("Hired", f"{tot('hired'):,}", f"{tot('hired') / (tot('applicants') or 1) * 100:.1f}% of applicants"),
                  tile("Median days open", f"{statistics.median(r['days_open'] for r in open_) if open_ else 0:.0f}", "open vacancies", "warn")], [
        {"type": "bars", "title": "Recruitment funnel", "labels": ["Applied", "Screened", "Interviewed", "Offered", "Hired"],
         "series": [{"name": "Candidates", "values": [tot("applicants"), tot("screened"), tot("interviewed"), tot("offered"), tot("hired")]}]},
        {"type": "hbars", "title": "Vacancies by status", "items": by(rows, "status")}]


def ds_organization(_rows, _):
    emps = [e for e in table("hr_employees") if demos.active_on(e, demos.as_of())]
    vac = Counter(v["department"] for v in table("hr_vacancies") if v["status"] != "Filled")
    grp = defaultdict(list)
    for e in emps:
        grp[(e["group_name"], e["department"])].append(e)
    rows = [{"group_name": g, "department": d, "headcount": len(es), "locations": len({e["location"] for e in es}),
             "avg_tenure": round(statistics.mean((demos.as_of() - date.fromisoformat(e["join_date"])).days / 365.25 for e in es), 1),
             "permanent_pct": round(sum(e["employment_type"] == "Permanent" for e in es) / len(es) * 100), "open_vacancies": vac.get(d, 0)} for (g, d), es in grp.items()]
    rows.sort(key=lambda r: (r["group_name"], -r["headcount"]))
    return rows, [tile("Groups", f"{len({r['group_name'] for r in rows})}", "top-level units", "lime"), tile("Departments", f"{len(rows)}", ""),
                  tile("Active employees", f"{len(emps):,}", f"as of {demos.as_of():%d %b %Y}"), tile("Open vacancies", f"{sum(vac.values())}", "not yet filled")], [
        {"type": "hbars", "title": "Headcount by group", "items": by([{"g": r["group_name"], "h": r["headcount"]} for r in rows], "g", "h")},
        {"type": "hbars", "title": "Headcount by region", "items": by(emps, "region")}]


def ds_manpower(_rows, _):
    """Workforce360 manpower plan: approved headcount and payroll budget versus actual on the reporting date."""
    plan = {(r["department"], r["quarter"]): r for r in demos._rows("SELECT * FROM hr_manpower_plan")}
    emps = [e for e in table("hr_employees") if demos.active_on(e, demos.as_of())]
    actual = Counter(e["department"] for e in emps)
    vac = Counter()
    for v in table("hr_vacancies"):
        if v["status"] != "Filled":
            vac[v["department"]] += v["openings"] - (v["hired"] or 0)
    gross = defaultdict(float)
    idx = emp_index()
    for p in table("hr_payroll"):
        if p["period"] == "2026-09" and p["employee_id"] in idx:
            gross[idx[p["employee_id"]]["department"]] += p["gross_pay"]
    rows = []
    for dept in sorted(actual):
        q3, q4 = plan.get((dept, "2026-Q3")), plan.get((dept, "2026-Q4"))
        if not q3:
            continue
        gap = q3["approved_headcount"] - actual[dept] - vac[dept]
        over = actual[dept] - q3["approved_headcount"]
        status = "Over plan" if over > 0 else "Needs requisition" if gap > 0 else "Requisitions exceed plan" if gap < 0 else "On plan"
        rows.append({"department": dept, "approved": q3["approved_headcount"], "actual": actual[dept], "open_vacancies": vac[dept], "gap": gap,
                     "approved_q4": q4["approved_headcount"] if q4 else None, "q4_change": (q4["approved_headcount"] - q3["approved_headcount"]) if q4 else None,
                     "budget_cost": round(q3["approved_monthly_cost"], 2), "actual_cost": round(gross[dept], 2),
                     "cost_variance": round(gross[dept] - q3["approved_monthly_cost"], 2), "status": status})
    tot = lambda k: sum(r[k] for r in rows)
    tiles = [tile("Approved headcount", f"{tot('approved'):,}", "Q3 2026 manpower plan", "lime"),
             tile("Actual headcount", f"{tot('actual'):,}", f"{tot('actual') - tot('approved'):+,} vs plan · {tot('open_vacancies')} open requisitions"),
             tile("Departments over plan", f"{sum(r['status'] == 'Over plan' for r in rows)}", "actual above approved", "warn"),
             tile("Payroll vs budget", f"{'−' if tot('actual_cost') < tot('budget_cost') else '+'}{money(abs(tot('actual_cost') - tot('budget_cost')))}", "September gross vs approved monthly cost")]
    charts = [{"type": "bars", "title": "Approved vs actual headcount", "labels": [r["department"][:14] for r in rows],
               "series": [{"name": "Approved", "values": [r["approved"] for r in rows]}, {"name": "Actual", "values": [r["actual"] for r in rows]}]},
              {"type": "hbars", "title": "Headcount gap after open requisitions", "items": sorted([{"label": r["department"], "value": r["gap"]} for r in rows], key=lambda x: -x["value"])}]
    return rows, tiles, charts


# Doctor / Hospital List: synthetic panel providers per city. Names are placeholders, not real clinics or hospitals.
PROVIDER_CITIES = {"Jakarta HQ": ("Jakarta", "JKT"), "Surabaya Branch": ("Surabaya", "SBY"), "Medan Site": ("Medan", "MDN"),
                   "Bandung Office": ("Bandung", "BDG"), "Remote Hub": ("Jakarta", "JKT")}
PROVIDER_KINDS = [("Clinic", "General practice", "Outpatient"), ("Hospital", "General hospital", "Outpatient"),
                  ("Dental clinic", "Dentistry", "Dental"), ("Optical store", "Eye test and glasses", "Optical")]


@lru_cache(maxsize=1)
def providers() -> list[dict]:
    out = []
    for city, code in sorted(set(PROVIDER_CITIES.values())):
        for i, (ptype, specialty, cat) in enumerate(PROVIDER_KINDS):
            for n in (1, 2):
                pid = f"PRV-{code}-{i * 2 + n:02d}"
                seed = zlib.crc32(pid.encode())
                status = "Suspended" if seed % 13 == 0 else "Contract ending" if seed % 7 == 0 else "Active"
                out.append({"provider_id": pid, "name": f"Panel {ptype.lower()} {code}-{i * 2 + n:02d}", "type": ptype, "specialty": specialty,
                            "category": cat, "city": city, "network": "In network" if status != "Suspended" else "Out of network",
                            "direct_billing": "Yes" if ptype in ("Clinic", "Hospital") and status == "Active" else "No",
                            "contract_end": f"2026-{10 + seed % 3:02d}-{1 + seed % 28:02d}" if status == "Contract ending" else "–" if status == "Suspended" else "2027-12-31",
                            "status": status})
    return out


@lru_cache(maxsize=1)
def provider_claims() -> dict[str, dict]:
    """Claims of 2026 placed with a provider in the claimant's city and of the claim's category (synthetic, stable per claim)."""
    idx, out = emp_index(), {}
    pool = defaultdict(list)
    for p in providers():
        pool[(p["city"], p["category"])].append(p["provider_id"])
    for c in table("hr_claims"):
        e = idx.get(c["employee_id"])
        if not e or not c["claim_date"].startswith("2026"):
            continue
        city = PROVIDER_CITIES.get(e["location"], ("Jakarta", "JKT"))[0]
        ids = pool[(city, c["category"])]
        pid = ids[zlib.crc32(c["claim_id"].encode()) % len(ids)]
        o = out.setdefault(pid, {"claims": 0, "amount": 0.0})
        o["claims"] += 1
        o["amount"] += c["amount"]
    return out


def ds_providers(_rows, _):
    pc = provider_claims()
    rows = [{**p, "claims_2026": pc.get(p["provider_id"], {}).get("claims", 0), "amount_2026": round(pc.get(p["provider_id"], {}).get("amount", 0.0), 2)} for p in providers()]
    active = [r for r in rows if r["status"] != "Suspended"]
    flagged = [r for r in rows if r["status"] != "Active"]
    tiles = [tile("In network", f"{len(active)}", f"of {len(rows)} panel providers in {len({r['city'] for r in rows})} cities", "lime"),
             tile("Direct billing", f"{sum(r['direct_billing'] == 'Yes' for r in rows)}", "clinics and hospitals that bill the company"),
             tile("Need attention", f"{len(flagged)}", "contract ending or suspended", "warn" if flagged else ""),
             tile("Claims in 2026", f"{sum(r['claims_2026'] for r in rows):,}", money(sum(r["amount_2026"] for r in rows)) + " claimed")]
    charts = [{"type": "hbars", "title": "Claimed in 2026 by provider type (USD)", "items": by(rows, "type", "amount_2026")},
              {"type": "hbars", "title": "Providers in network by city", "items": by(active, "city")}]
    return sorted(rows, key=lambda r: (r["status"] == "Active", r["city"], r["provider_id"])), tiles, charts


C = lambda key, label, num=False: {"key": key, "label": label, "num": num}
PEOPLE = [C("employee_id", "ID"), C("full_name", "Name"), C("department", "Department")]
DATASETS = {
    "attendance": ("hr_attendance", True, ds_attendance, PEOPLE + [C("location", "Location"), C("scheduled_days", "Scheduled", 1), C("present_days", "Present", 1), C("leave_days", "Leave", 1), C("absent_days", "Absent", 1), C("late_count", "Late", 1), C("overtime_hours", "OT hours", 1), C("missing_punches", "Missing punches", 1)]),
    "overtime": ("hr_overtime", False, ds_overtime, [C("claim_id", "Claim")] + PEOPLE + [C("work_date", "Work date"), C("day_type", "Day type"), C("hours", "Hours", 1), C("status", "Status")]),
    "leave-requests": ("hr_leave_requests", False, ds_leave_requests, [C("request_id", "Request")] + PEOPLE + [C("leave_type", "Type"), C("start_date", "From"), C("end_date", "To"), C("days", "Days", 1), C("status", "Status")]),
    "payroll": ("hr_payroll", True, ds_payroll, PEOPLE + [C("base_pay", "Base", 1), C("allowances", "Allowances", 1), C("overtime_pay", "Overtime", 1), C("gross_pay", "Gross", 1), C("deductions", "Deductions", 1), C("net_pay", "Net", 1), C("status", "Status")]),
    "claims": ("hr_claims", False, ds_claims, [C("claim_id", "Claim")] + PEOPLE + [C("category", "Category"), C("claim_date", "Date"), C("amount", "Claimed", 1), C("approved_amount", "Approved", 1), C("status", "Status")]),
    "loans": ("hr_loans", False, ds_loans, [C("loan_id", "Loan")] + PEOPLE + [C("loan_type", "Type"), C("start_date", "Start"), C("principal", "Principal", 1), C("installments", "Months", 1), C("monthly_deduction", "Monthly", 1), C("outstanding", "Outstanding", 1), C("status", "Status")]),
    "performance": ("hr_performance", False, ds_performance, PEOPLE + [C("job_title", "Job title"), C("goal_type", "Goal focus"), C("self_rating", "Self", 1), C("manager_rating", "Manager", 1), C("calibration_status", "Calibration")]),
    "training": ("hr_training", False, ds_training, [C("training_id", "Record")] + PEOPLE + [C("title", "Course"), C("training_type", "Format"), C("start_date", "Date"), C("hours", "Hours", 1), C("cost", "Cost (USD)", 1), C("status", "Status"), C("score", "Score", 1)]),
    "career": ("hr_career", False, ds_career, [C("event_id", "Event")] + PEOPLE + [C("event_type", "Type"), C("effective_date", "Effective"), C("grade", "Grade")]),
    "recruitment": ("hr_vacancies", False, ds_recruitment, [C("vacancy_id", "Vacancy"), C("job_title", "Position"), C("department", "Department"), C("location", "Location"), C("openings", "Openings", 1), C("opened_date", "Opened"), C("status", "Status"), C("priority", "Priority"), C("applicants", "Applicants", 1), C("interviewed", "Interviewed", 1), C("hired", "Hired", 1), C("days_open", "Days open", 1)]),
    "manpower": (None, False, ds_manpower, [C("department", "Department"), C("approved", "Approved Q3", 1), C("actual", "Actual", 1), C("open_vacancies", "Open requisitions", 1),
                                           C("gap", "Gap", 1), C("approved_q4", "Approved Q4", 1), C("q4_change", "Q4 change", 1), C("budget_cost", "Budget / month (USD)", 1),
                                           C("actual_cost", "Actual / month (USD)", 1), C("cost_variance", "Variance (USD)", 1), C("status", "Status")]),
    "providers": (None, False, ds_providers, [C("provider_id", "Provider"), C("name", "Name"), C("type", "Type"), C("specialty", "Service"), C("city", "City"),
                                             C("network", "Network"), C("direct_billing", "Direct billing"), C("contract_end", "Contract until"),
                                             C("claims_2026", "Claims 2026", 1), C("amount_2026", "Claimed 2026 (USD)", 1), C("status", "Status")]),
    "organization": (None, False, ds_organization, [C("group_name", "Group"), C("department", "Department"), C("headcount", "Headcount", 1), C("locations", "Locations", 1), C("avg_tenure", "Avg tenure (yrs)", 1), C("permanent_pct", "Permanent %", 1), C("open_vacancies", "Open vacancies", 1)]),
}


@router.get("/{dataset}")
def dataset(dataset: str, period: str | None = None, q: str | None = None, department: str | None = None, status: str | None = None,
            page: int = Query(1, ge=1, le=2000), size: int = Query(20, ge=5, le=100)):
    if dataset not in DATASETS:
        raise HTTPException(404, "Unknown HRIS module.")
    tname, has_period, fn, cols = DATASETS[dataset]
    rows = joined(tname) if tname and tname not in ("hr_vacancies",) else (table(tname) if tname else [])
    periods = sorted({r["period"] for r in rows}, reverse=True) if has_period else None
    if has_period:
        period = period or periods[0]
        if period not in periods:
            raise HTTPException(422, "Unknown period.")
    if department:
        rows = [r for r in rows if r.get("department") == department]
    rows, tiles, charts = fn(rows, period)
    statuses = sorted({r["status"] for r in rows if r.get("status")}) if rows and "status" in rows[0] else []
    if status:
        rows = [r for r in rows if r.get("status") == status]
    if q:
        ql = q.lower().strip()[:60]
        rows = [r for r in rows if any(ql in str(r.get(k, "")).lower() for k in ("employee_id", "full_name", "job_title", "title", "vacancy_id", "department", "provider_id", "name", "city", "type"))]
    start = (page - 1) * size
    return {"period": period, "periods": periods, "tiles": tiles, "charts": charts, "columns": cols, "statuses": statuses,
            "total": len(rows), "page": page, "size": size, "items": [{c["key"]: r.get(c["key"]) for c in cols} for r in rows[start:start + size]]}


@router.get("/employee/{employee_id}")
def employee(employee_id: str):
    e = emp_index().get(employee_id)
    if not e:
        raise HTTPException(404, "Employee not found.")
    pick = lambda name: [r for r in table(name) if r["employee_id"] == employee_id]
    att = sorted(pick("hr_attendance"), key=lambda r: r["period"])[-6:]
    return {"profile": {k: e[k] for k in ("employee_id", "full_name", "gender", "age_band", "education_level", "employment_type", "group_name", "department",
                                          "job_title", "grade", "location", "region", "join_date", "terminate_date", "terminate_category")},
            "status": "Active" if demos.active_on(e, demos.as_of()) else "Separated",
            "attendance": att, "leave_history": sorted(pick("hr_leave_history"), key=lambda r: r["year"]),
            "leave_requests": sorted(pick("hr_leave_requests"), key=lambda r: r["start_date"], reverse=True)[:5],
            "payroll": sorted(pick("hr_payroll"), key=lambda r: r["period"])[-3:], "training": pick("hr_training"), "career": pick("hr_career"),
            "claims": pick("hr_claims"), "loans": pick("hr_loans"), "performance": pick("hr_performance")}
