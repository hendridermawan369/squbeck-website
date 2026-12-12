"""Studio demo API: dashboard builder, report builder and workflow builder over the synthetic demo store.

Definitions come from the browser (sessionStorage in the public demo; saved per organization in the Client Portal) and
are validated on every call. Queries run in Python over whitelisted sources (backend/modules/builder/query.py).
"""
from __future__ import annotations

import csv
import io
from functools import lru_cache

from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from pydantic import BaseModel, ConfigDict, Field

from ..modules import narrative
from ..modules.builder import query as Q
from ..modules.builder import workflow as wf
from . import demos, erp

router = APIRouter(prefix="/api/v1/studio", tags=["studio"])
EXPORT_LIMIT = 20_000

STARTER = [  # the dashboard a new visitor sees; every widget is an ordinary definition they can edit or delete
    {"id": "w1", "title": "Sales, last 12 months", "type": "kpi", "width": 1, "spec": {"source": "sales_orders", "measures": [{"field": "amount", "agg": "sum"}]}},
    {"id": "w2", "title": "Open service tickets", "type": "kpi", "width": 1, "spec": {"source": "service_tickets", "measures": [{"field": "*", "agg": "count"}],
                                                                                         "filters": [{"field": "status", "op": "in", "value": ["New", "In progress", "Waiting for customer"]}]}},
    {"id": "w3", "title": "Overdue receivables", "type": "kpi", "width": 1, "spec": {"source": "receivables", "measures": [{"field": "amount", "agg": "sum"}],
                                                                                      "filters": [{"field": "status", "op": "eq", "value": "Overdue"}]}},
    {"id": "w4", "title": "Sales by month", "type": "line", "width": 2, "spec": {"source": "sales_orders", "measures": [{"field": "amount", "agg": "sum"}],
                                                                                  "group_by": ["order_date"], "grain": "month"}},
    {"id": "w5", "title": "Sales by region", "type": "hbar", "width": 1, "spec": {"source": "sales_orders", "measures": [{"field": "amount", "agg": "sum"}], "group_by": ["region"]}},
    {"id": "w6", "title": "Tickets by priority and tier", "type": "bar", "width": 2, "spec": {"source": "service_tickets", "measures": [{"field": "*", "agg": "count"}],
                                                                                              "group_by": ["priority", "tier"], "sort": {"by": "label", "dir": "asc"}}},
    {"id": "w7", "title": "Top suppliers by PO value", "type": "table", "width": 1, "spec": {"source": "purchase_orders", "measures": [{"field": "amount", "agg": "sum"},
                                                                                                                                       {"field": "po_id", "agg": "count_distinct"}], "group_by": ["supplier"], "limit": 8}},
]


@lru_cache(maxsize=8)
def rows_for(source: str) -> list[dict]:
    return demos._rows(Q.SOURCES[source]["sql"].replace(":as_of", "?"), tuple([demos.as_of().isoformat()] * Q.SOURCES[source]["sql"].count(":as_of")))


def invalid(errors: list[str]) -> JSONResponse:
    return JSONResponse({"detail": errors[0] if len(errors) == 1 else "Please fix the definition.", "errors": [{"field": "", "message": e} for e in errors]},
                        status_code=422)


@router.get("/schema")
def schema():
    return {**Q.schema(), "workflow": wf.public_schema(), "starter": STARTER, "as_of": demos.as_of().isoformat()}


class QueryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spec: dict


@router.post("/query")
def run_query(body: QueryIn):
    try:
        return Q.aggregate(body.spec, rows_for)
    except Q.QueryError as e:
        return invalid(e.errors)


class ReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spec: dict
    page: int = Field(1, ge=1, le=2000)
    size: int = Field(25, ge=5, le=200)


@router.post("/report")
def run_report(body: ReportIn):
    try:
        return Q.report(body.spec, rows_for, page=body.page, size=body.size)
    except Q.QueryError as e:
        return invalid(e.errors)


