from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .content.catalog import LINE_BY_SLUG, MODULE_ALIASES, MODULE_IDS
from .models import LEAD_STATUSES

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[A-Za-z]{2,24}$")

DATA_SOURCES = ["Excel", "CSV", "Google Sheets", "SQL database", "ERP", "HRIS", "Accounting software", "API", "Manual input"]
FEATURES = ["Interactive dashboard", "Excel automation", "Dynamic mapping", "Data validation", "Calculation engine", "Workflow",
            "Approval", "User roles", "Data integration", "Monthly report automation", "AI narrative", "Notification", "API integration",
            "Work orders and completion evidence", "Invoice export and payment reconciliation", "Document and withholding-evidence review",
            "Mobile access", "WhatsApp notifications"]
DASHBOARD_TYPES = ["Executive", "Operational", "Analytical"]
CHARTS = ["Line (trend)", "Bar (comparison)", "Stacked bar (composition)", "Waterfall (variance)", "Heatmap", "Funnel", "Detailed table"]
REPORT_FORMATS = ["PDF", "PowerPoint", "Excel", "HTML"]
COMPANY_SIZES = ["1-10", "11-50", "51-200", "201-1000", "1000+"]
BUDGETS = ["Not sure yet", "Under USD 5,000", "USD 5,000-15,000", "USD 15,000-50,000", "Over USD 50,000"]
TIMELINES = ["Exploring, no date", "Within 3 months", "3-6 months", "6-12 months"]
DEPLOYMENTS = ["Not sure yet", "Our own cloud account", "On-premise server", "SQUBECK-managed hosting (when available)"]
MCP_MODES = ["none", "mcp-ready", "client-hosted", "squbeck-managed"]
MCP_PERMISSIONS = ["read", "draft", "write"]
AI_HOSTS = ["Claude", "ChatGPT", "Microsoft Copilot", "Gemini", "Internal / other", "Not decided"]


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", v).strip()
    return v or None


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=4000)


def _subset(values: list[str], allowed: list[str], label: str) -> list[str]:
    bad = [v for v in values if v not in allowed]
    if bad:
        raise ValueError(f"Unknown {label}: {', '.join(bad[:3])}")
    return list(dict.fromkeys(values))


