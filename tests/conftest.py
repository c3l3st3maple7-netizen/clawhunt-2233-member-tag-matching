from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.matching.crm import StubCrmClient
from app.matching.matcher import match_members
from app.matching.models import Item

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


@pytest.fixture(scope="session")
def members():
    return StubCrmClient(path=DATA / "members.json").list_members()


@pytest.fixture(scope="session")
def items() -> list[Item]:
    raw = json.loads((DATA / "items.json").read_text(encoding="utf-8"))
    return [Item.from_dict(row) for row in raw]


@pytest.fixture(scope="session")
def expected() -> dict:
    return json.loads((DATA / "expected_matches.json").read_text(encoding="utf-8"))


@pytest.fixture()
def item_by_id(items):
    return {item.item_id: item for item in items}


@pytest.fixture()
def crm(members):
    return StubCrmClient(path=DATA / "members.json")


def project(result) -> dict:
    """The part of a result the hand-computed table pins down."""
    return {
        "matches": [
            {
                "company_id": m.company_id,
                "score": m.score,
                "relevance": m.relevance,
                "matched_tags": {k: sorted(v) for k, v in m.as_dict()["matched_tags"].items()},
            }
            for m in result.matches
        ],
        "excluded": [{"company_id": e.company_id, "reason": e.reason.value} for e in result.excluded],
        "below_threshold": result.below_threshold,
    }


@pytest.fixture()
def run_item(item_by_id, members):
    def _run(item_id: str, **kwargs):
        return match_members(item_by_id[item_id], members, **kwargs)

    return _run
