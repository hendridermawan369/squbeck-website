"""Render a frozen ReportPilot snapshot to PDF (ReportLab) or Excel (openpyxl)."""
from __future__ import annotations

import io
from datetime import datetime

from .compute import fmt

INK, FOREST, LIME, GREY = "#0F1E17", "#2F6B45", "#C6F165", "#4B5A52"


def _label(period: str) -> str:
    return datetime.strptime(period, "%Y-%m").strftime("%B %Y")


def _change(k) -> str:
    return "n/a" if k.get("change_pct") is None else f"{k['change_pct']:+.1f}%"


def to_pdf(run) -> bytes:
    if run.snapshot.get("format") == "audit":
        return audit_pdf(run)
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    s = run.snapshot
    ink, forest, lime, grey = (colors.HexColor(c) for c in (INK, FOREST, LIME, GREY))
    body = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=15, textColor=ink)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=12, textColor=grey)
    h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=24, leading=28, spaceAfter=8)
    h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=13, leading=17, spaceBefore=14, spaceAfter=6, textColor=forest)
    status = "APPROVED" if run.status == "Approved" else "DRAFT — not approved"
    approved = f"Approved by {run.reviewer} on {run.approved_at:%d %b %Y %H:%M} UTC" if run.status == "Approved" else "Awaiting approval by the report owner"

    def table(data, widths, num_cols=()):
        t = Table(data, colWidths=widths, repeatRows=1)
        st = [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
              ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2FAE1")), ("TEXTCOLOR", (0, 0), (-1, -1), ink),
              ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#DEDDD4")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
        st += [("ALIGN", (c, 0), (c, -1), "RIGHT") for c in num_cols]
        t.setStyle(TableStyle(st))
        return t

    story = [Spacer(1, 30 * mm), Paragraph("SQUBECK · Monthly Reporting", small), Spacer(1, 4), Paragraph(s["title"], h1),
             Paragraph(f"Reporting period: <b>{_label(s['period'])}</b> (data to {s['as_of']})", body),
             Paragraph(f"Report #{run.id} · version {run.version} · <b>{status}</b>", body), Paragraph(approved, small), Spacer(1, 10 * mm),
             Paragraph("Synthetic demo data. Calculated in Python from a frozen snapshot; reprinting this report reproduces the same figures.", small),
             PageBreak(), Paragraph("1. Executive summary", h2), Paragraph(run.narrative, body),
             Paragraph("2. Key performance indicators", h2)]
    rows = [["Metric", _label(s["period"]), "Previous month", "Change"]] + \
           [[k["label"], fmt(k["value"], k["unit"]), fmt(k["previous"], k["unit"]), _change(k)] for k in s["kpis"]]
    story.append(table(rows, [80 * mm, 32 * mm, 32 * mm, 24 * mm], (1, 2, 3)))

    story.append(Paragraph("3. Six-month trend", h2))
    keys = [k for k in s["trend"][0] if k != "period"]
    chart_key = keys[0]
    d = Drawing(170 * mm, 62 * mm)
    bc = VerticalBarChart()
    bc.x, bc.y, bc.width, bc.height = 14 * mm, 10 * mm, 150 * mm, 46 * mm
    bc.data = [[t[chart_key] or 0 for t in s["trend"]]]
    bc.categoryAxis.categoryNames = [_label(t["period"])[:3] + " " + t["period"][2:4] for t in s["trend"]]
    bc.bars[0].fillColor, bc.bars[0].strokeColor = colors.HexColor("#A9DD4F"), None
    bc.valueAxis.valueMin = 0
    bc.valueAxis.labels.fontSize = bc.categoryAxis.labels.fontSize = 7
    bc.valueAxis.labels.fontName = bc.categoryAxis.labels.fontName = bc.barLabels.fontName = "Helvetica"
    bc.valueAxis.labelTextFormat = lambda v: f"{v:,.0f}"
    bc.barLabelFormat, bc.barLabels.fontSize, bc.barLabels.nudge = (lambda v: f"{v:,.0f}"), 6.5, 6
    d.add(bc)
    d.add(String(14 * mm, 58 * mm, chart_key.replace("_", " ").capitalize(), fontSize=8, fontName="Helvetica", fillColor=grey))
    story.append(d)
    trows = [["Month"] + [k.replace("_", " ").capitalize() for k in keys]] + \
            [[_label(t["period"])] + [("n/a" if t[k] is None else f"{t[k]:,.0f}") for k in keys] for t in s["trend"]]
    story.append(table(trows, [40 * mm] + [128 * mm / len(keys)] * len(keys), tuple(range(1, len(keys) + 1))))

    story.append(Paragraph(f"4. {s['breakdown']['label']}", h2))
    story.append(table([["Category", "Value"]] + [[r["label"], f"{r['value']:,.0f}"] for r in s["breakdown"]["rows"]], [120 * mm, 48 * mm], (1,)))
    story.append(Paragraph(f"5. {s['detail']['label']}", h2))
    det = [s["detail"]["columns"]] + [[f"{c:,.2f}" if isinstance(c, float) else str(c) for c in r] for r in s["detail"]["rows"]]
    n = len(s["detail"]["columns"])
    story.append(table(det, [168 * mm / n] * n, (n - 1,)) if len(det) > 1 else Paragraph("None at month end.", body))
    story.append(Paragraph("6. Methodology and definitions", h2))
    for term, text in s["definitions"]:
        story.append(Paragraph(f"<b>{term}.</b> {text}", body))

    buf = io.BytesIO()

    def deco(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(grey)
        canvas.drawString(18 * mm, 10 * mm, f"SQUBECK Monthly Reporting · {s['title']} · {_label(s['period'])}")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        if run.status != "Approved":
            canvas.setFont("Helvetica-Bold", 64)
            canvas.setFillColor(colors.HexColor("#E9E8E1"))
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, "DRAFT")
        canvas.restoreState()

    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                      title=s["title"], author="SQUBECK Monthly Reporting").build(story, onFirstPage=deco, onLaterPages=deco)
    return buf.getvalue()


