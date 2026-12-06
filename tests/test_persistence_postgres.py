"""The PostgreSQL 16 exclusion store on a real server.

The suite is skipped unless ``TEST_DATABASE_URL`` is set; CI runs it against the
``pgvector/pgvector:pg16`` service and the local evidence run uses PostgreSQL 16.4 with
TCP + SCRAM. The table is created by Alembic in CI (``alembic upgrade head``); these
tests only create it when it is missing, so they also exercise the migrated shape.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

pytest.importorskip("sqlalchemy")

from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.matching.matcher import match_members
from app.matching.persistence import Base, MatchManualExclusion, SqlExclusionStore

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not URL, reason="TEST_DATABASE_URL is not set (PostgreSQL 16 suite)"
)

ROOT = Path(__file__).resolve().parents[1]
ORG = uuid.UUID("11111111-1111-1111-1111-111111111111")
SITE = uuid.UUID("22222222-2222-2222-2222-222222222222")


@pytest.fixture(scope="session")
def engine():
    assert URL
    eng = create_engine(URL, future=True)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture(autouse=True)
def clean_table(engine):
    with engine.begin() as connection:
        connection.execute(text("delete from intel_match_manual_exclusion"))


@pytest.fixture()
def store(engine):
    return SqlExclusionStore(engine, org_id=ORG, site_id=SITE)


def test_add_for_item_remove_round_trip(store):
    store.add("I01", "M01", created_by="reviewer-7")
    store.add("I01", "M05")
    assert store.for_item("I01") == {"M01", "M05"}
    assert store.for_item("I02") == set()

    store.remove("I01", "M01")
    assert store.for_item("I01") == {"M05"}

    rows = store.active_rows("I01")
    assert len(rows) == 1
    assert rows[0].created_by == "system"
    assert rows[0].org_id == ORG and rows[0].site_id == SITE


def test_add_is_idempotent(store, engine):
    store.add("I01", "M01")
    store.add("I01", "M01")
    with Session(engine) as session:
        count = session.scalar(
            select(func.count())
            .select_from(MatchManualExclusion)
            .where(MatchManualExclusion.company_id == "M01")
        )
    assert count == 1


def test_a_removal_is_a_soft_delete_and_a_new_removal_creates_a_new_row(store, engine):
    store.add("I01", "M01")
    store.remove("I01", "M01")
    store.add("I01", "M01")
    factory: sessionmaker[Session] = sessionmaker(engine)
    with factory() as session:
        rows = list(
            session.scalars(
                select(MatchManualExclusion).where(MatchManualExclusion.company_id == "M01")
            )
        )
    assert len(rows) == 2
    assert sum(1 for row in rows if row.deleted_at is None) == 1
    assert store.for_item("I01") == {"M01"}


def test_store_is_isolated_by_org_and_site(engine, store):
    other_org = SqlExclusionStore(engine, org_id=uuid.uuid4(), site_id=SITE)
    other_site = SqlExclusionStore(engine, org_id=ORG, site_id=uuid.uuid4())
    store.add("I01", "M01")
    assert other_org.for_item("I01") == set()
    assert other_site.for_item("I01") == set()
    assert store.for_item("I01") == {"M01"}


def test_a_removal_survives_a_new_store_instance(store, engine):
    store.add("I01", "M01")
    restarted = SqlExclusionStore(engine, org_id=ORG, site_id=SITE)
    assert restarted.for_item("I01") == {"M01"}


def test_the_matcher_uses_the_store_and_keeps_a_removed_company_out(item_by_id, members, store):
    before = match_members(item_by_id["I01"], members)
    assert "M01" in {m.company_id for m in before.matches}

    store.add("I01", "M01", created_by="reviewer-7")
    after = match_members(
        item_by_id["I01"], members, manual_exclusions=store.for_item("I01")
    )
    assert "M01" not in {m.company_id for m in after.matches}
    assert {e.company_id: e.reason.value for e in after.excluded}["M01"] == "manual_exclusion"

    # Re-tagging must not resurrect it: the same store is read on every run.
    retagged = [replace(member, subscribed_policy_types=("subsidy", "talent")) for member in members]
    again = match_members(
        item_by_id["I01"], retagged, manual_exclusions=store.for_item("I01")
    )
    assert "M01" not in {m.company_id for m in again.matches}


def test_table_has_the_unified_columns_and_a_partial_unique_index(engine):
    inspector = inspect(engine)
    columns = {column["name"] for column in inspector.get_columns("intel_match_manual_exclusion")}
    assert {
        "id",
        "org_id",
        "site_id",
        "created_at",
        "created_by",
        "updated_at",
        "deleted_at",
    } <= columns
    indexes = {index["name"]: index for index in inspector.get_indexes("intel_match_manual_exclusion")}
    assert indexes["uq_intel_match_exclusion_active"]["unique"] is True
    assert "deleted_at IS NULL" in str(indexes["uq_intel_match_exclusion_active"]["dialect_options"])


def test_from_env_reads_the_connection_from_the_environment(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        SqlExclusionStore.from_env()

    monkeypatch.setenv("DATABASE_URL", URL or "")
    monkeypatch.delenv("ORG_ID", raising=False)
    with pytest.raises(RuntimeError, match="ORG_ID"):
        SqlExclusionStore.from_env()