class ContactPerson(_Base):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=254)
    role: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    consent: bool

    @field_validator("name", "role", "phone", mode="before")
    @classmethod
    def strip(cls, v):
        return _clean(v) if isinstance(v, str) else v

    @field_validator("email")
    @classmethod
    def email_ok(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("Enter a valid email address.")
        return v

    @field_validator("consent")
    @classmethod
    def must_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Please confirm you have read the privacy policy.")
        return v


class ContactIn(_Base):
    kind: Literal["contact"] = "contact"
    contact: ContactPerson
    company: str | None = Field(default=None, max_length=160)
    country: str | None = Field(default=None, max_length=80)
    topic: str | None = Field(default=None, max_length=120)
    project: str | None = Field(default=None, max_length=80)   # portfolio project the visitor came from (slug)
    message: str = Field(min_length=20, max_length=4000)
    website: str | None = Field(default=None, max_length=200)  # honeypot, must stay empty

    @field_validator("project")
    @classmethod
    def project_ok(cls, v):
        from .content.catalog import PROJECT_BY_SLUG
        return v if v in PROJECT_BY_SLUG else None


class Selection(_Base):
    line: str | None = None
    modules: list[str] = Field(default_factory=list, max_length=120)
    custom: bool = False
    custom_description: str | None = Field(default=None, max_length=2000)

    @field_validator("line")
    @classmethod
    def line_ok(cls, v):
        if v and v not in LINE_BY_SLUG:
            raise ValueError("Unknown business line.")
        return v

    @field_validator("modules")
    @classmethod
    def modules_ok(cls, v):
        v = [MODULE_ALIASES.get(x, x) for x in v]
        bad = [x for x in v if x not in MODULE_IDS]
        if bad:
            raise ValueError(f"Unknown module: {bad[0]}")
        return list(dict.fromkeys(v))

    @model_validator(mode="after")
    def something_selected(self):
        if not (self.line or self.modules or (self.custom and self.custom_description)):
            raise ValueError("Choose a business line, at least one module, or describe a custom application.")
        return self


class Profile(_Base):
    company: str = Field(min_length=2, max_length=160)
    country: str = Field(min_length=2, max_length=80)
    industry: str = Field(min_length=2, max_length=120)
    company_size: Literal["1-10", "11-50", "51-200", "201-1000", "1000+"]
    system_users: int = Field(ge=1, le=100000)
    current_process: str = Field(min_length=10, max_length=3000)
    existing_software: str | None = Field(default=None, max_length=1000)
    branches: str | None = Field(default=None, max_length=1000)
    jurisdiction: str | None = Field(default=None, max_length=200)


class Dashboard(_Base):
    types: list[str] = Field(default_factory=list)
    theme: Literal["Light", "Dark", "Both"] = "Light"
    brand_colors: str | None = Field(default=None, max_length=200)
    density: Literal["Comfortable", "Compact"] = "Comfortable"
    charts: list[str] = Field(default_factory=list)

    @field_validator("types")
    @classmethod
    def t(cls, v):
        return _subset(v, DASHBOARD_TYPES, "dashboard type")

    @field_validator("charts")
    @classmethod
    def c(cls, v):
        return _subset(v, CHARTS, "chart type")


class Reporting(_Base):
    frequency: Literal["None", "Weekly", "Monthly", "Quarterly", "Custom"] = "Monthly"
    formats: list[str] = Field(default_factory=list)
    approval: bool = False
    email_distribution: bool = False
    existing_template: bool = False

    @field_validator("formats")
    @classmethod
    def f(cls, v):
        return _subset(v, REPORT_FORMATS, "report format")


class Pilot(_Base):
    workflow: str | None = Field(default=None, max_length=300)
    branch: str | None = Field(default=None, max_length=160)
    job_type: str | None = Field(default=None, max_length=160)
    billing_cycle: str | None = Field(default=None, max_length=160)
    baseline_metric: str | None = Field(default=None, max_length=300)
    reviewers: str | None = Field(default=None, max_length=300)


class Scope(_Base):
    budget: Literal["Not sure yet", "Under USD 5,000", "USD 5,000-15,000", "USD 15,000-50,000", "Over USD 50,000"]
    timeline: Literal["Exploring, no date", "Within 3 months", "3-6 months", "6-12 months"]
    deployment: Literal["Not sure yet", "Our own cloud account", "On-premise server", "SQUBECK-managed hosting (when available)"]
    additional: str | None = Field(default=None, max_length=3000)
    pilot: Pilot = Field(default_factory=Pilot)


class Mcp(_Base):
    mode: Literal["none", "mcp-ready", "client-hosted", "squbeck-managed"] = "none"
    ai_hosts: list[str] = Field(default_factory=list)
    data_and_tools: str | None = Field(default=None, max_length=2000)
    permissions: list[str] = Field(default_factory=list)
    human_approval: str | None = Field(default=None, max_length=1000)
    hosting_notes: str | None = Field(default=None, max_length=1000)
    support: Literal["Not needed", "Setup only", "Ongoing support"] = "Not needed"

    @field_validator("ai_hosts")
    @classmethod
    def h(cls, v):
        return _subset(v, AI_HOSTS, "AI host")

    @field_validator("permissions")
    @classmethod
    def p(cls, v):
        return _subset(v, MCP_PERMISSIONS, "permission")

    @model_validator(mode="after")
    def write_needs_approval(self):
        if self.mode != "none" and not self.permissions:
            raise ValueError("Choose at least one MCP permission level, or select 'No MCP'.")
        if "write" in self.permissions and not self.human_approval:
            raise ValueError("Describe which write actions need human approval.")
        return self


class BuilderIn(_Base):
    kind: Literal["builder", "proposal"] = "builder"
    selection: Selection
    profile: Profile
    data_sources: list[str] = Field(default_factory=list)
    features: list[str] = Field(default_factory=list)
    dashboard: Dashboard = Field(default_factory=Dashboard)
    reporting: Reporting = Field(default_factory=Reporting)
    scope: Scope
    mcp: Mcp = Field(default_factory=Mcp)
    contact: ContactPerson
    website: str | None = Field(default=None, max_length=200)

    @field_validator("data_sources")
    @classmethod
    def ds(cls, v):
        return _subset(v, DATA_SOURCES, "data source")

    @field_validator("features")
    @classmethod
    def ft(cls, v):
        return _subset(v, FEATURES, "feature")


class InquiryCreated(BaseModel):
    reference: str
    brief_markdown: str
    received_at: str


class StatusUpdate(_Base):
    status: str

    @field_validator("status")
    @classmethod
    def s(cls, v):
        if v not in LEAD_STATUSES:
            raise ValueError("Unknown status.")
        return v


class NoteIn(_Base):
    body: str = Field(min_length=1, max_length=4000)


class LoginIn(_Base):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=200)