def to_xlsx(run) -> bytes:
    if run.snapshot.get("format") == "audit":
        return audit_xlsx(run)
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    s = run.snapshot
    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="0F1E17"), PatternFill("solid", fgColor="F2FAE1")
    fmt_for = {"usd": '"USD" #,##0', "count": "#,##0", "days": "0.0", "pct": "0.0", "years": "0.0"}

    def sheet(ws, header, rows, widths, numfmts=None):
        ws.append(header)
        for c in ws[1]:
            c.font, c.fill, c.alignment = head_font, head_fill, Alignment(vertical="center")
        for r in rows:
            ws.append(r)
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for col, nf in (numfmts or {}).items():
            for cell in ws[col][1:]:
                cell.number_format = nf

    ws = wb.active
    ws.title = "Summary"
    sheet(ws, ["Metric", "Unit", s["period"], "Previous month", "Change %"],
          [[k["label"], k["unit"], k["value"], k["previous"], k.get("change_pct")] for k in s["kpis"]], [46, 10, 16, 16, 12])
    for row in ws.iter_rows(min_row=2):
        nf = fmt_for.get(row[1].value, "#,##0.00")
        row[2].number_format = row[3].number_format = nf
        row[4].number_format = "0.0"
    meta = wb.create_sheet("Report")
    for r in [("Title", s["title"]), ("Period", s["period"]), ("Data to", s["as_of"]), ("Report id", run.id), ("Version", run.version),
              ("Status", run.status), ("Approved by", run.reviewer or ""), ("Approved at (UTC)", run.approved_at.strftime("%Y-%m-%d %H:%M") if run.approved_at else ""),
              ("Summary", run.narrative), ("Data", "Synthetic demo data")]:
        meta.append(list(r))
    meta.column_dimensions["A"].width, meta.column_dimensions["B"].width = 20, 110
    for c in meta["B"]:
        c.alignment = Alignment(wrap_text=True, vertical="top")
    keys = [k for k in s["trend"][0] if k != "period"]
    sheet(wb.create_sheet("Trend"), ["Month"] + keys, [[t["period"]] + [t[k] for k in keys] for t in s["trend"]], [12] + [16] * len(keys))
    sheet(wb.create_sheet("Breakdown"), ["Category", "Value"], [[r["label"], r["value"]] for r in s["breakdown"]["rows"]], [36, 16], {"B": "#,##0"})
    sheet(wb.create_sheet("Detail"), s["detail"]["columns"], s["detail"]["rows"], [18] * len(s["detail"]["columns"]))
    sheet(wb.create_sheet("Definitions"), ["Term", "Definition"], [list(x) for x in s["definitions"]], [34, 100])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --------------------------------------------------------------------------- audit-register format (landscape)
