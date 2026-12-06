"""AC1's independent oracle.

The fixture matrix in ``data/expected_matches.json`` is the hand computation. This test
re-derives every one of the 50 company x item pairs from ``data/members.json`` and
``data/items.json`` with its own implementation of the ticket's rules - it does not
import the matcher, the scorer or the region helper - and then checks that both the
table and the module agree with it. A shared mistake in the module and the generated
table therefore cannot hide here.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.matching.crm import StubCrmClient
from app.matching.matcher import match_members
from app.matching.models import Item

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
WEIGHTS = {
    "industry": 40,
    "qualification": 25,
    "region": 20,
    "company_size": 10,
    "policy_type": 5,
}
WIDTH = {"province": 2, "city": 4, "district": 6}


def _covers(item: dict, member: dict) -> bool:
    level = item["region_level"]
    if level == "national":
        return True
    item_code = str(item.get("region_code") or "")
    member_code = str(member.get("region_code") or "")
    if len(item_code) < 6 or len(member_code) < 6:
        return False
    width = WIDTH[level]
    return member_code[:width] == item_code[:width]


def _norm(tag: object) -> str:
    return " ".join(str(tag).split()).casefold()


def _oracle(item: dict, member: dict) -> tuple[str, int, dict]:
    """Return (status, score, points-or-reason); status is match / below / excluded.

    Points are earned by a hit only. A dimension the item does not constrain earns 0,
    and a surviving member below 60 is a ``below`` result rather than a suggestion.
    """
    if member["personalization_opt_out"]:
        return "excluded", 0, {"reason": "personalization_opt_out"}
    if member["membership_status"] != "active":
        return "excluded", 0, {"reason": "membership_not_active"}
    if not _covers(item, member):
        return "excluded", 0, {"reason": "region_mismatch"}
    held = {_norm(q) for q in member["qualifications"]}
    if any(_norm(q) not in held for q in item["required_qualifications"]):
        return "excluded", 0, {"reason": "qualification_missing"}

    industry = (
        WEIGHTS["industry"]
        if {_norm(t) for t in item["industry_tags"]} & {_norm(t) for t in member["industry_tags"]}
        else 0
    )
    required = item["required_qualifications"]
    qualification = (
        WEIGHTS["qualification"]
        if required and all(_norm(q) in held for q in required)
        else 0
    )
    region = WEIGHTS["region"] if _covers(item, member) else 0
    sizes = item["target_company_sizes"]
    company_size = WEIGHTS["company_size"] if (sizes and member["company_size"] in sizes) else 0
    policy_type = (
        WEIGHTS["policy_type"]
        if item["policy_type"]
        and _norm(item["policy_type"]) in {_norm(t) for t in member["subscribed_policy_types"]}
        else 0
    )
    points = {
        "industry": industry,
        "qualification": qualification,
        "region": region,
        "company_size": company_size,
        "policy_type": policy_type,
    }
    total = sum(points.values())
    return ("below" if total < 60 else "match"), total, points


def _band(score: int) -> str:
    if score >= 85:
        return "high_relevance"
    if score >= 60:
        return "suggested"
    return "low"


def test_expected_table_equals_the_independent_hand_computation():
    members = json.loads((DATA / "members.json").read_text(encoding="utf-8"))
    items = json.loads((DATA / "items.json").read_text(encoding="utf-8"))
    expected = json.loads((DATA / "expected_matches.json").read_text(encoding="utf-8"))

    for item in items:
        matches, excluded, below = [], [], 0
        for member in members:
            status, score, detail = _oracle(item, member)
            if status == "excluded":
                excluded.append({"company_id": member["company_id"], "reason": detail["reason"]})
            elif status == "below":
                below += 1
            else:
                matches.append(
                    {
                        "company_id": member["company_id"],
                        "score": score,
                        "relevance": _band(score),
                        "points": detail,
                    }
                )
        matches.sort(key=lambda row: (-row["score"], row["company_id"]))
        table = expected[item["item_id"]]
        assert [row["company_id"] for row in matches] == [row["company_id"] for row in table["matches"]]
        assert [(row["score"], row["relevance"]) for row in matches] == [
            (row["score"], row["relevance"]) for row in table["matches"]
        ]
        assert excluded == table["excluded"]
        assert below == table["below_threshold"]


def test_module_equals_the_independent_hand_computation():
    rows = json.loads((DATA / "members.json").read_text(encoding="utf-8"))
    raw_items = json.loads((DATA / "items.json").read_text(encoding="utf-8"))
    members = StubCrmClient(path=DATA / "members.json").list_members()
    items = [Item.from_dict(row) for row in raw_items]
    by_id = {row["company_id"]: row for row in rows}
    item_rows = {row["item_id"]: row for row in raw_items}

    for item in items:
        result = match_members(item, members)
        below = 0
        for member in members:
            status, expected_score, detail = _oracle(item_rows[item.item_id], by_id[member.company_id])
            if status == "below":
                below += 1
        assert result.below_threshold == below, item.item_id

        for match in result.matches:
            status, expected_score, points = _oracle(item_rows[item.item_id], by_id[match.company_id])
            assert status == "match"
            assert match.score == expected_score, (item.item_id, match.company_id)
            assert {d.dimension: d.points for d in match.dimensions} == points
            assert match.relevance == _band(expected_score)
        for excluded in result.excluded:
            status, _, detail = _oracle(item_rows[item.item_id], by_id[excluded.company_id])
            assert status == "excluded"
            assert excluded.reason.value == detail["reason"]
