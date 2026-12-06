"""SQLAlchemy 2 models for the one table this ticket owns.

The platform convention for business tables applies here: UUID primary key, org_id and
site_id for tenant isolation, created_at / created_by / updated_at, and deleted_at for
soft deletion. Amounts do not appear in this ticket.

A reviewer removal is a row; removing it again is a soft delete (``deleted_at``), so the
audit trail keeps who removed what and when, while the matcher only sees active rows.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Uuid, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class MatchManualExclusion(Base):
    """A company a reviewer removed from one item's suggestion list."""

    __tablename__ = "intel_match_manual_exclusion"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    # CRM/policy identifiers are external strings (the fixtures use M01 / I01).
    item_id: Mapped[str] = mapped_column(String(64), nullable=False)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False, server_default="system")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("length(item_id) > 0", name="ck_intel_match_exclusion_item_id"),
        CheckConstraint("length(company_id) > 0", name="ck_intel_match_exclusion_company_id"),
        # One active removal per company per item per tenant; a soft-deleted row does
        # not block a later re-removal.
        Index(
            "uq_intel_match_exclusion_active",
            "org_id",
            "site_id",
            "item_id",
            "company_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_intel_match_exclusion_item", "org_id", "site_id", "item_id"),
    )
