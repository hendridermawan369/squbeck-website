"""Workflow builder engine: approval routes as data, validated and simulated before use.

A definition is a document type plus ordered steps. Each step names an approver role, an optional condition (all/any of
field-operator-value tests), a response time in business hours and an optional escalation role. A record follows every
step whose condition holds, in order. Pure functions; the same code routes the ERP demo's requisitions.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

DOCUMENTS: dict[str, dict] = {
    "purchase_requisition": {
        "label": "Purchase requisition",
        "fields": {"amount": {"label": "Amount (USD)", "kind": "num"},
                   "department": {"label": "Department", "kind": "text", "options": ["Warehouse Jakarta", "Warehouse Surabaya", "Warehouse Medan", "Modern trade", "General trade", "Key accounts"]},
                   "budget_status": {"label": "Budget status", "kind": "text", "options": ["Within budget", "Over budget"]}},
        "roles": ["Department head", "Procurement officer", "Finance manager", "Chief financial officer", "Director"],
    },
    "leave_request": {
        "label": "Leave request",
        "fields": {"days": {"label": "Days requested", "kind": "num"},
                   "leave_type": {"label": "Leave type", "kind": "text", "options": ["Annual leave", "Sick leave", "Marriage leave", "Compassionate leave"]},
                   "department": {"label": "Department", "kind": "text"}},
        "roles": ["Supervisor", "Department manager", "HR officer", "HR manager"],
    },
    "vendor_payment": {
        "label": "Vendor payment",
        "fields": {"amount": {"label": "Amount (USD)", "kind": "num"},
                   "bank_changed": {"label": "Bank details changed recently", "kind": "bool"},
                   "days_to_due": {"label": "Days until due", "kind": "num"}},
        "roles": ["Finance officer", "Finance manager", "Chief financial officer", "Director"],
    },
}
OPS = {"num": ["gt", "gte", "lt", "lte", "eq"], "text": ["eq", "neq", "in"], "bool": ["is"]}
OP_LABEL = {"gt": ">", "gte": "≥", "lt": "<", "lte": "≤", "eq": "=", "neq": "≠", "in": "is one of", "is": "is"}

DEFAULTS: dict[str, dict] = {
    "purchase_requisition": {"name": "Purchase requisition approval", "document": "purchase_requisition", "steps": [
        {"name": "Department head review", "role": "Department head", "match": "all", "when": [], "sla_hours": 8, "escalate_to": "Finance manager"},
        {"name": "Finance check", "role": "Finance manager", "match": "any",
         "when": [{"field": "amount", "op": "gt", "value": 2000}, {"field": "budget_status", "op": "eq", "value": "Over budget"}], "sla_hours": 16, "escalate_to": "Chief financial officer"},
        {"name": "Director sign-off", "role": "Director", "match": "all", "when": [{"field": "amount", "op": "gt", "value": 10000}], "sla_hours": 24, "escalate_to": None},
    ]},
    "leave_request": {"name": "Leave approval", "document": "leave_request", "steps": [
        {"name": "Supervisor approval", "role": "Supervisor", "match": "all", "when": [], "sla_hours": 8, "escalate_to": "Department manager"},
        {"name": "HR check for long leave", "role": "HR officer", "match": "any",
         "when": [{"field": "days", "op": "gte", "value": 3}, {"field": "leave_type", "op": "eq", "value": "Marriage leave"}], "sla_hours": 16, "escalate_to": "HR manager"},
    ]},
    "vendor_payment": {"name": "Vendor payment release", "document": "vendor_payment", "steps": [
        {"name": "Payment preparation", "role": "Finance officer", "match": "all", "when": [], "sla_hours": 8, "escalate_to": "Finance manager"},
        {"name": "Finance manager release", "role": "Finance manager", "match": "any",
         "when": [{"field": "amount", "op": "gt", "value": 25000}, {"field": "bank_changed", "op": "is", "value": True}], "sla_hours": 8, "escalate_to": "Chief financial officer"},
        {"name": "Bank change call-back", "role": "Director", "match": "all", "when": [{"field": "bank_changed", "op": "is", "value": True}], "sla_hours": 16, "escalate_to": None},
    ]},
}
MAX_STEPS = 8


class WorkflowError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def validate(defn: dict) -> dict:
    """Return a normalised definition or raise WorkflowError listing every problem."""
    errs: list[str] = []
    doc = DOCUMENTS.get(defn.get("document"))
    if not doc:
        raise WorkflowError(["Choose a document type."])
    name = str(defn.get("name") or "").strip()
    if not 3 <= len(name) <= 80:
        errs.append("Give the workflow a name of 3–80 characters.")
    steps = defn.get("steps") or []
    if not steps:
        errs.append("Add at least one approval step.")
    if len(steps) > MAX_STEPS:
        errs.append(f"At most {MAX_STEPS} steps.")
    out, seen = [], set()
    for i, s in enumerate(steps[:MAX_STEPS], 1):
        sname = str(s.get("name") or "").strip()
        if not 2 <= len(sname) <= 60:
            errs.append(f"Step {i}: name it (2–60 characters).")
        if sname.lower() in seen:
            errs.append(f"Step {i}: another step is already called '{sname}'.")
        seen.add(sname.lower())
        role = s.get("role")
        if role not in doc["roles"]:
            errs.append(f"Step {i}: choose an approver role.")
        esc = s.get("escalate_to") or None
        if esc and esc not in doc["roles"]:
            errs.append(f"Step {i}: escalation role is not known.")
        if esc and esc == role:
            errs.append(f"Step {i}: escalate to a different role than the approver.")
        try:
            sla = int(s.get("sla_hours"))
        except (TypeError, ValueError):
            sla = 0
        if not 1 <= sla <= 120:
            errs.append(f"Step {i}: response time must be 1–120 business hours.")
        match = s.get("match", "all")
        if match not in ("all", "any"):
            errs.append(f"Step {i}: conditions must match all or any.")
        conds = []
        for j, c in enumerate(s.get("when") or [], 1):
            f = doc["fields"].get(c.get("field"))
            if not f:
                errs.append(f"Step {i}, condition {j}: unknown field.")
                continue
            if c.get("op") not in OPS[f["kind"]]:
                errs.append(f"Step {i}, condition {j}: '{c.get('op')}' does not apply to {f['label'].lower()}.")
                continue
            v = c.get("value")
            if f["kind"] == "num":
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    errs.append(f"Step {i}, condition {j}: enter a number.")
                    continue
            elif f["kind"] == "bool":
                v = v in (True, "true", "True", 1, "1", "yes")
            elif c["op"] == "in":
                v = [x.strip() for x in (v if isinstance(v, list) else str(v).split(",")) if str(x).strip()]
                if not v:
                    errs.append(f"Step {i}, condition {j}: list at least one value.")
                    continue
            else:
                v = str(v or "").strip()
                if not v:
                    errs.append(f"Step {i}, condition {j}: enter a value.")
                    continue
            conds.append({"field": c["field"], "op": c["op"], "value": v})
        if len(s.get("when") or []) > 4:
            errs.append(f"Step {i}: at most 4 conditions.")
        out.append({"name": sname, "role": role, "match": match, "when": conds, "sla_hours": sla, "escalate_to": esc})
    if errs:
        raise WorkflowError(errs)
    return {"name": name, "document": defn["document"], "steps": out}


def _test(c: dict, record: dict) -> bool:
    v = record.get(c["field"])
    op, want = c["op"], c["value"]
    if op == "is":
        return bool(v) is bool(want)
    if op in ("gt", "gte", "lt", "lte", "eq") and isinstance(want, float):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return False
        return {"gt": v > want, "gte": v >= want, "lt": v < want, "lte": v <= want, "eq": abs(v - want) < 1e-9}[op]
    if op == "in":
        return str(v) in want
    if op == "neq":
        return str(v) != want
    return str(v) == str(want)


def applies(step: dict, record: dict) -> bool:
    if not step["when"]:
        return True
    tests = [_test(c, record) for c in step["when"]]
    return all(tests) if step["match"] == "all" else any(tests)


def describe(step: dict, document: str) -> str:
    if not step["when"]:
        return "Always"
    fields = DOCUMENTS[document]["fields"]
    parts = []
    for c in step["when"]:
        v = c["value"]
        v = ", ".join(v) if isinstance(v, list) else ("yes" if v is True else "no" if v is False else f"{v:,.0f}" if isinstance(v, float) else v)
        parts.append(f"{fields[c['field']]['label']} {OP_LABEL[c['op']]} {v}")
    return (" and " if step["match"] == "all" else " or ").join(parts)


def route(defn: dict, record: dict) -> list[dict]:
    return [{"step": s["name"], "role": s["role"], "sla_hours": s["sla_hours"], "escalate_to": s["escalate_to"]}
            for s in defn["steps"] if applies(s, record)]


def simulate(defn: dict, records: list[dict]) -> dict:
    """Route every sample record; report paths, load per role, unused steps and records no step covers."""
    paths: Counter = Counter()
    load: Counter = Counter()
    used: Counter = Counter()
    uncovered = []
    total_sla = []
    for r in records:
        rt = route(defn, r)
        if not rt:
            uncovered.append(r)
        paths[" → ".join(x["role"] for x in rt) or "No approval"] += 1
        for x in rt:
            load[x["role"]] += 1
            used[x["step"]] += 1
        total_sla.append(sum(x["sla_hours"] for x in rt))
    n = len(records) or 1
    warnings = []
    if uncovered:
        warnings.append(f"{len(uncovered)} of {len(records)} sample records match no step and would pass without approval. Add an unconditional step.")
    for s in defn["steps"]:
        if not used[s["name"]]:
            warnings.append(f"Step '{s['name']}' applies to none of the {len(records)} sample records. Check its condition.")
    return {
        "records": len(records), "paths": [{"path": p, "count": c, "share": round(c / n * 100, 1)} for p, c in paths.most_common()],
        "load": [{"role": k, "approvals": v} for k, v in load.most_common()],
        "steps": [{"name": s["name"], "role": s["role"], "condition": describe(s, defn["document"]), "sla_hours": s["sla_hours"],
                   "escalate_to": s["escalate_to"], "applies": used[s["name"]], "share": round(used[s["name"]] / n * 100, 1)} for s in defn["steps"]],
        "avg_steps": round(sum(load.values()) / n, 2), "max_hours": max(total_sla or [0]), "avg_hours": round(sum(total_sla) / n, 1),
        "uncovered": len(uncovered), "warnings": warnings,
    }


def public_schema() -> dict[str, Any]:
    return {"documents": {k: {"label": v["label"], "fields": v["fields"], "roles": v["roles"]} for k, v in DOCUMENTS.items()},
            "ops": OPS, "op_label": OP_LABEL, "defaults": DEFAULTS}
