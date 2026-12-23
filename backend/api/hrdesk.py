"""HR administrator desk for the HRIS demo: request inbox, verification checks, approval transitions and audit trail.

Synthetic data, stateless server: the browser keeps each request's workflow state for its own tab and sends it back
with every action; the server decides whether the transition is allowed and stamps the audit event. Nothing is stored.

Workflow (documented in BUSINESS_RULES.md, "HR request desk"):
    Submitted --verify--> Verified --approve--> Approved
    Submitted|Verified --return--> Returned to employee (reason required)
    Verified --reject--> Rejected (reason required)
    Verify is refused while a blocking check fails, unless the administrator records an override reason (>= 15 chars).
    Approve needs the approver role (HR manager); the administrator who verified cannot also approve (maker-checker).

Employee data change requests (Employee Request module) go through the same workflow with their own checks.
On duty requests (business travel and field duty: request, declaration after the trip, cancellation) do too.
Reimbursement requests (non-medical benefits with a yearly limit per plan and position) do too.
Loan requests (employee advance, transport, housing support) do too, with an installment schedule that feeds payroll deductions.
"""
from __future__ import annotations

import zlib
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from . import demos, hris

router = APIRouter(prefix="/api/v1/demos/hr-desk", tags=["demos"])

SLA_DAYS = 3                      # HR verifies within three calendar days of submission
OT_DAY_LIMIT = {"Workday": 4.0, "Rest day": 8.0, "Public holiday": 8.0}
OT_MONTH_CAP = 40.0
CLAIM_CAP = {"Outpatient": 600.0, "Dental": 300.0, "Optical": 250.0}   # illustrative policy, USD per calendar year
DOC_REQUIRED = {"Sick leave": 2, "Marriage leave": 0, "Bereavement leave": 0, "Maternity leave": 0, "Paternity leave": 0}
ROLES = ("HR administrator", "HR manager")


def today() -> date:
    return demos.as_of()


