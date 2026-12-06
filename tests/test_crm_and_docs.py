"""The CRM stub and the documentation generated from the same code."""

from __future__ import annotations

import json

from app.matching.crm import StubCrmClient
from app.matching.report import DOCS_DIR, build_docs, load_items, render_rule_table


def test_stub_exposes_the_ten_fixture_members():
    client = StubCrmClient()
    members = client.list_members()
    assert len(members) == 10
    assert {m.company_id for m in members} == {f"M{i:02d}" for i in range(1, 11)}
    assert client.get_member("M03").region_code == "320102"
    assert client.get_member("nope") is None


def test_stub_update_tags_changes_the_score(item_by_id, crm):
    item = item_by_id["I01"]
    from app.matching.matcher import match_members

    before = {m.company_id: m.score for m in match_members(item, crm.list_members()).matches}
    crm.update_tags("M06", subscribed_policy_types=["subsidy", "talent"])
    after = {m.company_id: m.score for m in match_members(item, crm.list_members()).matches}
    assert before["M06"] == 95 and after["M06"] == 100


def test_docs_are_generated_from_the_code():
    build_docs()
    rule_doc = (DOCS_DIR / "scoring-table.md").read_text(encoding="utf-8")
    assert rule_doc.strip() == render_rule_table().strip()
    assert "| industry | 40 |" in rule_doc
    matrix = (DOCS_DIR / "match-matrix.md").read_text(encoding="utf-8")
    for item in load_items():
        assert item.item_id in matrix


def test_fixtures_contain_no_real_company_or_person():
    for name in ("members.json", "items.json"):
        raw = json.loads((DOCS_DIR.parent / "data" / name).read_text(encoding="utf-8"))
        for row in raw:
            label = row.get("name") or row.get("title")
            assert "虚构" in label or "示例" in label, label