def export_report(spec: dict, fmt: str, title: str, rows_fn=rows_for):
    r = Q.report(spec, rows_fn, all_rows=True)
    rows = r["rows"][:EXPORT_LIMIT]
    name = "".join(ch if ch.isalnum() or ch in " -_" else "" for ch in title).strip().replace(" ", "-")[:60] or "report"
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([c["label"] for c in r["columns"]])
        for row in rows:
            w.writerow([row[c["key"]] for c in r["columns"]])
        return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws.append([title])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([f"Source: {Q.SOURCES[spec['source']]['label']} · {r['total']:,} rows · synthetic demo data"])
    ws.append([])
    ws.append([c["label"] for c in r["columns"]])
    for cell in ws[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2F6B45")
    for row in rows:
        ws.append([row[c["key"]] for c in r["columns"]])
    for i, c in enumerate(r["columns"], 1):
        if c["type"] == "money":
            for (cell,) in ws.iter_rows(min_row=5, min_col=i, max_col=i):
                cell.number_format = "#,##0.00"
        ws.column_dimensions[ws.cell(row=4, column=i).column_letter].width = 14 if c["type"] in ("money", "num", "date") else 24
    if r["subtotals"]:
        s2 = wb.create_sheet("Subtotals")
        s2.append([dict((c["key"], c["label"]) for c in r["columns"])[r["subtotal_by"]], "Records", *[dict((c["key"], c["label"]) for c in r["columns"])[k] for k in r["numeric"]]])
        for cell in s2[1]:
            cell.font = Font(bold=True)
        for s in r["subtotals"]:
            s2.append([s["group"], s["records"], *[s.get(k, 0) for k in r["numeric"]]])
        s2.append(["Total", r["total"], *[r["grand"][k] for k in r["numeric"]]])
    ws.freeze_panes = "A5"
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


class ExportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spec: dict
    title: str = Field("Report", min_length=1, max_length=80)


@router.post("/report.xlsx")
def report_xlsx(body: ExportIn):
    try:
        return export_report(body.spec, "xlsx", body.title)
    except Q.QueryError as e:
        return invalid(e.errors)


@router.post("/report.csv")
def report_csv(body: ExportIn):
    try:
        return export_report(body.spec, "csv", body.title)
    except Q.QueryError as e:
        return invalid(e.errors)


@lru_cache(maxsize=4)
def samples(document: str) -> list[dict]:
    if document == "purchase_requisition":
        return [{"id": r["pr_id"], "amount": r["amount"], "department": r["department"], "budget_status": r["budget_status"]}
                for r in demos._rows("SELECT * FROM erp_requisitions ORDER BY pr_id")]
    if document == "leave_request":
        return [{"id": r["request_id"], "days": r["days"], "leave_type": r["leave_type"], "department": r["department"]}
                for r in demos._rows("SELECT q.request_id, q.days, q.leave_type, e.department FROM hr_leave_requests q JOIN hr_employees e USING(employee_id) "
                                     "WHERE q.submitted_date >= '2026-07-01' ORDER BY q.request_id LIMIT 400")]
    r = erp.compute(erp.StateIn())
    sup = {s["supplier_id"]: s for s in erp.data()["suppliers"]}
    return [{"id": x["ref"], "amount": x["amount"], "bank_changed": bool(sup[x["supplier_id"]]["bank_change_pending"]), "days_to_due": -x["days_overdue"]}
            for x in r["ap_items"]]


class WorkflowIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    definition: dict
    record: dict | None = None


def simulate(definition: dict, record: dict | None = None) -> dict:
    defn = wf.validate(definition)
    out = wf.simulate(defn, samples(defn["document"]))
    out["definition"] = defn
    out["examples"] = [{**s, "route": [x["role"] for x in wf.route(defn, s)]} for s in samples(defn["document"])[:12]]
    if record is not None:
        out["test"] = {"record": record, "route": wf.route(defn, record)}
    return out


@router.post("/workflow/simulate")
def workflow_simulate(body: WorkflowIn):
    try:
        return simulate(body.definition, body.record)
    except wf.WorkflowError as e:
        return invalid(e.errors)


class WidgetRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    type: str = Field(pattern="^(kpi|bar|hbar|line|table)$")
    spec: dict


class NarrativeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field("Dashboard summary", max_length=80)
    widgets: list[WidgetRef] = Field(min_length=1, max_length=12)


def widget_facts(widgets: list[WidgetRef], rows_fn=rows_for) -> list[dict]:
    facts = []
    for w in widgets:
        try:
            r = Q.aggregate(w.spec, rows_fn)
        except Q.QueryError:
            continue
        m = next((c for c in r["columns"] if c["key"] == "m0"), None)
        if not m:
            continue
        unit = "usd" if m["type"] == "money" else "count"
        groups = [c for c in r["columns"] if c["key"] not in r["totals"]]
        if not groups:
            if r["totals"]["m0"] is not None:
                facts.append(narrative.fact(w.title, w.title, r["totals"]["m0"], unit=unit, weight=3, good=None))
        elif groups[0]["type"] == "date" and len(r["rows"]) >= 2:
            rows = sorted(r["rows"], key=lambda x: x[groups[0]["key"]])
            last, prev = rows[-1], rows[-2]
            if last["m0"] is not None and prev["m0"]:
                facts.append(narrative.fact(w.title, f"{w.title}, {last[groups[0]['key']]}", last["m0"], unit=unit, prev=prev["m0"],
                                            prev_label=str(prev[groups[0]["key"]]), weight=2, good=None))
        elif r["rows"] and r["rows"][0]["m0"] is not None and len(groups) == 1 and m["agg"] in ("sum", "count"):
            top, total = r["rows"][0], r["totals"]["m0"] or 0
            share = f", {top['m0'] / total * 100:.0f}% of the total" if total else ""
            facts.append(narrative.fact(w.title, f"{w.title}: largest is {top[groups[0]['key']]}", top["m0"], unit=unit, weight=1, good=None, note=share.lstrip(", ")))
    return facts


@router.post("/narrative")
def write_narrative(body: NarrativeIn):
    facts = widget_facts(body.widgets)
    if not facts:
        return invalid(["None of these widgets produced a figure to summarise."])
    return narrative.write(facts, body.title)