def _d(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def has_document(request_id: str) -> bool:
    """Synthetic: about four in five requests come with their supporting document (stable per request id)."""
    return zlib.crc32(request_id.encode()) % 5 != 0


@lru_cache(maxsize=1)
def balances() -> dict[str, dict]:
    return {b["employee_id"]: b for b in demos._rows("SELECT * FROM hr_leave_balances WHERE leave_type = 'Annual leave' AND year = 2026")}


@lru_cache(maxsize=1)
def leave_by_emp() -> dict[str, list[dict]]:
    out = defaultdict(list)
    for r in hris.table("hr_leave_requests"):
        out[r["employee_id"]].append(r)
    return out


@lru_cache(maxsize=1)
def ot_by_emp_month() -> dict[tuple[str, str], float]:
    out = defaultdict(float)
    for r in hris.table("hr_overtime"):
        if r["status"] != "Rejected":
            out[(r["employee_id"], r["work_date"][:7])] += r["hours"]
    return out


@lru_cache(maxsize=1)
def claims_by_emp() -> dict[str, list[dict]]:
    out = defaultdict(list)
    for r in hris.table("hr_claims"):
        out[r["employee_id"]].append(r)
    return out


@lru_cache(maxsize=1)
def dept_headcount() -> Counter:
    return Counter(e["department"] for e in demos._employees() if demos.active_on(e, today()))


@lru_cache(maxsize=1)
def dept_leave_days() -> dict[tuple[str, str], int]:
    """(department, ISO date) -> people on approved leave that day."""
    idx = hris.emp_index()
    out = Counter()
    for r in hris.table("hr_leave_requests"):
        if r["status"] != "Approved" or r["start_date"] < "2026-08-01":
            continue
        dept = idx.get(r["employee_id"], {}).get("department")
        d, end = _d(r["start_date"]), _d(r["end_date"])
        while d <= end:
            out[(dept, d.isoformat())] += 1
            d += timedelta(days=1)
    return out


def check(code: str, label: str, result: str, detail: str) -> dict:
    return {"code": code, "label": label, "result": result, "detail": detail}


# --------------------------------------------------------------------------- verification checks
def leave_checks(r: dict, emp: dict) -> list[dict]:
    out = []
    start, end = _d(r["start_date"]), _d(r["end_date"])
    active = demos.active_on(emp, start)
    out.append(check("L1", "Employed on the leave dates", "pass" if active else "fail",
                     "Active on the start date." if active else f"Separated on {emp['terminate_date']}."))
    if r["leave_type"] == "Annual leave":
        b = balances().get(r["employee_id"])
        if not b:
            out.append(check("L2", "Annual leave balance", "fail", "No 2026 balance on record."))
        else:
            # Pending requests (this one included) are already reserved in available_days; a request typed in the demo is not.
            after = round(b["available_days"] - (r["days"] if r["request_id"].startswith("NEW-") else 0), 1)
            out.append(check("L2", "Annual leave balance", "pass" if after >= 0 else "fail",
                             f"{after:g} day(s) left after this and other pending requests "
                             f"(accrued {b['accrued_days']:g} + carried {b['carried_forward_days']:g} − used {b['used_days']:g} − pending {b['reserved_pending_days']:g})."))
        notice = (start - _d(r["submitted_date"])).days
        out.append(check("L3", "Seven days' notice", "pass" if notice >= 7 else "warn",
                         f"Submitted {notice} day(s) before the start." + ("" if notice >= 7 else " Allowed, but note the short notice.")))
    else:
        need = DOC_REQUIRED.get(r["leave_type"])
        if need is None or r["days"] <= need:
            out.append(check("L2", "Supporting document", "pass", f"{r['leave_type']}: no document needed for {r['days']} day(s)."))
        else:
            doc = has_document(r["request_id"])
            out.append(check("L2", "Supporting document", "pass" if doc else "fail",
                             "Document attached and readable." if doc else (f"{r['leave_type']} needs a supporting document" + (f" when longer than {need} day(s)" if need else "") + "; none attached.")))
    overlap = [x for x in leave_by_emp().get(r["employee_id"], []) if x["request_id"] != r["request_id"] and x["status"] != "Rejected"
               and _d(x["start_date"]) <= end and _d(x["end_date"]) >= start]
    out.append(check("L4", "No overlapping leave", "fail" if overlap else "pass",
                     f"Overlaps {overlap[0]['request_id']} ({overlap[0]['start_date']} to {overlap[0]['end_date']})." if overlap else "No other leave on these dates."))
    hc = dept_headcount().get(emp["department"], 0) or 1
    peak = max((dept_leave_days().get((emp["department"], (start + timedelta(days=i)).isoformat()), 0) for i in range((end - start).days + 1)), default=0)
    share = (peak + 1) / hc * 100
    out.append(check("L5", "Team coverage", "pass" if share <= 10 else "warn",
                     f"{peak} colleague(s) in {emp['department']} already off on the busiest day ({share:.1f}% of {hc} with this request; limit 10%)."))
    return out


def overtime_checks(r: dict, emp: dict) -> list[dict]:
    out = []
    wd = _d(r["work_date"])
    out.append(check("O1", "Employed on the work date", "pass" if demos.active_on(emp, wd) else "fail",
                     "Active on the work date." if demos.active_on(emp, wd) else "Not employed on that date."))
    lim = OT_DAY_LIMIT.get(r["day_type"], 4.0)
    out.append(check("O2", f"Within {lim:g} hours for a {r['day_type'].lower()}", "pass" if r["hours"] <= lim else "fail",
                     f"{r['hours']:g} hour(s) claimed." + ("" if r["hours"] <= lim else " Above the daily limit: needs a written reason.")))
    month = ot_by_emp_month().get((r["employee_id"], r["work_date"][:7]), 0.0)
    out.append(check("O3", f"Monthly cap of {OT_MONTH_CAP:g} hours", "pass" if month <= OT_MONTH_CAP else "warn",
                     f"{month:.1f} hour(s) claimed in {r['work_date'][:7]} including this one."))
    out.append(check("O4", "Not a future date", "pass" if wd <= today() else "fail", f"Worked on {wd.isoformat()}."))
    return out


def claim_checks(r: dict, emp: dict) -> list[dict]:
    out = []
    receipt = r["status"] != "Needs receipt" and has_document(r["claim_id"])
    out.append(check("C1", "Receipt attached", "pass" if receipt else "fail", "Itemised receipt attached." if receipt else "No readable receipt: return to the employee."))
    cap = CLAIM_CAP.get(r["category"], 300.0)
    year = r["claim_date"][:4]
    used = sum(x["approved_amount"] or 0 for x in claims_by_emp().get(r["employee_id"], []) if x["claim_date"][:4] == year
               and x["claim_id"] != r["claim_id"] and x["status"] in ("Paid", "Verified"))
    left = round(cap - used, 2)
    out.append(check("C2", f"{r['category']} limit (USD {cap:,.0f} a year)", "pass" if r["amount"] <= left else "warn",
                     f"USD {used:,.2f} used, USD {max(left, 0):,.2f} left; this claim is USD {r['amount']:,.2f}." +
                     ("" if r["amount"] <= left else f" Only USD {max(left, 0):,.2f} can be approved.")))
    dup = [x for x in claims_by_emp().get(r["employee_id"], []) if x["claim_id"] != r["claim_id"] and x["category"] == r["category"]
           and abs(x["amount"] - r["amount"]) < 0.01 and abs((_d(x["claim_date"]) - _d(r["claim_date"])).days) <= 30]
    out.append(check("C3", "Not a duplicate", "warn" if dup else "pass",
                     f"Same amount claimed as {dup[0]['claim_id']} on {dup[0]['claim_date']}." if dup else "No similar claim in 30 days."))
    out.append(check("C4", "Employed on the claim date", "pass" if demos.active_on(emp, _d(r["claim_date"])) else "fail", "Checked against join and separation dates."))
    return out


# --------------------------------------------------------------------------- employee data change requests
# Fields an employee may change in the portal, and the document HR needs before the record changes (None = no document).
SELF_SERVICE = {"Home address": None, "Mobile phone": None, "Emergency contact": None,
                "Marital status": "marriage or divorce certificate", "Dependants": "family card", "Education level": "diploma or transcript"}
HR_ONLY = {"Job title": "a career transition request", "Department": "a career transition request"}
TAX_FIELDS = ("Marital status", "Dependants")   # change the tax status, so payroll timing matters
PAYROLL_CUTOFF_DAY = 20
EDU = ["Secondary School", "Diploma", "Bachelor", "Master", "Doctorate"]
CITIES = ["Sidoarjo", "Bekasi", "Depok", "Tangerang", "Bogor", "Gresik", "Medan", "Semarang"]
CHANGE_PLAN = ["Home address", "Marital status", "Mobile phone", "Dependants", "Education level", "Emergency contact",
               "Job title", "Marital status", "Home address", "Dependants", "Mobile phone", "Education level"]


def change_values(field: str, emp: dict, seed: int) -> tuple[str, str]:
    """Synthetic before and after values for one field (stable per seed)."""
    if field == "Home address":
        return CITIES[seed % 8], CITIES[(seed + 3) % 8]
    if field == "Mobile phone":
        old = zlib.crc32(emp["employee_id"].encode()) % 10000   # the number on record is the same for every request
        return f"number ending {old:04d}", f"number ending {(seed // 7) % 10000:04d}"
    if field == "Emergency contact":
        return "Parent", "Spouse"
    if field == "Marital status":
        return ("Single", "Married") if seed % 4 else ("Married", "Divorced")
    if field == "Dependants":
        n = seed % 3
        return str(n), str(n + 1)
    if field == "Education level":
        i = EDU.index(emp["education_level"]) if emp["education_level"] in EDU else 0
        return emp["education_level"], EDU[max(i - 1, 0)] if seed % 5 == 0 else EDU[min(i + 1, len(EDU) - 1)]
    if field in ("Job title", "Department"):
        return emp[field.lower().replace(" ", "_")], ("Senior " + emp["job_title"]) if field == "Job title" else "Finance"
    return "", ""


@lru_cache(maxsize=1)
def change_requests() -> list[dict]:
    """Twelve synthetic data change requests from the employee portal in the last 14 days (stable)."""
    t = today()
    active = sorted((e for e in demos._employees() if demos.active_on(e, t)), key=lambda e: e["employee_id"])
    out = []
    for i, field in enumerate(CHANGE_PLAN):
        # the last mobile phone change repeats the first one's employee, so the inbox holds one duplicate to catch
        emp = active[(2 * 389 + 17) % len(active)] if i == 10 else active[(i * 389 + 17) % len(active)]
        seed = zlib.crc32(f"{emp['employee_id']}|{field}|{i}".encode())
        old, new = change_values(field, emp, seed)
        out.append({"request_id": f"DC-2609-{i + 1:03d}", "employee_id": emp["employee_id"], "field": field, "old_value": old, "new_value": new,
                    "submitted_date": (t - timedelta(days=(i * 5) % 13)).isoformat(),
                    "document": has_document(f"DC-2609-{i + 1:03d}") and i != 7})   # one marriage change arrives without its certificate
    return out


def change_checks(r: dict, emp: dict) -> list[dict]:
    out = []
    t = today()
    active = demos.active_on(emp, t)
    out.append(check("D1", "Still employed", "pass" if active else "fail", "Active today." if active else f"Separated on {emp['terminate_date']}."))
    field = r["field"]
    if field in HR_ONLY:
        out.append(check("D2", "Employee may change this field", "fail",
                         f"{field} changes through {HR_ONLY[field]} with its own approvals, not through the employee portal. Return it."))
    else:
        out.append(check("D2", "Employee may change this field", "pass", f"{field} is open to employee self-service."))
        need = SELF_SERVICE.get(field)
        if need:
            out.append(check("D3", "Supporting document", "pass" if r["document"] else "fail",
                             f"Copy of the {need} attached and readable." if r["document"] else f"{field} needs a copy of the {need}; none attached."))
        else:
            out.append(check("D3", "Supporting document", "pass", f"No document needed for {field.lower()}."))
    other = [x for x in change_requests() if x["request_id"] != r["request_id"] and x["employee_id"] == r["employee_id"] and x["field"] == field]
    older = [x for x in other if (x["submitted_date"], x["request_id"]) < (r["submitted_date"], r["request_id"])]
    if older:   # the newer request waits for the older one
        out.append(check("D4", "No other open change to this field", "fail",
                         f"{older[0]['request_id']} already changes {field.lower()} (submitted {older[0]['submitted_date']}). Settle that one first."))
    elif other:
        out.append(check("D4", "No other open change to this field", "warn",
                         f"{other[0]['request_id']}, submitted later, changes the same field. Settle this one first."))
    else:
        out.append(check("D4", "No other open change to this field", "pass", "Only open change to this field."))
    if field in TAX_FIELDS:
        late = _d(r["submitted_date"]).day > PAYROLL_CUTOFF_DAY
        out.append(check("D5", f"Payroll cut-off (day {PAYROLL_CUTOFF_DAY})", "warn" if late else "pass",
                         "Submitted after the cut-off: the tax status changes in next month's payroll." if late else "In time for this month's payroll."))
    if field == "Education level" and r["old_value"] in EDU and r["new_value"] in EDU and EDU.index(r["new_value"]) < EDU.index(r["old_value"]):
        out.append(check("D5", "Higher than the level on record", "warn", f"{r['new_value']} is below {r['old_value']}. Confirm it is a correction, not a typing slip."))
    return out


# --------------------------------------------------------------------------- on duty (business travel and field duty)
# Illustrative policy, USD: daily allowance by destination type, lodging cap per night, notice and declaration windows.
DUTY_PLACES = {"Surabaya plant": "Plant", "Medan site": "Remote site", "Balikpapan site": "Remote site",
               "Semarang branch": "Branch", "Makassar office": "Branch", "Jakarta HQ": "Head office"}
DUTY_DAILY = {"Plant": 30.0, "Remote site": 45.0, "Branch": 30.0, "Head office": 25.0}
DUTY_LODGING = 60.0             # per night, all destinations
DUTY_NOTICE_DAYS = 3            # a request reaches HR at least three days before departure
DUTY_DECLARE_DAYS = 7           # the declaration and receipts are due within seven days of return
DUTY_PURPOSES = ["Equipment audit", "Site inspection", "Client visit", "Training delivery", "Vendor meeting", "Commissioning support"]
# (stage, start offset from today, days, advance factor) – factor > 1 asks for more than the policy allows
DUTY_PLAN = [("Request", 9, 3, 1.0), ("Request", 2, 2, 1.0), ("Request", 14, 4, 1.35), ("Request", 6, 3, 1.0), ("Request", 11, 2, 0.8),
             ("Declaration", -9, 3, 1.0), ("Declaration", -21, 4, 1.0), ("Declaration", -12, 2, 1.0),
             ("Cancellation", 5, 3, 1.0), ("Cancellation", -1, 2, 1.0)]


def duty_allowance(place: str, days: int) -> float:
    return round(DUTY_DAILY[DUTY_PLACES[place]] * days + DUTY_LODGING * max(days - 1, 0), 2)


@lru_cache(maxsize=1)
def duty_requests() -> list[dict]:
    """Ten synthetic on duty items from the travel desk (stable): requests before the trip, declarations after it, cancellations."""
    t = today()
    active = sorted((e for e in demos._employees() if demos.active_on(e, t)), key=lambda e: e["employee_id"])
    places = list(DUTY_PLACES)
    out = []
    for i, (stage, off, days, factor) in enumerate(DUTY_PLAN):
        emp = active[(i * 433 + 91) % len(active)]
        start = t + timedelta(days=off)
        if i == 3:   # the same engineer is booked twice: this trip overlaps the first request, so the inbox holds one clash to catch
            emp, start = active[91 % len(active)], t + timedelta(days=DUTY_PLAN[0][1] + 1)
        end = start + timedelta(days=days - 1)
        place = places[(i * 5 + 1) % len(places)]
        if place == "Jakarta HQ" and emp["location"].startswith("Jakarta"):
            place = "Medan site"
        allowed = duty_allowance(place, days)
        rid = f"OD-2609-{i + 1:03d}"
        seed = zlib.crc32(rid.encode())
        submitted = (start - timedelta(days=1 if i == 1 else 4 + seed % 5)) if stage != "Declaration" else end + timedelta(days=2 if i != 6 else 13)
        if stage == "Cancellation":
            submitted = min(t, start - timedelta(days=1)) if i == 8 else t
        r = {"request_id": rid, "employee_id": emp["employee_id"], "stage": stage, "destination": place, "purpose": DUTY_PURPOSES[i % len(DUTY_PURPOSES)],
             "start_date": start.isoformat(), "end_date": end.isoformat(), "days": days, "advance": round(allowed * factor, 2), "allowed": allowed,
             "submitted_date": min(submitted, t).isoformat(), "receipts": stage != "Declaration" or i != 7}
        if stage == "Declaration":
            r["spent"] = round(allowed * (0.86 if i == 5 else 1.12), 2)
        out.append(r)
    return out


def duty_checks(r: dict, emp: dict) -> list[dict]:
    out = []
    start, end = _d(r["start_date"]), _d(r["end_date"])
    ok = demos.active_on(emp, start) and demos.active_on(emp, end)
    out.append(check("U1", "Employed on the travel dates", "pass" if ok else "fail",
                     "Active from departure to return." if ok else "Not employed for the whole trip."))
    if r["stage"] == "Request":
        notice = (start - _d(r["submitted_date"])).days
        out.append(check("U2", f"{DUTY_NOTICE_DAYS} days' notice", "pass" if notice >= DUTY_NOTICE_DAYS else "warn",
                         f"Reached HR {notice} day(s) before departure." + ("" if notice >= DUTY_NOTICE_DAYS else " Allowed, but the travel desk books at short notice.")))
        lv = [x for x in leave_by_emp().get(r["employee_id"], []) if x["status"] not in ("Rejected",) and _d(x["start_date"]) <= end and _d(x["end_date"]) >= start]
        out.append(check("U3", "No leave on the travel dates", "fail" if lv else "pass",
                         f"{lv[0]['leave_type']} {lv[0]['request_id']} runs {lv[0]['start_date']} to {lv[0]['end_date']}. Move the trip or cancel the leave first." if lv
                         else "No leave on these dates."))
        other = [x for x in duty_requests() if x["request_id"] != r["request_id"] and x["employee_id"] == r["employee_id"] and x["stage"] == "Request"
                 and _d(x["start_date"]) <= end and _d(x["end_date"]) >= start]
        older = [x for x in other if (x["submitted_date"], x["request_id"]) < (r["submitted_date"], r["request_id"])]
        if older:   # the later booking waits for the earlier one
            out.append(check("U4", "No other trip on these dates", "fail",
                             f"{older[0]['request_id']} already books {older[0]['destination']} from {older[0]['start_date']} to {older[0]['end_date']}. Settle that one first."))
        elif other:
            out.append(check("U4", "No other trip on these dates", "warn", f"{other[0]['request_id']}, sent later, overlaps this trip. Settle this one first."))
        else:
            out.append(check("U4", "No other trip on these dates", "pass", "Only trip on these dates."))
        out.append(check("U5", "Advance within policy", "pass" if r["advance"] <= r["allowed"] + 0.005 else "fail",
                         f"USD {r['advance']:,.2f} asked; policy allows USD {r['allowed']:,.2f} for {r['days']} day(s) at {r['destination']} "
                         f"(USD {DUTY_DAILY[DUTY_PLACES[r['destination']]]:g} a day + USD {DUTY_LODGING:g} a night)."
                         + ("" if r["advance"] <= r["allowed"] + 0.005 else " Return it to be corrected.")))
    elif r["stage"] == "Declaration":
        late = (_d(r["submitted_date"]) - end).days
        out.append(check("U6", f"Declared within {DUTY_DECLARE_DAYS} days of return", "pass" if late <= DUTY_DECLARE_DAYS else "warn",
                         f"Declared {late} day(s) after return." + ("" if late <= DUTY_DECLARE_DAYS else " Late: note it in the employee's file.")))
        out.append(check("U7", "Receipts attached", "pass" if r["receipts"] else "fail",
                         "Lodging and transport receipts attached." if r["receipts"] else "No receipts for lodging or transport: return the declaration."))
        diff = round(r["spent"] - r["advance"], 2)
        capped = round(min(r["spent"], r["allowed"]) - r["advance"], 2)
        out.append(check("U8", "Settlement against the advance", "pass" if r["spent"] <= r["allowed"] else "warn",
                         (f"Spent USD {r['spent']:,.2f} of a USD {r['advance']:,.2f} advance. " +
                          (f"USD {-diff:,.2f} comes back through payroll." if diff < 0 else f"USD {capped:,.2f} is paid back to the employee")) +
                         ("" if r["spent"] <= r["allowed"] else f", capped at the policy of USD {r['allowed']:,.2f}.")))
    else:
        started = start <= _d(r["submitted_date"])
        out.append(check("U9", "Cancelled before departure", "warn" if started else "pass",
                         "Cancelled on or after the departure date: ask the travel desk about tickets already used." if started else "Cancelled before departure."))
        out.append(check("U10", "Advance recovered", "pass", f"USD {r['advance']:,.2f} advance is deducted in the next payroll unless the employee returns it first."))
    return out

# --------------------------------------------------------------------------- reimbursement (benefit plans by grade, yearly limits)
# Illustrative plans, USD a year. The plan follows the grade; fixed-term staff get the phone and internet benefit only.
REIMB_PLANS = {"Staff": ("G1", "G2", "G3"), "Senior": ("G4", "G5", "G6"), "Manager": ("G7", "G8", "G9")}
REIMB_LIMITS = {"Phone & internet": {"Staff": 120.0, "Senior": 180.0, "Manager": 300.0},
                "Fitness": {"Staff": 150.0, "Senior": 200.0, "Manager": 300.0},
                "Professional course": {"Staff": 300.0, "Senior": 600.0, "Manager": 1200.0},
                "Work equipment": {"Staff": 100.0, "Senior": 150.0, "Manager": 250.0}}
REIMB_FIXED_TERM = ("Phone & internet",)
REIMB_RECEIPT_DAYS = 60          # a receipt older than this is refused
REIMB_TYPES = list(REIMB_LIMITS)
# (type, amount, receipt age in days, receipt attached)
REIMB_PLAN = [("Phone & internet", 28.0, 6, True), ("Fitness", 95.0, 12, True), ("Professional course", 450.0, 20, True),
              ("Work equipment", 64.5, 3, True), ("Phone & internet", 28.0, 9, True), ("Fitness", 60.0, 75, True),
              ("Professional course", 260.0, 15, False), ("Work equipment", 180.0, 8, True), ("Fitness", 40.0, 4, True),
              ("Phone & internet", 31.0, 2, True)]


def reimb_plan(emp: dict) -> str:
    return next((k for k, grades in REIMB_PLANS.items() if emp["grade"] in grades), "Staff")


def reimb_used(employee_id: str, rtype: str, limit: float) -> float:
    """Synthetic amount already paid this year for one benefit (stable per employee and type)."""
    seed = zlib.crc32(f"{employee_id}:{rtype}".encode())
    return round(limit * ((seed % 9) / 10), 2)


def reimb_balance(emp: dict) -> list[dict]:
    plan, fixed = reimb_plan(emp), emp["employment_type"] == "Fixed Term"
    out = []
    for t in REIMB_TYPES:
        covered = not fixed or t in REIMB_FIXED_TERM
        limit = REIMB_LIMITS[t][plan] if covered else 0.0
        used = reimb_used(emp["employee_id"], t, limit) if covered else 0.0
        out.append({"type": t, "covered": covered, "limit": limit, "used": used, "left": round(limit - used, 2)})
    return out


@lru_cache(maxsize=1)
def reimb_requests() -> list[dict]:
    """Ten synthetic reimbursement requests from the employee portal (stable)."""
    t = today()
    active = sorted((e for e in demos._employees() if demos.active_on(e, t)), key=lambda e: e["employee_id"])
    perm = [e for e in active if e["employment_type"] == "Permanent"]
    fixed = [e for e in active if e["employment_type"] == "Fixed Term"]
    out = []
    for i, (rtype, amount, age, receipt) in enumerate(REIMB_PLAN):
        emp = (fixed if i == 8 else perm)[(i * 613 + 57) % len(fixed if i == 8 else perm)]
        if i == 4:      # the same phone bill sent twice by one employee: the inbox holds one duplicate to catch
            emp = perm[57 % len(perm)]
        rid = f"RB-2609-{i + 1:03d}"
        submitted = t - timedelta(days=(i * 3) % 11)
        out.append({"request_id": rid, "employee_id": emp["employee_id"], "type": rtype, "amount": amount,
                    "receipt_date": (submitted - timedelta(days=age)).isoformat(), "submitted_date": submitted.isoformat(), "receipt": receipt})
    return out


def reimb_checks(r: dict, emp: dict) -> list[dict]:
    out = []
    ok = demos.active_on(emp, _d(r["receipt_date"])) and demos.active_on(emp, _d(r["submitted_date"]))
    out.append(check("R1", "Employed on the receipt date", "pass" if ok else "fail", "Checked against join and separation dates." if ok else "Not employed when the cost was made."))
    bal = {b["type"]: b for b in reimb_balance(emp)}[r["type"]]
    plan = reimb_plan(emp)
    out.append(check("R2", "Covered by the employee's plan", "pass" if bal["covered"] else "fail",
                     f"{plan} plan ({emp['grade']}) covers {r['type'].lower()} up to USD {bal['limit']:,.0f} a year." if bal["covered"]
                     else f"Fixed-term staff are covered for {', '.join(x.lower() for x in REIMB_FIXED_TERM)} only."))
    age = (_d(r["submitted_date"]) - _d(r["receipt_date"])).days
    if not r["receipt"]:
        out.append(check("R3", "Receipt attached and recent", "fail", "No receipt attached: return to the employee."))
    else:
        out.append(check("R3", "Receipt attached and recent", "pass" if age <= REIMB_RECEIPT_DAYS else "fail",
                         f"Receipt dated {r['receipt_date']}, {age} day(s) before the request." +
                         ("" if age <= REIMB_RECEIPT_DAYS else f" Older than {REIMB_RECEIPT_DAYS} days: the plan does not pay it.")))
    if bal["covered"]:
        left = max(bal["left"], 0)
        out.append(check("R4", "Within the yearly balance", "pass" if r["amount"] <= left + 0.005 else "warn",
                         f"USD {bal['used']:,.2f} of USD {bal['limit']:,.0f} used, USD {left:,.2f} left; this request is USD {r['amount']:,.2f}." +
                         ("" if r["amount"] <= left + 0.005 else f" Only USD {left:,.2f} can be paid.")))
    dup = [x for x in reimb_requests() if x["request_id"] != r["request_id"] and x["employee_id"] == r["employee_id"] and x["type"] == r["type"]
           and abs(x["amount"] - r["amount"]) < 0.01 and abs((_d(x["receipt_date"]) - _d(r["receipt_date"])).days) <= 31]
    older = [x for x in dup if (x["submitted_date"], x["request_id"]) < (r["submitted_date"], r["request_id"])]
    out.append(check("R5", "Not a duplicate", "warn" if dup else "pass",
                     (f"Same amount as {dup[0]['request_id']} for the same month." + (" Pay only one." if older else "")) if dup else "No similar request this month."))
    return out


# --------------------------------------------------------------------------- loans
# Illustrative policy (BUSINESS_RULES.md, "Loan request"): limit per type, longest term, who may apply.
LOAN_POLICY = {
    "Employee advance": {"max": None, "months": 3, "fixed_term": True, "service_months": 3},     # max = one month of base pay
    "Transport": {"max": 3000.0, "months": 24, "fixed_term": False, "service_months": 12},
    "Housing support": {"max": 6000.0, "months": 36, "fixed_term": False, "service_months": 12},
}
LOAN_TYPES = list(LOAN_POLICY)
LOAN_MAX_SHARE = 30.0            # all loan installments together may take at most this share of last month's gross pay
# (type, principal, months)
LOAN_PLAN = [("Employee advance", 400.0, 2), ("Transport", 1800.0, 18), ("Housing support", 4800.0, 36), ("Transport", 3600.0, 24),
             ("Employee advance", 2500.0, 3), ("Housing support", 5000.0, 12), ("Transport", 1200.0, 12), ("Employee advance", 300.0, 1)]


@lru_cache(maxsize=1)
def last_pay() -> dict[str, dict]:
    period = max(r["period"] for r in hris.table("hr_payroll"))
    return {r["employee_id"]: r for r in hris.table("hr_payroll") if r["period"] == period}


@lru_cache(maxsize=1)
def active_loans() -> dict[str, list[dict]]:
    out = defaultdict(list)
    for r in hris.table("hr_loans"):
        if r["status"] == "Active":
            out[r["employee_id"]].append(r)
    return out


def _add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def loan_schedule(principal: float, months: int, submitted: date) -> dict:
    first = _add_months(submitted.replace(day=1), 1)
    last = _add_months(first, months - 1)
    inst = round(principal / months, 2)
    return {"installment": inst, "last_installment": round(principal - inst * (months - 1), 2),
            "first_period": first.strftime("%Y-%m"), "last_period": last.strftime("%Y-%m"), "months": months}


@lru_cache(maxsize=1)
def loan_requests() -> list[dict]:
    """Eight synthetic loan requests from the employee portal (stable)."""
    t = today()
    pay = last_pay()
    active = sorted((e for e in demos._employees() if demos.active_on(e, t) and e["employee_id"] in pay), key=lambda e: e["employee_id"])
    perm = [e for e in active if e["employment_type"] == "Permanent" and (t - _d(e["join_date"])).days > 400]
    fixed = [e for e in active if e["employment_type"] == "Fixed Term"]
    with_transport = [e for e in perm if any(x["loan_type"] == "Transport" for x in active_loans().get(e["employee_id"], []))]
    out = []
    for i, (ltype, principal, months) in enumerate(LOAN_PLAN):
        pool = fixed if i == 5 else with_transport if i == 6 else perm      # 5: fixed-term asks for housing; 6: already repays a transport loan
        emp = pool[(i * 389 + 41) % len(pool)]
        submitted = t - timedelta(days=(i * 2) % 7)
        out.append({"request_id": f"LR-2609-{i + 1:03d}", "employee_id": emp["employee_id"], "type": ltype, "principal": principal,
                    "months": months, "submitted_date": submitted.isoformat()})
    return out


def loan_checks(r: dict, emp: dict) -> list[dict]:
    pol, t = LOAN_POLICY[r["type"]], _d(r["submitted_date"])
    out = []
    service = (t.year - _d(emp["join_date"]).year) * 12 + t.month - _d(emp["join_date"]).month
    fixed = emp["employment_type"] == "Fixed Term"
    if fixed and not pol["fixed_term"]:
        out.append(check("N1", "Eligible for this loan", "fail", f"{r['type']} loans are for permanent staff; fixed-term staff can ask for an employee advance."))
    else:
        ok = service >= pol["service_months"]
        out.append(check("N1", "Eligible for this loan", "pass" if ok else "fail",
                         f"{emp['employment_type']}, {service} month(s) of service; {r['type'].lower()} needs {pol['service_months']}." if ok
                         else f"Only {service} month(s) of service; {r['type'].lower()} needs {pol['service_months']}."))
    pay = last_pay().get(emp["employee_id"])
    cap = pol["max"] if pol["max"] is not None else (pay["base_pay"] if pay else 0.0)
    within = r["principal"] <= cap + 0.005 and r["months"] <= pol["months"]
    out.append(check("N2", "Within the limit for this type", "pass" if within else "fail",
                     f"Up to USD {cap:,.2f} over at most {pol['months']} month(s)" + (" (one month of base pay)" if pol["max"] is None else "") +
                     f"; requested USD {r['principal']:,.2f} over {r['months']}."))
    sch = loan_schedule(r["principal"], r["months"], t)
    loans = active_loans().get(emp["employee_id"], [])
    current = round(sum(x["monthly_deduction"] for x in loans), 2)
    if pay and pay["gross_pay"]:
        share = (current + sch["installment"]) / pay["gross_pay"] * 100
        out.append(check("N3", "Installments affordable", "pass" if share <= LOAN_MAX_SHARE else "fail",
                         f"USD {current:,.2f} already deducted each month plus USD {sch['installment']:,.2f} new = {share:.0f}% of last gross pay "
                         f"(USD {pay['gross_pay']:,.2f}); the limit is {LOAN_MAX_SHARE:.0f}%."))
    else:
        out.append(check("N3", "Installments affordable", "fail", "No payslip in the last period to measure against."))
    same = [x for x in loans if x["loan_type"] == r["type"]]
    out.append(check("N4", "No open loan of the same type", "fail" if same else "pass",
                     f"{same[0]['loan_id']} still has USD {same[0]['outstanding']:,.2f} to repay; settle it first." if same else "None open."))
    end = _d(emp["terminate_date"]) if emp.get("terminate_date") else None
    last_day = _add_months(_d(sch["last_period"] + "-01"), 1) - timedelta(days=1)
    if end and end < last_day:
        out.append(check("N5", "Repaid before the leaving date", "fail", f"Last installment {sch['last_period']}, but employment ends {end.isoformat()}."))
    else:
        out.append(check("N5", "Repaid before the leaving date", "pass", f"Last installment {sch['last_period']}; no leaving date before it."))
    return out


def item(kind: str, r: dict) -> dict | None:
    emp = hris.emp_index().get(r["employee_id"])
    if not emp:
        return None
    base = {"employee_id": emp["employee_id"], "full_name": emp["full_name"], "department": emp["department"], "job_title": emp["job_title"], "location": emp["location"]}
    if kind == "leave":
        checks = leave_checks(r, emp)
        x = {**base, "id": r["request_id"], "kind": "leave", "type": r["leave_type"], "submitted": r["submitted_date"],
             "summary": f"{r['days']} day(s), {r['start_date']} to {r['end_date']}", "days": r["days"], "start_date": r["start_date"], "end_date": r["end_date"],
             "origin": "Supervisor approved" if r["status"] == "Waiting manager" else "New from employee portal"}
    elif kind == "overtime":
        checks = overtime_checks(r, emp)
        x = {**base, "id": r["claim_id"], "kind": "overtime", "type": "Overtime", "submitted": r["work_date"],
             "summary": f"{r['hours']:g} h on {r['work_date']} ({r['day_type'].lower()})", "hours": r["hours"], "day_type": r["day_type"], "origin": "From time clock"}
    elif kind == "change":
        checks = change_checks(r, emp)
        x = {**base, "id": r["request_id"], "kind": "change", "type": f"Data change: {r['field']}", "submitted": r["submitted_date"],
             "summary": f"{r['old_value']} → {r['new_value']}", "field": r["field"], "old_value": r["old_value"], "new_value": r["new_value"],
             "origin": "From employee portal"}
    elif kind == "duty":
        checks = duty_checks(r, emp)
        money = f"USD {r['advance']:,.2f} advance" + (f", USD {r['spent']:,.2f} spent" if r["stage"] == "Declaration" else "")
        x = {**base, "id": r["request_id"], "kind": "duty", "type": f"On duty {r['stage'].lower()}", "submitted": r["submitted_date"],
             "summary": f"{r['destination']} · {r['start_date']} to {r['end_date']} · {money}", "stage": r["stage"], "destination": r["destination"],
             "purpose": r["purpose"], "start_date": r["start_date"], "end_date": r["end_date"], "advance": r["advance"],
             "origin": "From the travel desk"}
    elif kind == "reimb":
        checks = reimb_checks(r, emp)
        x = {**base, "id": r["request_id"], "kind": "reimb", "type": f"Reimbursement: {r['type'].lower()}", "submitted": r["submitted_date"],
             "summary": f"USD {r['amount']:,.2f} · receipt {r['receipt_date']}", "amount": r["amount"], "benefit": r["type"],
             "plan": f"{reimb_plan(emp)} plan ({emp['grade']}, {emp['employment_type'].lower()})", "balance": reimb_balance(emp),
             "origin": "From employee portal"}
    elif kind == "loan":
        checks = loan_checks(r, emp)
        sch = loan_schedule(r["principal"], r["months"], _d(r["submitted_date"]))
        x = {**base, "id": r["request_id"], "kind": "loan", "type": f"Loan: {r['type'].lower()}", "submitted": r["submitted_date"],
             "summary": f"USD {r['principal']:,.2f} over {r['months']} month(s) · USD {sch['installment']:,.2f} a month", "principal": r["principal"],
             "loan_type": r["type"], "schedule": sch, "current_loans": [{"loan_id": x["loan_id"], "type": x["loan_type"], "monthly": x["monthly_deduction"],
             "outstanding": x["outstanding"]} for x in active_loans().get(emp["employee_id"], [])], "origin": "From employee portal"}
    else:
        checks = claim_checks(r, emp)
        x = {**base, "id": r["claim_id"], "kind": "claim", "type": f"{r['category']} claim", "submitted": r["claim_date"],
             "summary": f"USD {r['amount']:,.2f} · {r['category'].lower()}", "amount": r["amount"], "origin": "From claims app"}
    age = (today() - _d(x["submitted"])).days
    x.update(checks=checks, blocking=any(c["result"] == "fail" for c in checks), warnings=sum(c["result"] == "warn" for c in checks),
             age_days=age, due=("Overdue" if age > SLA_DAYS else "Due today" if age == SLA_DAYS else f"Due in {SLA_DAYS - age} d"))
    return x


@lru_cache(maxsize=1)
def inbox_items() -> list[dict]:
    """The 60 most recent requests that need HR (pending leave, pending overtime, submitted or receipt-less claims), plus open data changes."""
    since = (today() - timedelta(days=14)).isoformat()
    leave = sorted((r for r in hris.table("hr_leave_requests") if r["status"].startswith("Waiting") and r["submitted_date"] >= since),
                   key=lambda r: r["submitted_date"], reverse=True)[:26]
    ot = sorted((r for r in hris.table("hr_overtime") if r["status"] == "Pending" and r["work_date"] >= since),
                key=lambda r: (r["work_date"], r["claim_id"]), reverse=True)[:20]
    cl = sorted((r for r in hris.table("hr_claims") if r["status"] in ("Submitted", "Needs receipt") and r["claim_date"] >= since),
                key=lambda r: r["claim_date"], reverse=True)[:14]
    out = [item("leave", r) for r in leave] + [item("overtime", r) for r in ot] + [item("claim", r) for r in cl] + [item("change", r) for r in change_requests()] + [item("duty", r) for r in duty_requests()] + [item("reimb", r) for r in reimb_requests()] + [item("loan", r) for r in loan_requests()]
    return sorted([x for x in out if x], key=lambda x: (x["submitted"], x["id"]), reverse=True)


def backlog_counts() -> dict:
    since = (today() - timedelta(days=14)).isoformat()
    return {"leave": sum(1 for r in hris.table("hr_leave_requests") if r["status"].startswith("Waiting") and r["submitted_date"] < since),
            "overtime": sum(1 for r in hris.table("hr_overtime") if r["status"] == "Pending" and r["work_date"] < since),
            "claims": sum(1 for r in hris.table("hr_claims") if r["status"] in ("Submitted", "Needs receipt") and r["claim_date"] < since)}


@router.get("/inbox")
def inbox(kind: str | None = Query(None, pattern="^(leave|overtime|claim|change|duty|reimb|loan)$")):
    items = inbox_items()
    if kind:
        items = [x for x in items if x["kind"] == kind]
    return {"as_of": today().isoformat(), "sla_days": SLA_DAYS, "items": items, "older_backlog": backlog_counts(),
            "counts": dict(Counter(x["kind"] for x in inbox_items()))}


@router.get("/today")
def today_board():
    """Anomalies and movements for the HR administrator's start-of-day view."""
    idx = hris.emp_index()
    period = max(r["period"] for r in hris.table("hr_attendance"))
    att = [r for r in hris.table("hr_attendance") if r["period"] == period]
    flags = []
    for r in att:
        e = idx.get(r["employee_id"])
        if not e or not demos.active_on(e, today()):
            continue
        why = []
        if r["missing_punches"] >= 2:
            why.append(f"{r['missing_punches']} missing punches")
        if r["absent_days"] >= 2:
            why.append(f"{r['absent_days']} unplanned absences")
        if r["late_count"] >= 5:
            why.append(f"late {r['late_count']} times")
        if why:
            flags.append({"employee_id": e["employee_id"], "full_name": e["full_name"], "department": e["department"], "reason": ", ".join(why),
                          "severity": len(why) + (r["absent_days"] >= 3) + (r["missing_punches"] >= 3)})
    flags.sort(key=lambda x: (-x["severity"], x["full_name"]))
    bal = [b for b in balances().values() if b["employee_id"] in idx and demos.active_on(idx[b["employee_id"]], today())]
    risk = [b for b in bal if b["carried_forward_days"] - b["expired_days"] - b["used_days"] > 3]
    since = today() - timedelta(days=30)
    moves = [{"date": e["join_date"], "kind": "Joined", "employee_id": e["employee_id"], "full_name": e["full_name"], "detail": f"{e['job_title']}, {e['department']}"}
             for e in demos._employees() if since < _d(e["join_date"]) <= today()]
    moves += [{"date": e["terminate_date"], "kind": "Leaving" if _d(e["terminate_date"]) > today() else "Left", "employee_id": e["employee_id"], "full_name": e["full_name"],
               "detail": e["terminate_category"] or ""} for e in demos._employees() if e["terminate_date"] and since < _d(e["terminate_date"]) <= today() + timedelta(days=30)]
    moves += [{"date": c["effective_date"], "kind": c["event_type"], "employee_id": c["employee_id"], "full_name": idx.get(c["employee_id"], {}).get("full_name", c["employee_id"]),
               "detail": f"{c['department']} · grade {c['grade']}"} for c in hris.table("hr_career") if since < _d(c["effective_date"]) <= today() + timedelta(days=30)]
    moves.sort(key=lambda m: m["date"], reverse=True)
    return {"as_of": today().isoformat(), "period": period, "attendance_flags": flags[:8], "attendance_flag_count": len(flags),
            "carryover_risk_count": len(risk), "movements": moves[:10], "movement_counts": dict(Counter(m["kind"] for m in moves))}


# --------------------------------------------------------------------------- workflow
STATES = ("Submitted", "Verified", "Approved", "Rejected", "Returned to employee")
TRANSITIONS = {"verify": ("Submitted",), "approve": ("Verified",), "reject": ("Verified",), "return": ("Submitted", "Verified")}


class NewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_id: str = Field(max_length=12)
    kind: Literal["leave", "overtime", "claim", "change", "duty", "reimb", "loan"]
    leave_type: Literal["Annual leave", "Sick leave", "Marriage leave", "Bereavement leave"] = "Annual leave"
    start_date: date | None = None
    days: int = Field(1, ge=1, le=30)
    hours: float = Field(2, gt=0, le=16)
    day_type: Literal["Workday", "Rest day", "Public holiday"] = "Workday"
    category: Literal["Outpatient", "Dental", "Optical"] = "Outpatient"
    amount: float = Field(25, gt=0, le=5000)
    principal: float = Field(400, gt=0, le=6000)       # loans: the policy for the chosen type sets the real limit (check N2)
    document: bool = True
    destination: Literal["Surabaya plant", "Medan site", "Balikpapan site", "Semarang branch", "Makassar office", "Jakarta HQ"] = "Surabaya plant"
    advance: float | None = Field(None, ge=0, le=5000)
    benefit: Literal["Phone & internet", "Fitness", "Professional course", "Work equipment"] = "Phone & internet"
    loan_type: Literal["Employee advance", "Transport", "Housing support"] = "Employee advance"
    months: int = Field(1, ge=1, le=60)
    field: Literal["Home address", "Mobile phone", "Emergency contact", "Marital status", "Dependants", "Education level", "Job title", "Department"] = "Home address"


class ActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["verify", "approve", "reject", "return"]
    state: Literal["Submitted", "Verified", "Approved", "Rejected", "Returned to employee"]
    actor_role: Literal["HR administrator", "HR manager"]
    verified_by_role: Literal["HR administrator", "HR manager"] | None = None
    note: str = Field("", max_length=400)
    blocking: bool = False
    request: NewRequest | None = None        # for a request typed in the demo: what was submitted, so the server can rerun its checks


def decide(body: ActionIn) -> dict:
    """Apply one workflow action. Raises 409 with a plain reason when the rules do not allow it."""
    note = body.note.strip()
    if body.state not in TRANSITIONS[body.action]:
        raise HTTPException(409, f"Cannot {body.action} a request that is {body.state.lower()}.")
    if body.action == "verify":
        if body.actor_role != "HR administrator":
            raise HTTPException(409, "Verification is done by the HR administrator.")
        if body.blocking and len(note) < 15:
            raise HTTPException(409, "A check failed. Return the request, or record why you override it (at least 15 characters).")
        new = "Verified"
    elif body.action == "approve":
        if body.actor_role != "HR manager":
            raise HTTPException(409, "Only the HR manager can approve. Switch the acting role to HR manager.")
        if body.verified_by_role == body.actor_role:
            raise HTTPException(409, "The person who verified cannot also approve.")
        new = "Approved"
    else:
        if len(note) < 5:
            raise HTTPException(409, "Give a short reason the employee will see.")
        new = "Rejected" if body.action == "reject" else "Returned to employee"
    labels = {"verify": "Verified" + (" with override" if body.blocking else ""), "approve": "Approved", "reject": "Rejected", "return": "Returned to employee"}
    return {"state": new, "event": {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "actor": body.actor_role,
                                    "action": labels[body.action], "from": body.state, "to": new, "note": note}}


@router.post("/requests/{request_id}/action")
def act(request_id: str, body: ActionIn):
    known = {x["id"]: x for x in inbox_items()}
    if request_id in known:
        blocking = known[request_id]["blocking"]
    elif request_id.startswith("NEW-"):
        if body.request is None:
            raise HTTPException(409, "Submit the request again so its checks can be run.")
        x = new_request(body.request)
        if request_id != x["id"] and not request_id.startswith(x["id"] + "-"):
            raise HTTPException(409, "The request does not match what was submitted.")
        blocking = x["blocking"]
    else:
        raise HTTPException(404, "Request not found in the inbox.")
    return decide(body.model_copy(update={"blocking": blocking}))  # the server's checks, not the browser's claim


@router.post("/requests")
def new_request(body: NewRequest):
    """Run the same checks on a request typed in the demo (as if the employee had submitted it today)."""
    if body.employee_id not in hris.emp_index():
        raise HTTPException(404, "Employee not found.")
    rid = f"NEW-{body.kind[:2].upper()}-{zlib.crc32(body.model_dump_json().encode()) % 100000:05d}"
    t = today()
    if body.kind == "leave":
        start = body.start_date or t + timedelta(days=10)
        end = start + timedelta(days=body.days - 1)
        r = {"request_id": rid, "employee_id": body.employee_id, "leave_type": body.leave_type, "submitted_date": t.isoformat(),
             "start_date": start.isoformat(), "end_date": end.isoformat(), "days": body.days, "status": "Waiting supervisor"}
        x = item("leave", r)
        need = DOC_REQUIRED.get(body.leave_type)
        if body.leave_type != "Annual leave" and need is not None and body.days > need:
            for c in x["checks"]:
                if c["code"] == "L2":
                    c.update(result="pass", detail="Document attached and readable.") if body.document else \
                        c.update(result="fail", detail=f"{body.leave_type} needs a supporting document" + (f" when longer than {need} day(s)" if need else "") + "; none attached.")
    elif body.kind == "overtime":
        wd = body.start_date or t
        x = item("overtime", {"claim_id": rid, "employee_id": body.employee_id, "work_date": wd.isoformat(), "day_type": body.day_type, "hours": body.hours, "status": "Pending"})
    elif body.kind == "change":
        emp = hris.emp_index()[body.employee_id]
        old_v, new_v = change_values(body.field, emp, zlib.crc32(rid.encode()))
        x = item("change", {"request_id": rid, "employee_id": body.employee_id, "field": body.field, "old_value": old_v, "new_value": new_v,
                            "submitted_date": t.isoformat(), "document": body.document})
    elif body.kind == "duty":
        start = body.start_date or t + timedelta(days=7)
        allowed = duty_allowance(body.destination, body.days)
        x = item("duty", {"request_id": rid, "employee_id": body.employee_id, "stage": "Request", "destination": body.destination, "purpose": "Typed in this demo",
                          "start_date": start.isoformat(), "end_date": (start + timedelta(days=body.days - 1)).isoformat(), "days": body.days,
                          "advance": round(allowed if body.advance is None else body.advance, 2), "allowed": allowed, "submitted_date": t.isoformat(), "receipts": True})
    elif body.kind == "reimb":
        x = item("reimb", {"request_id": rid, "employee_id": body.employee_id, "type": body.benefit, "amount": round(body.amount, 2),
                           "receipt_date": (t - timedelta(days=2)).isoformat(), "submitted_date": t.isoformat(), "receipt": body.document})
    elif body.kind == "loan":
        x = item("loan", {"request_id": rid, "employee_id": body.employee_id, "type": body.loan_type, "principal": round(body.principal, 2),
                          "months": body.months, "submitted_date": t.isoformat()})
    else:
        x = item("claim", {"claim_id": rid, "employee_id": body.employee_id, "category": body.category, "claim_date": t.isoformat(),
                           "amount": round(body.amount, 2), "approved_amount": None, "status": "Submitted" if body.document else "Needs receipt"})
        x["checks"][0].update(result="pass", detail="Itemised receipt attached.") if body.document else \
            x["checks"][0].update(result="fail", detail="No readable receipt: return to the employee.")
    x["origin"] = "Typed in this demo"
    x["blocking"] = any(c["result"] == "fail" for c in x["checks"])
    x["warnings"] = sum(c["result"] == "warn" for c in x["checks"])
    return x


@router.get("/sample-employees")
def sample_employees():
    """Eight active employees with different annual-leave balances, for typing a request in the demo."""
    idx = hris.emp_index()
    pool = sorted((b for b in balances().values() if b["employee_id"] in idx and demos.active_on(idx[b["employee_id"]], today())),
                  key=lambda b: b["employee_id"])
    picks, seen = [], set()
    for target in (0, 1, 2, 3, 5, 8, 11, 14):
        b = next((x for x in pool if round(x["available_days"]) == target and x["employee_id"] not in seen), None)
        if b:
            seen.add(b["employee_id"])
            e = idx[b["employee_id"]]
            picks.append({"employee_id": e["employee_id"], "full_name": e["full_name"], "department": e["department"], "available_days": b["available_days"]})
    return {"items": picks}


@router.get("/reimbursement-balance/{employee_id}")
def reimbursement_balance(employee_id: str):
    """Reimbursement Balance: the employee's plan and what is left of each yearly benefit limit."""
    emp = hris.emp_index().get(employee_id)
    if not emp:
        raise HTTPException(404, "Employee not found.")
    return {"employee_id": employee_id, "full_name": emp["full_name"], "grade": emp["grade"], "employment_type": emp["employment_type"],
            "plan": reimb_plan(emp), "year": today().year, "items": reimb_balance(emp)}



# --------------------------------------------------------------------------- loan upload & report
# Loan Upload & Report: HR uploads a spreadsheet (CSV) of loans approved outside the desk, e.g. by a committee.
# Each row is checked against the same policy as a loan request (N1-N5) plus file rules (U1-U4); nothing is stored.
# Rows that pass are returned with their schedule so the browser tab can add them to the outstanding-balance report.
UPLOAD_COLUMNS = ["approval_ref", "employee_id", "loan_type", "principal", "months", "first_deduction"]
UPLOAD_MAX_ROWS = 100
UPLOAD_MAX_CHARS = 20_000


class UploadedLoan(BaseModel):
    """A loan this browser tab already added to its report from an earlier upload."""
    model_config = ConfigDict(extra="forbid")
    approval_ref: str = Field(min_length=1, max_length=40)
    employee_id: str = Field(min_length=1, max_length=20)
    loan_type: Literal["Employee advance", "Transport", "Housing support"]
    installment: float = Field(gt=0, le=6000)


class LoanUploadIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    csv: str = Field(min_length=1, max_length=UPLOAD_MAX_CHARS)
    # loans already added in this tab count as open loans, so a second file cannot add the same type again
    existing: list[UploadedLoan] = Field(default_factory=list, max_length=500)


def _upload_template_rows() -> list[dict]:
    """Eight example rows: five that pass and three that each break one rule, so the check has something to show."""
    t = today()
    pay = last_pay()
    act = active_loans()
    pool = sorted((e for e in demos._employees() if demos.active_on(e, t) and e["employee_id"] in pay
                   and e["employment_type"] == "Permanent" and (t - _d(e["join_date"])).days > 400 and not act.get(e["employee_id"])),
                  key=lambda e: e["employee_id"])
    first = _add_months(t.replace(day=1), 1).strftime("%Y-%m")
    picks = [pool[(i * 211 + 17) % len(pool)] for i in range(6)]
    plan = [("Transport", 1500.0, 15), ("Housing support", 4200.0, 30), ("Employee advance", 300.0, 2), ("Transport", 900.0, 12),
            ("Housing support", 3000.0, 24), ("Transport", 3600.0, 18)]            # the last is above the transport limit
    rows = [{"approval_ref": f"LC-2609-{i + 1:02d}", "employee_id": e["employee_id"], "loan_type": ltype, "principal": f"{p:.2f}",
             "months": str(m), "first_deduction": first} for i, (e, (ltype, p, m)) in enumerate(zip(picks, plan))]
    with_loan = next(e for e in sorted(demos._employees(), key=lambda e: e["employee_id"])
                     if any(x["loan_type"] == "Transport" for x in act.get(e["employee_id"], [])) and demos.active_on(e, t))
    rows.append({"approval_ref": "LC-2609-07", "employee_id": with_loan["employee_id"], "loan_type": "Transport", "principal": "800.00",
                 "months": "8", "first_deduction": first})                         # already repays a transport loan
    rows.append({"approval_ref": "LC-2609-07", "employee_id": "EMP-99999", "loan_type": "Employee advance", "principal": "250.00",
                 "months": "1", "first_deduction": first})                         # unknown employee and a repeated reference
    return rows


@router.get("/loans/upload-template")
def loan_upload_template():
    """The columns the upload expects, with eight example rows (synthetic) to try the check with."""
    rows = _upload_template_rows()
    lines = [",".join(UPLOAD_COLUMNS)] + [",".join(r[c] for c in UPLOAD_COLUMNS) for r in rows]
    return {"columns": UPLOAD_COLUMNS, "csv": "\n".join(lines) + "\n", "max_rows": UPLOAD_MAX_ROWS,
            "policy": [{"type": k, "max": v["max"], "months": v["months"], "fixed_term": v["fixed_term"]} for k, v in LOAN_POLICY.items()],
            "max_share": LOAN_MAX_SHARE}


def _num(s: str) -> float | None:
    try:
        v = float(s.replace(",", ""))
    except (ValueError, AttributeError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def loan_report(extra: list[dict] | None = None) -> dict:
    """Outstanding-balance report: active loans by type, plus uploaded rows not yet deducted."""
    act = [r for r in hris.table("hr_loans") if r["status"] == "Active"]
    extra = extra or []
    rows = []
    for t in LOAN_TYPES:
        a = [r for r in act if r["loan_type"] == t]
        x = [r for r in extra if r["loan_type"] == t]
        rows.append({"loan_type": t, "loans": len(a), "outstanding": round(sum(r["outstanding"] for r in a), 2),
                     "monthly": round(sum(r["monthly_deduction"] for r in a), 2),
                     "uploaded": len(x), "uploaded_principal": round(sum(r["principal"] for r in x), 2),
                     "uploaded_monthly": round(sum(r["installment"] for r in x), 2)})
    tot = {k: round(sum(r[k] for r in rows), 2) for k in ("loans", "outstanding", "monthly", "uploaded", "uploaded_principal", "uploaded_monthly")}
    return {"currency": "USD", "rows": rows, "total": tot,
            "note": "Outstanding is what active loans still owe; uploaded loans count at their full principal until the first deduction."}


@router.post("/loans/upload")
def loan_upload(body: LoanUploadIn):
    """Check an uploaded CSV of approved loans row by row; return each row's result, the schedule and the report."""
    import csv as _csv
    import io

    text = body.csv.lstrip("\ufeff")
    reader = _csv.reader(io.StringIO(text))
    try:
        table = [r for r in reader if any(c.strip() for c in r)]
    except _csv.Error as e:
        raise HTTPException(422, f"The file could not be read as CSV: {e}.")
    if not table:
        raise HTTPException(422, "The file is empty.")
    head = [c.strip().lower() for c in table[0]]
    missing = [c for c in UPLOAD_COLUMNS if c not in head]
    if missing:
        raise HTTPException(422, f"Missing column(s): {', '.join(missing)}. The first row must name the columns: {', '.join(UPLOAD_COLUMNS)}.")
    data = table[1:]
    if not data:
        raise HTTPException(422, "The file has column names but no rows.")
    if len(data) > UPLOAD_MAX_ROWS:
        raise HTTPException(422, f"At most {UPLOAD_MAX_ROWS} rows per upload; this file has {len(data)}.")
    col = {c: head.index(c) for c in UPLOAD_COLUMNS}
    idx, t = hris.emp_index(), today()
    earliest = _add_months(t.replace(day=1), 1)
    latest = _add_months(earliest, 2)
    seen_refs: dict[str, int | str] = {x.approval_ref: "an earlier upload in this tab" for x in body.existing}
    accepted: dict[str, list[dict]] = defaultdict(list)        # earlier rows of this file, and of earlier uploads, count as open loans
    for x in body.existing:
        accepted[x.employee_id].append({"line": None, "approval_ref": x.approval_ref, "loan_type": x.loan_type, "installment": x.installment})
    out = []
    for n, raw in enumerate(data, start=2):
        cell = {c: (raw[i].strip() if i < len(raw) else "") for c, i in col.items()}
        problems: list[str] = []
        ref = cell["approval_ref"]
        if not ref:
            problems.append("U1 No approval reference.")
        elif ref in seen_refs:
            where = seen_refs[ref]
            problems.append(f"U1 Approval reference {ref} is already used " + (f"on row {where}." if isinstance(where, int) else f"in {where}."))
        else:
            seen_refs[ref] = n
        emp = idx.get(cell["employee_id"])
        if not emp:
            problems.append(f"U2 Employee {cell['employee_id'] or '(blank)'} is not on file.")
        elif not demos.active_on(emp, t):
            problems.append(f"U2 {emp['employee_id']} is not employed on {t.isoformat()}.")
        ltype = next((k for k in LOAN_TYPES if k.lower() == cell["loan_type"].lower()), None)
        if not ltype:
            problems.append(f"U3 Loan type '{cell['loan_type']}' is not one of: {', '.join(LOAN_TYPES)}.")
        principal, months = _num(cell["principal"]), _num(cell["months"])
        if principal is None or principal <= 0:
            problems.append("U3 Principal must be a positive amount in USD.")
        if months is None or months < 1 or months != int(months):
            problems.append("U3 Months must be a whole number of 1 or more.")
        try:
            fd = datetime.strptime(cell["first_deduction"], "%Y-%m").date()
        except ValueError:
            fd = None
            problems.append("U4 First deduction must be a month written as YYYY-MM.")
        if fd and not earliest <= fd <= latest:
            problems.append(f"U4 First deduction must be between {earliest:%Y-%m} and {latest:%Y-%m}; payroll for earlier months is closed.")
        row = {"line": n, "approval_ref": ref, "employee_id": cell["employee_id"], "full_name": emp["full_name"] if emp else None,
               "department": emp["department"] if emp else None, "loan_type": ltype or cell["loan_type"],
               "principal": round(principal, 2) if principal else principal, "months": int(months) if months and months == int(months) else months}
        if not problems and emp and ltype and fd:
            submitted = _add_months(fd, -1)                       # the schedule starts the month after "submission"
            r = {"type": ltype, "principal": round(principal, 2), "months": int(months), "submitted_date": submitted.isoformat()}
            for c in loan_checks(r, emp):
                if c["result"] == "fail":
                    problems.append(f"{c['code']} {c['label']}: {c['detail']}")
            sch = loan_schedule(r["principal"], r["months"], submitted)
            prev = accepted.get(emp["employee_id"], [])
            twin = next((x for x in prev if x["loan_type"] == ltype), None)
            if twin:
                where = f"row {twin['line']}" if twin["line"] else f"{twin['approval_ref']}, added in this tab from an earlier upload,"
                problems.append(f"N4 No open loan of the same type: {where} already uploads a {ltype.lower()} loan for this employee.")
            pay = last_pay().get(emp["employee_id"])
            if prev and pay and pay["gross_pay"]:
                current = sum(x["monthly_deduction"] for x in active_loans().get(emp["employee_id"], []))
                share = (current + sum(x["installment"] for x in prev) + sch["installment"]) / pay["gross_pay"] * 100
                if share > LOAN_MAX_SHARE:
                    problems.append(f"N3 Installments affordable: with the loans already uploaded for this employee, deductions reach {share:.0f}% of last gross pay; the limit is {LOAN_MAX_SHARE:.0f}%.")
            row.update({"installment": sch["installment"], "last_installment": sch["last_installment"], "first_period": sch["first_period"],
                        "last_period": sch["last_period"]})
        row["status"] = "rejected" if problems else "ready"
        row["problems"] = problems
        if not problems:
            accepted[emp["employee_id"]].append(row)
        out.append(row)
    ready = [r for r in out if r["status"] == "ready"]
    return {"rows": out, "ready": len(ready), "rejected": len(out) - len(ready),
            "principal": round(sum(r["principal"] for r in ready), 2), "monthly": round(sum(r["installment"] for r in ready), 2),
            "report": loan_report(ready), "stored": False}


@router.get("/loans/report")
def loan_report_view():
    """The outstanding-balance report on its own, before any upload."""
    return loan_report()
