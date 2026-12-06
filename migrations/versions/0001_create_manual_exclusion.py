"""create intel_match_manual_exclusion

Revision ID: 0001_manual_exclusion
Revises:
Create Date: 2026-12-06

The one table this ticket owns: a reviewer's removal of a company from one item's
suggestion list. Unified columns (UUID id, org_id, site_id, created_at, created_by,
updated_at, deleted_at) and a partial unique index so one company can be removed once
per item per tenant while a soft-deleted row does not block a later removal.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_manual_exclusion"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "intel_match_manual_exclusion",
        sa.Column(
            "id",
            sa.Uuid(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("item_id", sa.String(length=64), nullable=False),
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=128), nullable=False, server_default="system"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("length(item_id) > 0", name="ck_intel_match_exclusion_item_id"),
        sa.CheckConstraint("length(company_id) > 0", name="ck_intel_match_exclusion_company_id"),
    )
    op.create_index(
        "uq_intel_match_exclusion_active",
        "intel_match_manual_exclusion",
        ["org_id", "site_id", "item_id", "company_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_intel_match_exclusion_item",
        "intel_match_manual_exclusion",
        ["org_id", "site_id", "item_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_intel_match_exclusion_item", table_name="intel_match_manual_exclusion")
    op.drop_index("uq_intel_match_exclusion_active", table_name="intel_match_manual_exclusion")
    op.drop_table("intel_match_manual_exclusion")
