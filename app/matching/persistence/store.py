"""The production exclusion store: PostgreSQL 16 through SQLAlchemy 2.

Same three methods as the JSON store, plus tenant scoping. Configuration comes only
from the environment (never a literal connection string in code):

    DATABASE_URL   postgresql+psycopg://user:password@host:5432/dbname
    ORG_ID         UUID of the organisation
    SITE_ID        UUID of the site

The table is created by Alembic (``alembic upgrade head``); the store never issues DDL.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

from sqlalchemy import Engine, create_engine, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from .models import MatchManualExclusion


def _uuid_from_env(name: str) -> uuid.UUID:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is required for the PostgreSQL exclusion store")
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise RuntimeError(f"{name} is not a UUID: {value!r}") from exc


class SqlExclusionStore:
    """Reviewer removals in PostgreSQL, isolated by (org_id, site_id)."""

    def __init__(self, engine: Engine, *, org_id: uuid.UUID, site_id: uuid.UUID):
        self._engine = engine
        self._session_factory: sessionmaker[Session] = sessionmaker(
            engine, expire_on_commit=False
        )
        self.org_id = org_id
        self.site_id = site_id

    @classmethod
    def from_env(cls) -> SqlExclusionStore:
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise RuntimeError("DATABASE_URL is required for the PostgreSQL exclusion store")
        engine = create_engine(url, pool_pre_ping=True)
        return cls(engine, org_id=_uuid_from_env("ORG_ID"), site_id=_uuid_from_env("SITE_ID"))

    def _active_filter(self, item_id: str):
        return (
            MatchManualExclusion.org_id == self.org_id,
            MatchManualExclusion.site_id == self.site_id,
            MatchManualExclusion.item_id == item_id,
            MatchManualExclusion.deleted_at.is_(None),
        )

    def add(self, item_id: str, company_id: str, *, created_by: str = "system") -> None:
        if not item_id or not company_id:
            raise ValueError("item_id and company_id are required")
        with self._session_factory() as session:
            existing = session.scalar(
                select(MatchManualExclusion.id).where(
                    *self._active_filter(item_id),
                    MatchManualExclusion.company_id == company_id,
                )
            )
            if existing is not None:
                return
            session.add(
                MatchManualExclusion(
                    org_id=self.org_id,
                    site_id=self.site_id,
                    item_id=item_id,
                    company_id=company_id,
                    created_by=created_by,
                )
            )
            try:
                session.commit()
            except IntegrityError:
                # Another writer inserted the same active row first: still one removal.
                session.rollback()

    def remove(self, item_id: str, company_id: str) -> None:
        now = datetime.now(UTC)
        with self._session_factory() as session:
            session.execute(
                update(MatchManualExclusion)
                .where(*self._active_filter(item_id), MatchManualExclusion.company_id == company_id)
                .values(deleted_at=now, updated_at=now)
            )
            session.commit()

    def for_item(self, item_id: str) -> set[str]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(MatchManualExclusion.company_id).where(*self._active_filter(item_id))
            )
            return set(rows)

    def active_rows(self, item_id: str) -> list[MatchManualExclusion]:
        """For tests and the audit screen; the matcher only needs ``for_item``."""
        with self._session_factory() as session:
            return list(
                session.scalars(
                    select(MatchManualExclusion).where(*self._active_filter(item_id))
                )
            )

    def dispose(self) -> None:
        self._engine.dispose()
