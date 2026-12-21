"""Dashboard and report builder engine: whitelisted sources, safe aggregation, report rows with subtotals.

A query never becomes SQL. Each source is loaded once with fixed SQL; filters, grouping and aggregation run in Python
over those rows against the source's declared fields, so a definition cannot reach any other table or column.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Callable

SOURCES: dict[str, dict] = {
    "sales_orders": {
        "label": "Sales orders", "description": "Sales dashboard orders, Oct 2025–Sep 2026, with rep, region and customer segment.",
        "sql": "SELECT o.order_id, o.order_date, r.rep_name AS rep, r.region, c.segment, c.customer_name AS customer, o.product_line, o.amount "
               "FROM sp_orders o JOIN sp_reps r USING(rep_id) JOIN sp_customers c USING(customer_id)",
        "fields": {"order_date": ("Order date", "date"), "rep": ("Sales rep", "text"), "region": ("Region", "text"), "segment": ("Segment", "text"),
                   "customer": ("Customer", "text"), "product_line": ("Product line", "text"), "amount": ("Amount", "money"), "order_id": ("Order", "text")},
    },
    "service_tickets": {
        "label": "Service tickets", "description": "Field service tickets, September 2026, with site tier and technician.",
        "sql": "SELECT t.ticket_id, substr(t.created_at, 1, 10) AS created_date, t.priority, t.skill, t.status, s.tier, s.area, s.customer_name AS customer, "
               "COALESCE(x.technician_name, 'Unassigned') AS technician FROM st_tickets t JOIN st_sites s USING(site_id) "
               "LEFT JOIN st_technicians x USING(technician_id)",
        "fields": {"created_date": ("Created", "date"), "priority": ("Priority", "text"), "skill": ("Skill", "text"), "status": ("Status", "text"),
                   "tier": ("Contract tier", "text"), "area": ("Area", "text"), "customer": ("Customer", "text"), "technician": ("Technician", "text"),
                   "ticket_id": ("Ticket", "text")},
    },
    "receivables": {
        "label": "Receivables", "description": "Cash and budget dashboard invoices, Jan–Sep 2026, with payment status on 30 Sep 2026.",
        "sql": "SELECT invoice_id, customer_name AS customer, invoice_date, due_date, amount, paid_date, "
               "CASE WHEN paid_date IS NOT NULL AND paid_date <= :as_of THEN 'Paid' WHEN due_date < :as_of THEN 'Overdue' ELSE 'Open' END AS status, "
               "CASE WHEN paid_date IS NOT NULL THEN julianday(paid_date) - julianday(invoice_date) END AS days_to_pay FROM fn_ar_invoices WHERE invoice_date <= :as_of",
        "fields": {"invoice_date": ("Invoice date", "date"), "due_date": ("Due date", "date"), "customer": ("Customer", "text"), "status": ("Status", "text"),
                   "amount": ("Amount", "money"), "days_to_pay": ("Days to pay", "num"), "invoice_id": ("Invoice", "text")},
    },
    "employees": {
        "label": "Employees", "description": "HRIS employee master, 5,000 records, with status on 30 Sep 2026.",
        "sql": "SELECT employee_id, group_name, department, employment_type, grade, gender, age_band, education_level, location, region, join_date, "
               "CASE WHEN terminate_date IS NULL OR terminate_date > :as_of THEN 'Active' ELSE 'Separated' END AS status FROM hr_employees",
        "fields": {"group_name": ("Group", "text"), "department": ("Department", "text"), "employment_type": ("Employment type", "text"), "grade": ("Grade", "text"),
                   "gender": ("Gender", "text"), "age_band": ("Age band", "text"), "education_level": ("Education", "text"), "location": ("Location", "text"),
                   "region": ("Region", "text"), "join_date": ("Join date", "date"), "status": ("Status", "text"), "employee_id": ("Employee", "text")},
    },
    "purchase_orders": {
        "label": "Purchase order lines", "description": "ERP demo purchase orders, Aug–Sep 2026, with supplier and requesting department.",
        "sql": "SELECT p.po_id, p.po_date, s.supplier_name AS supplier, COALESCE(r.department, 'Stock replenishment') AS department, l.sku, i.name AS item, "
               "l.quantity, l.unit_price, ROUND(l.quantity * l.unit_price, 2) AS amount FROM erp_po p JOIN erp_po_lines l USING(po_id) "
               "JOIN erp_suppliers s USING(supplier_id) JOIN erp_items i ON i.sku = l.sku LEFT JOIN erp_requisitions r ON r.pr_id = p.pr_id",
        "fields": {"po_date": ("PO date", "date"), "supplier": ("Supplier", "text"), "department": ("Department", "text"), "item": ("Item", "text"),
                   "quantity": ("Quantity", "num"), "unit_price": ("Unit price", "money"), "amount": ("Amount", "money"), "po_id": ("PO", "text")},
    },
}
AGGS = ("sum", "avg", "min", "max", "count", "count_distinct")
GRAINS = ("day", "week", "month", "quarter", "year")
OPS = {"text": ("eq", "neq", "in", "contains"), "date": ("gte", "lte", "eq"), "num": ("gt", "gte", "lt", "lte", "eq"), "money": ("gt", "gte", "lt", "lte", "eq")}
AGG_LABEL = {"sum": "Total", "avg": "Average", "min": "Minimum", "max": "Maximum", "count": "Count of", "count_distinct": "Distinct"}


class QueryError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def schema() -> dict:
    return {"sources": {k: {"label": v["label"], "description": v["description"],
                            "fields": [{"key": f, "label": lbl, "type": t} for f, (lbl, t) in v["fields"].items()]} for k, v in SOURCES.items()},
            "aggs": AGGS, "grains": GRAINS, "ops": OPS}


def _field(src: dict, f: str, errs: list[str], what: str) -> str | None:
    if f not in src["fields"]:
        errs.append(f"{what}: '{f}' is not a field of {src['label']}.")
        return None
    return src["fields"][f][1]


def bucket(iso: str | None, grain: str) -> str:
    if not iso:
        return "(none)"
    d = date.fromisoformat(iso[:10])
    if grain == "day":
        return d.isoformat()
    if grain == "week":
        y, w, _ = d.isocalendar()
        return f"{y}-W{w:02d}"
    if grain == "month":
        return d.strftime("%Y-%m")
    if grain == "quarter":
        return f"{d.year}-Q{(d.month - 1) // 3 + 1}"
    return str(d.year)


def _filter(rows: list[dict], src: dict, filters: list[dict], errs: list[str]) -> list[dict]:
    tests = []
    for i, f in enumerate(filters or [], 1):
        t = _field(src, f.get("field"), errs, f"Filter {i}")
        if not t:
            continue
        op, v = f.get("op"), f.get("value")
        if op not in OPS[t]:
            errs.append(f"Filter {i}: '{op}' does not apply to {src['fields'][f['field']][0].lower()}.")
            continue
        if t in ("num", "money"):
            try:
                v = float(v)
            except (TypeError, ValueError):
                errs.append(f"Filter {i}: enter a number.")
                continue
        elif t == "date":
            try:
                v = date.fromisoformat(str(v)[:10]).isoformat()
            except ValueError:
                errs.append(f"Filter {i}: enter a date (YYYY-MM-DD).")
                continue
        elif op == "in":
            v = {x.strip() for x in (v if isinstance(v, list) else str(v).split(",")) if str(x).strip()}
        else:
            v = str(v or "").strip()
        tests.append((f["field"], op, v, t))
    if len(filters or []) > 8:
        errs.append("At most 8 filters.")

    def ok(r):
        for k, op, v, t in tests:
            x = r.get(k)
            if t == "date":
                x = (x or "")[:10]
                if not x or not {"gte": x >= v, "lte": x <= v, "eq": x == v}[op]:
                    return False
            elif t in ("num", "money"):
                if x is None or not {"gt": x > v, "gte": x >= v, "lt": x < v, "lte": x <= v, "eq": abs(x - v) < 1e-9}[op]:
                    return False
            elif op == "in":
                if str(x) not in v:
                    return False
            elif op == "contains":
                if v.lower() not in str(x or "").lower():
                    return False
            elif (op == "eq") != (str(x) == v):
                return False
        return True
    return [r for r in rows if ok(r)] if tests else rows


def _agg(values: list, agg: str) -> float | None:
    if agg == "count":
        return float(len(values))
    if agg == "count_distinct":
        return float(len({v for v in values if v is not None}))
    nums = [v for v in values if isinstance(v, (int, float))]
    if not nums:
        return None
    return {"sum": sum(nums), "avg": sum(nums) / len(nums), "min": min(nums), "max": max(nums)}[agg]


def aggregate(spec: dict, rows_for: Callable[[str], list[dict]]) -> dict:
    """spec: {source, measures:[{field, agg}], group_by:[field], grain, filters:[...], sort:{by: value|label, dir}, limit}."""
    errs: list[str] = []
    src = SOURCES.get(spec.get("source"))
    if not src:
        raise QueryError(["Choose a data source."])
    measures = spec.get("measures") or [{"field": "*", "agg": "count"}]
    if len(measures) > 3:
        errs.append("At most 3 measures.")
    mcols = []
    for i, m in enumerate(measures[:3], 1):
        agg = m.get("agg")
        if agg not in AGGS:
            errs.append(f"Measure {i}: choose how to aggregate.")
            continue
        f = m.get("field") or "*"
        if f == "*":
            if agg != "count":
                errs.append(f"Measure {i}: 'all records' can only be counted.")
                continue
            label = "Records"
        else:
            t = _field(src, f, errs, f"Measure {i}")
            if not t:
                continue
            if agg in ("sum", "avg", "min", "max") and t not in ("num", "money"):
                errs.append(f"Measure {i}: {AGG_LABEL[agg].lower()} needs a number field.")
                continue
            label = f"{AGG_LABEL[agg]} {src['fields'][f][0].lower()}"
        mcols.append({"key": f"m{i - 1}", "field": f, "agg": agg, "label": label, "type": "money" if f != "*" and src["fields"][f][1] == "money" and agg not in ("count", "count_distinct") else "num"})
    groups = spec.get("group_by") or []
    if len(groups) > 2:
        errs.append("Group by at most 2 fields.")
    gcols = []
    grain = spec.get("grain") or "month"
    if grain not in GRAINS:
        errs.append("Choose a time grain.")
    for i, gname in enumerate(groups[:2], 1):
        t = _field(src, gname, errs, f"Group {i}")
        if t in ("num", "money"):
            errs.append(f"Group {i}: group by a category or a date, not an amount.")
        elif t:
            gcols.append({"key": gname, "label": src["fields"][gname][0] + (f" ({grain})" if t == "date" else ""), "type": "date" if t == "date" else "text"})
    limit = int(spec.get("limit") or 50)
    if not 1 <= limit <= 500:
        errs.append("Show between 1 and 500 rows.")
    rows = rows_for(spec["source"])
    rows = _filter(rows, src, spec.get("filters") or [], errs)
    if errs:
        raise QueryError(errs)

    def key_of(r):
        return tuple(bucket(r.get(g["key"]), grain) if g["type"] == "date" else str(r.get(g["key"]) if r.get(g["key"]) is not None else "(none)") for g in gcols)
    buckets = defaultdict(list)
    for r in rows:
        buckets[key_of(r)].append(r)
    out = []
    for k, rs in buckets.items():
        row = {g["key"]: k[i] for i, g in enumerate(gcols)}
        for m in mcols:
            v = _agg([1] * len(rs) if m["field"] == "*" else [r.get(m["field"]) for r in rs], m["agg"])
            row[m["key"]] = round(v, 2) if v is not None else None
        out.append(row)
    sort = spec.get("sort") or {}
    by, desc = sort.get("by", "value" if not any(g["type"] == "date" for g in gcols) else "label"), sort.get("dir", "desc") == "desc"
    if by == "label" and gcols:
        out.sort(key=lambda r: tuple(r[g["key"]] for g in gcols), reverse=desc if not any(g["type"] == "date" for g in gcols) else False)
    elif mcols:
        out.sort(key=lambda r: (r[mcols[0]["key"]] is None, -(r[mcols[0]["key"]] or 0) if desc else (r[mcols[0]["key"]] or 0)))
    totals = {}
    for m in mcols:
        v = _agg([1] * len(rows) if m["field"] == "*" else [r.get(m["field"]) for r in rows], m["agg"])
        totals[m["key"]] = round(v, 2) if v is not None else None
    return {"source": spec["source"], "columns": gcols + mcols, "rows": out[:limit], "groups": len(out), "records": len(rows),
            "truncated": len(out) > limit, "totals": totals}


def report(spec: dict, rows_for: Callable[[str], list[dict]], *, page: int = 1, size: int = 25, all_rows: bool = False) -> dict:
    """Detail rows: chosen columns, filters, sort, optional subtotal by one field. spec: {source, columns, filters, sort:[{field, dir}], subtotal_by}."""
    errs: list[str] = []
    src = SOURCES.get(spec.get("source"))
    if not src:
        raise QueryError(["Choose a data source."])
    cols = spec.get("columns") or []
    if not cols:
        errs.append("Choose at least one column.")
    if len(cols) > 12:
        errs.append("At most 12 columns.")
    for c in cols:
        _field(src, c, errs, "Column")
    sorts = spec.get("sort") or []
    for s in sorts[:3]:
        _field(src, s.get("field"), errs, "Sort")
    sub = spec.get("subtotal_by") or None
    if sub:
        t = _field(src, sub, errs, "Subtotal")
        if t in ("num", "money"):
            errs.append("Subtotal by a category or a date, not an amount.")
        if sub not in cols:
            errs.append("The subtotal field must be one of the columns.")
    rows = _filter(rows_for(spec["source"]), src, spec.get("filters") or [], errs)
    if errs:
        raise QueryError(errs)
    for s in reversed(sorts[:3]):
        f = s["field"]
        rows = sorted(rows, key=lambda r: (r.get(f) is None, r.get(f) if r.get(f) is not None else ""), reverse=s.get("dir") == "desc")
    if sub:
        rows = sorted(rows, key=lambda r: str(r.get(sub) or ""))
    numeric = [c for c in cols if src["fields"][c][1] == "money" or c == "quantity"]  # summable columns
    subtotals = []
    if sub:
        acc = defaultdict(lambda: defaultdict(float))
        cnt = defaultdict(int)
        for r in rows:
            k = str(r.get(sub) or "(none)")
            cnt[k] += 1
            for c in numeric:
                acc[k][c] += r.get(c) or 0
        subtotals = [{"group": k, "records": cnt[k], **{c: round(v, 2) for c, v in acc[k].items()}} for k in sorted(cnt)]
    grand = {c: round(sum(r.get(c) or 0 for r in rows), 2) for c in numeric}
    columns = [{"key": c, "label": src["fields"][c][0], "type": src["fields"][c][1]} for c in cols]
    view = rows if all_rows else rows[(page - 1) * size:(page - 1) * size + size]
    return {"source": spec["source"], "columns": columns, "numeric": numeric, "total": len(rows), "page": page, "size": size,
            "rows": [{k: r.get(k) for k in cols} for r in view], "subtotals": subtotals, "grand": grand, "subtotal_by": sub}
