"""organizations, branches, tenant columns, email outbox, report schedules

Revision ID: c4d1e7a9f203
Revises: abca7344b812
Create Date: 2026-12-10 19:40:00

Existing demo rows (imports, templates, sandbox records, reports) are assigned to the public-demo organization.
"""
from datetime import datetime, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c4d1e7a9f203"
down_revision: Union[str, Sequence[str], None] = "abca7344b812"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = ["import_jobs", "mapping_templates", "sandbox_records", "report_runs"]


def upgrade() -> None:
    orgs = op.create_table(
        "organizations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(48), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("timezone", sa.String(48), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("notify_emails", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)
    op.bulk_insert(orgs, [
        {"id": 1, "slug": "squbeck", "name": "SQUBECK", "kind": "internal", "timezone": "Asia/Jakarta", "currency": "USD",
         "notify_emails": [], "is_active": True, "created_at": datetime(2026, 12, 10, tzinfo=timezone.utc)},
        {"id": 2, "slug": "public-demo", "name": "Public demo (anonymous visitors)", "kind": "demo", "timezone": "Asia/Jakarta", "currency": "USD",
         "notify_emails": [], "is_active": True, "created_at": datetime(2026, 12, 10, tzinfo=timezone.utc)},
    ])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(sa.text("SELECT setval(pg_get_serial_sequence('organizations', 'id'), 2)"))

    for t in TENANT_TABLES:
        with op.batch_alter_table(t) as b:
            b.add_column(sa.Column("organization_id", sa.Integer(), nullable=True))
        op.execute(sa.text(f"UPDATE {t} SET organization_id = 2"))
        with op.batch_alter_table(t) as b:
            b.alter_column("organization_id", existing_type=sa.Integer(), nullable=False)
            b.create_foreign_key(f"fk_{t}_organization", "organizations", ["organization_id"], ["id"])
            b.create_index(f"ix_{t}_organization_id", ["organization_id"])

    op.create_table(
        "branches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("code", sa.String(16), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("region", sa.String(80), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "code", name="uq_branch_org_code"),
    )
    op.create_index("ix_branches_organization_id", "branches", ["organization_id"])

    op.create_table(
        "report_schedules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("day_of_month", sa.Integer(), nullable=False),
        sa.Column("recipients", sa.JSON(), nullable=False),
        sa.Column("formats", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_period", sa.String(7), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_report_schedules_organization_id", "report_schedules", ["organization_id"])

    op.create_table(
        "email_outbox",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("to", sa.JSON(), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("attachments", sa.JSON(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(300), nullable=True),
        sa.Column("provider", sa.String(16), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for col in ("organization_id", "status", "next_attempt_at", "created_at"):
        op.create_index(f"ix_email_outbox_{col}", "email_outbox", [col])


def downgrade() -> None:
    op.drop_table("email_outbox")
    op.drop_table("report_schedules")
    op.drop_table("branches")
    for t in TENANT_TABLES:
        with op.batch_alter_table(t) as b:
            b.drop_index(f"ix_{t}_organization_id")
            b.drop_constraint(f"fk_{t}_organization", type_="foreignkey")
            b.drop_column("organization_id")
    op.drop_index("ix_organizations_slug", table_name="organizations")
    op.drop_table("organizations")