def audit_pdf(run) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    s = run.snapshot
    W, H = landscape(A4)
    ink, forest, grey = colors.HexColor(INK), colors.HexColor(FOREST), colors.HexColor(GREY)
    body = ParagraphStyle("b", fontName="Helvetica", fontSize=9, leading=13, textColor=ink)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=10, textColor=grey)
    h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=10, spaceAfter=5, textColor=forest)
    code_bg = {"E1": "#FBEAEA", "E2": "#FBF0E3", "E3": "#E8EEFC", "E4": "#F2FAE1"}

    def grid(data, widths, num_from=None, zebra=True, font=7.8):
        t = Table(data, colWidths=widths, repeatRows=1)
        st = [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", font), ("FONT", (0, 1), (-1, -1), "Helvetica", font),
              ("BACKGROUND", (0, 0), (-1, 0), forest), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("TEXTCOLOR", (0, 1), (-1, -1), ink),
              ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#DEDDD4")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        if num_from is not None:
            st.append(("ALIGN", (num_from, 0), (-1, -1), "RIGHT"))
        if zebra:
            st += [("BACKGROUND", (0, i), (-1, i), colors.HexColor("#F7F7F2")) for i in range(2, len(data), 2)]
        t.setStyle(TableStyle(st))
        return t

    status = "APPROVED" if run.status == "Approved" else "DRAFT"
    head = Table([[Paragraph(f"<font color='white'><b>{s['title']}</b></font>", ParagraphStyle("t", parent=body, fontSize=15, leading=18)),
                   Paragraph(f"<font color='white'>Report #{run.id} · v{run.version} · <b>{status}</b><br/>Data to {s['as_of']}</font>", ParagraphStyle("r", parent=small, alignment=2))]],
                 colWidths=[(W - 36 * mm) * 0.7, (W - 36 * mm) * 0.3])
    head.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), forest), ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                              ("LEFTPADDING", (0, 0), (-1, -1), 10), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    k = s["kpis"]
    kp = Table([[Paragraph(f"<font size=7 color='#4B5A52'>{x['label']}</font><br/><font size=14><b>{x['value']:,}</b></font>", body) for x in k]],
               colWidths=[(W - 36 * mm) / len(k)] * len(k))
    kp.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#DEDDD4")), ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#DEDDD4")),
                            ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#F2FAE1")), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    approved = f"Approved by {run.reviewer} on {run.approved_at:%d %b %Y %H:%M} UTC." if run.status == "Approved" else "Not yet approved by the HR owner."
    story = [head, Spacer(1, 6), Paragraph(f"<b>Scope.</b> {s['scope']} {approved}", small), Spacer(1, 6), kp,
             Paragraph("Summary", h2), Paragraph(run.narrative, body)]
    yr = [["Year", "Employees", "Entitlement", "Carried in", "Used", "Expired", "Closing", "Findings"]] + \
         [[y["year"], f"{y['employees']:,}", f"{y['entitlement']:,.1f}", f"{y['carried_in']:,.1f}", f"{y['used']:,.1f}", f"{y['expired']:,.1f}", f"{y['closing']:,.1f}", f"{y['findings']:,}"] for y in s["by_year"]]
    legend = [["Code", "Rule"]] + [[c, t] for c, t in s["findings_legend"].items()]
    reg_rows = [["Region", "Findings"]] + [[r["label"], f"{r['value']:,}"] for r in s["breakdown"]["rows"]]
    side = Table([[grid(yr, [16 * mm, 20 * mm, 22 * mm, 20 * mm, 18 * mm, 18 * mm, 18 * mm, 18 * mm], 1), grid(reg_rows, [40 * mm, 20 * mm], 1)]], colWidths=[156 * mm, 70 * mm])
    side.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [Paragraph("Balances by year and findings by region", h2), side, Paragraph("Finding codes", h2),
              grid(legend, [16 * mm, W - 36 * mm - 16 * mm], zebra=False)]
    rows = s["detail"]["rows"]
    shown = rows[:400]
    data = [s["detail"]["columns"]] + [[r[0], r[1], r[2], r[3], r[4]] + [f"{v:,.1f}" for v in r[5:10]] + [r[10]] for r in shown]
    t = grid(data, [22 * mm, 46 * mm, 28 * mm, 42 * mm, 13 * mm, 20 * mm, 19 * mm, 16 * mm, 16 * mm, 17 * mm, 14 * mm], 5)
    t.setStyle(TableStyle([("BACKGROUND", (10, i), (10, i), colors.HexColor(code_bg.get(r[10], "#FFFFFF"))) for i, r in enumerate(shown, start=1)] +
                          [("ALIGN", (4, 0), (4, -1), "CENTER"), ("ALIGN", (10, 0), (10, -1), "CENTER")]))
    story += [Paragraph(f"Audit register — {len(rows):,} findings" + (f" (first {len(shown)} shown; the Excel file lists all)" if len(rows) > len(shown) else ""), h2), t]
    story.append(KeepTogether([Paragraph("Definitions", h2)] + [Paragraph(f"<b>{a}.</b> {b}", small) for a, b in s["definitions"]]))
    buf = io.BytesIO()

    def deco(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(grey)
        canvas.drawString(18 * mm, 8 * mm, f"SQUBECK Monthly Reporting · {s['title']} · confidential HR working paper (synthetic demo data)")
        canvas.drawRightString(W - 18 * mm, 8 * mm, f"Page {doc.page}")
        if run.status != "Approved":
            canvas.setFont("Helvetica-Bold", 70)
            canvas.setFillColor(colors.HexColor("#ECEBE5"))
            canvas.translate(W / 2, H / 2)
            canvas.rotate(25)
            canvas.drawCentredString(0, 0, "DRAFT")
        canvas.restoreState()

    SimpleDocTemplate(buf, pagesize=(W, H), leftMargin=18 * mm, rightMargin=18 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                      title=s["title"], author="SQUBECK Monthly Reporting").build(story, onFirstPage=deco, onLaterPages=deco)
    return buf.getvalue()


def audit_xlsx(run) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    s = run.snapshot
    wb = Workbook()
    hf, hfill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="2F6B45")
    fills = {c: PatternFill("solid", fgColor=v) for c, v in {"E1": "FBEAEA", "E2": "FBF0E3", "E3": "E8EEFC", "E4": "F2FAE1"}.items()}

    def sheet(ws, header, rows, widths):
        ws.append(header)
        for c in ws[1]:
            c.font, c.fill, c.alignment = hf, hfill, Alignment(vertical="center", wrap_text=True)
        for r in rows:
            ws.append(r)
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes, ws.auto_filter.ref = "A2", ws.dimensions

    ws = wb.active
    ws.title = "Findings"
    sheet(ws, s["detail"]["columns"] + ["Rule"], [r + [s["findings_legend"][r[10]]] for r in s["detail"]["rows"]], [12, 28, 16, 24, 7, 11, 11, 9, 9, 9, 7, 60])
    for row in ws.iter_rows(min_row=2):
        row[10].fill = fills.get(row[10].value, PatternFill())
        for c in row[5:10]:
            c.number_format = "0.0"
    sheet(wb.create_sheet("By year"), ["Year", "Employees", "Entitlement", "Carried in", "Used", "Expired", "Closing", "Findings"],
          [[y[k] for k in ("year", "employees", "entitlement", "carried_in", "used", "expired", "closing", "findings")] for y in s["by_year"]], [8, 12, 12, 12, 10, 10, 10, 10])
    sheet(wb.create_sheet("By region"), ["Region", "Findings"], [[r["label"], r["value"]] for r in s["breakdown"]["rows"]], [24, 10])
    sheet(wb.create_sheet("By position"), ["Position (jabatan)", "Findings"], [[r["label"], r["value"]] for r in s["by_job"]], [32, 10])
    sheet(wb.create_sheet("Rules"), ["Code", "Rule"], [[c, t] for c, t in s["findings_legend"].items()], [8, 90])
    meta = wb.create_sheet("Report")
    for r in [("Title", s["title"]), ("Scope", s["scope"]), ("Report id", run.id), ("Version", run.version), ("Status", run.status),
              ("Approved by", run.reviewer or ""), ("Summary", run.narrative), ("Data", "Synthetic demo data")]:
        meta.append(list(r))
    meta.column_dimensions["A"].width, meta.column_dimensions["B"].width = 14, 120
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


MEDIA = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}


def render(run, fmt_: str) -> bytes:
    if fmt_ == "pdf":
        return to_pdf(run)
    if fmt_ == "xlsx":
        return to_xlsx(run)
    if fmt_ == "pptx":
        from .slides import to_pptx
        return to_pptx(run)
    raise ValueError(fmt_)


def filename(run, fmt_: str) -> str:
    return f"SQUBECK-{run.source.replace('_', '-')}-{run.period}-v{run.version}{'' if run.status == 'Approved' else '-DRAFT'}.{fmt_}"
