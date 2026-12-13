"""Project brief generation (Markdown for review/download, PDF via ReportLab)."""
from __future__ import annotations

import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from ..content.catalog import CAP_BY_SLUG, LINE_BY_SLUG, SUITE_BY_SLUG, module_catalog
from ..schemas import BuilderIn, ContactIn

_MODULES = {m["id"]: m for m in module_catalog()}

MCP_LABEL = {
    "none": "No MCP",
    "mcp-ready": "MCP-ready design (API and permission model prepared; no server deployed yet)",
    "client-hosted": "MCP server hosted in the client's environment",
    "squbeck-managed": "MCP server managed by SQUBECK (offered only once hosting, monitoring and tenant controls are in place)",
}


def _list(items) -> str:
    items = [i for i in items if i]
    return "\n".join(f"- {i}" for i in items) if items else "- Not specified"


def _v(v) -> str:
    if v is None or v == "" or v == []:
        return "Not specified"
    if isinstance(v, bool):
        return "Yes" if v else "No"
    return str(v)


def builder_markdown(data: BuilderIn, reference: str | None = None) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    s, p, sc = data.selection, data.profile, data.scope
    title = "Proposal request" if data.kind == "proposal" else "Project brief"
    out = [f"# SQUBECK {title}", "",
           f"Reference: {reference or 'assigned on submission'}  ", f"Prepared: {now}  ",
           f"Company: {p.company} ({p.country})", "",
           "> This brief records requirements. It is not a quotation. Scope, effort and price are agreed after discovery.", ""]

    out += ["## 1. Selected solution", ""]
    if s.line:
        line = LINE_BY_SLUG[s.line]
        out.append(f"Business line: **{line['name']}** (status: {line['status']})")
        out.append("")
    if s.modules:
        by_suite: dict[str, list[dict]] = {}
        for mid in s.modules:
            mod = _MODULES[mid]
            by_suite.setdefault(mod["suite_name"], []).append(mod)
        out.append(f"Modules selected: {len(s.modules)} from {len(by_suite)} area(s)")
        out.append("")
        for suite_name, mods in by_suite.items():
            out.append(f"**{suite_name}**")
            out += [f"- {m['name']} — current status: {m['status']}" for m in mods]
            out.append("")
        if len(by_suite) > 1:
            out += ["Cross-area combination: data shared between these areas will be designed on one core "
                    "(single customer, employee and document records) rather than separate systems.", ""]
    if s.custom:
        out += ["Custom application requested:", "", s.custom_description or "Not described", ""]

    out += ["## 2. Business profile", "",
            f"- Industry: {p.industry}", f"- Company size: {p.company_size} employees", f"- System users: {p.system_users}",
            f"- Existing software: {_v(p.existing_software)}", f"- Branches and handoffs: {_v(p.branches)}",
            f"- Tax jurisdiction (if relevant): {_v(p.jurisdiction)}", "", "Current process:", "", p.current_process, ""]
    out += ["## 3. Data sources", "", _list(data.data_sources), ""]
    out += ["## 4. Required features", "", _list(data.features), ""]
    d = data.dashboard
    out += ["## 5. Dashboard preferences", "", f"- Types: {', '.join(d.types) or 'Not specified'}", f"- Theme: {d.theme}",
            f"- Density: {d.density}", f"- Brand colours: {_v(d.brand_colors)}", f"- Charts: {', '.join(d.charts) or 'Not specified'}", ""]
    r = data.reporting
    out += ["## 6. Reporting", "", f"- Frequency: {r.frequency}", f"- Formats: {', '.join(r.formats) or 'Not specified'}",
            f"- Approval before distribution: {_v(r.approval)}", f"- Email distribution: {_v(r.email_distribution)}",
            f"- Existing report template to match: {_v(r.existing_template)}", ""]
    pl = sc.pilot
    out += ["## 7. Scope", "", f"- Budget range: {sc.budget}", f"- Timeline: {sc.timeline}", f"- Deployment: {sc.deployment}",
            f"- Additional requirements: {_v(sc.additional)}", "", "Paid pilot (if relevant):", "",
            f"- Workflow: {_v(pl.workflow)}", f"- Branch: {_v(pl.branch)}", f"- Job type: {_v(pl.job_type)}",
            f"- Billing cycle: {_v(pl.billing_cycle)}", f"- Baseline metric: {_v(pl.baseline_metric)}", f"- Responsible reviewers: {_v(pl.reviewers)}", ""]
    mc = data.mcp
    out += ["## 8. AI access through MCP", "", f"- Option: {MCP_LABEL[mc.mode]}"]
    if mc.mode != "none":
        out += [f"- AI host(s): {', '.join(mc.ai_hosts) or 'Not decided'}", f"- Data and tools to expose: {_v(mc.data_and_tools)}",
                f"- Permission levels: {', '.join(mc.permissions)}", f"- Actions needing human approval: {_v(mc.human_approval)}",
                f"- Hosting notes: {_v(mc.hosting_notes)}", f"- Support: {mc.support}", "",
                "MCP scope, tenant limits, authentication and audit requirements are confirmed during discovery and priced as a separate line item."]
    out += ["", "## Contact", "", f"- {data.contact.name}" + (f", {data.contact.role}" if data.contact.role else ""),
            f"- {data.contact.email}" + (f" · {data.contact.phone}" if data.contact.phone else ""), ""]
    return "\n".join(out)


def contact_markdown(data: ContactIn, reference: str | None = None) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return "\n".join([
        "# SQUBECK contact request", "", f"Reference: {reference or 'assigned on submission'}  ", f"Prepared: {now}", "",
        f"- Name: {data.contact.name}" + (f", {data.contact.role}" if data.contact.role else ""),
        f"- Email: {data.contact.email}", f"- Company: {_v(data.company)}", f"- Country: {_v(data.country)}", f"- Topic: {_v(data.topic)}", f"- Came from: {_project_title(data.project)}", "",
        "## Message", "", data.message, ""])


def markdown_to_pdf(md: str) -> bytes:
    """Small Markdown subset (headings, bullets, quotes, bold) rendered with ReportLab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    ink, petrol = colors.HexColor("#14212B"), colors.HexColor("#145E63")
    base = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=base["BodyText"], fontName="Helvetica", fontSize=10, leading=14, textColor=ink)
    h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=18, leading=22, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=12, leading=16, spaceBefore=10, spaceAfter=4, textColor=petrol)
    bullet = ParagraphStyle("li", parent=body, leftIndent=12, bulletIndent=2)
    quote = ParagraphStyle("q", parent=body, leftIndent=8, textColor=colors.HexColor("#64748B"), fontName="Helvetica-Oblique")

    def inline(t: str) -> str:
        t = escape(t.rstrip("  "))
        parts = t.split("**")
        return "".join(f"<b>{x}</b>" if i % 2 else x for i, x in enumerate(parts))

    story = []
    for line in md.splitlines():
        if line.startswith("# "):
            story.append(Paragraph(inline(line[2:]), h1))
        elif line.startswith("## "):
            story.append(Paragraph(inline(line[3:]), h2))
        elif line.startswith("- "):
            story.append(Paragraph(inline(line[2:]), bullet, bulletText="•"))
        elif line.startswith("> "):
            story.append(Paragraph(inline(line[2:]), quote))
        elif line.strip():
            story.append(Paragraph(inline(line), body))
        else:
            story.append(Spacer(1, 4))

    buf = io.BytesIO()

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(18 * mm, 10 * mm, "SQUBECK · Project brief · Not a quotation")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                            title="SQUBECK project brief", author="SQUBECK")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def describe_modules(ids: list[str]) -> list[dict]:
    return [_MODULES[i] for i in ids if i in _MODULES]


__all__ = ["builder_markdown", "contact_markdown", "markdown_to_pdf", "describe_modules", "CAP_BY_SLUG", "SUITE_BY_SLUG"]


def _project_title(slug: str | None) -> str:
    from ..content.catalog import PROJECT_BY_SLUG
    p = PROJECT_BY_SLUG.get(slug or "")
    return f"{p['title']} ({p['type']})" if p else "–"
