"""AC3: a member who opted out of personalised matching never appears in a result."""

from __future__ import annotations

from dataclasses import replace

from app.matching.matcher import match_members


def test_opt_out_member_is_absent_from_every_item(run_item, items, expected):
    for item in items:
        result = run_item(item.item_id)
        assert "M05" not in {m.company_id for m in result.matches}, item.item_id
        reason = {e.company_id: e.reason.value for e in result.excluded}.get("M05")
        assert reason == "personalization_opt_out", item.item_id
    assert expected["I04"]["matches"] == []


def test_opt_out_wins_over_a_perfect_score(item_by_id, members):
    """M05 would score 100 on I04's industry/region/qualification combination if the
    opt-out were ignored; the filter removes it first."""
    member = next(m for m in members if m.company_id == "M05")
    # Same company, opt-out lifted and the qualification it lacks added back: nothing
    # else about the opt-out rule is touched.
    optimistic = replace(member, personalization_opt_out=False, qualifications=("iso9001",))
    result = match_members(item_by_id["I04"], [optimistic])
    assert result.matches, "with the opt-out ignored this member does match the item"
    assert result.matches[0].score == 60  # industry miss only

    result = match_members(item_by_id["I04"], [member])
    assert result.matches == []
    assert [e.reason.value for e in result.excluded] == ["personalization_opt_out"]


def test_opt_out_is_reported_before_region_and_qualification(item_by_id, members):
    """A member that fails several filters is reported with the first one that ran."""
    by_id = {m.company_id: m for m in members}

    # M03 is in another province for I01 (city 310100) and holds hi_tech.
    region_and_opt_out = replace(by_id["M03"], personalization_opt_out=True)
    result = match_members(item_by_id["I01"], [region_and_opt_out])
    assert result.matches == []
    assert [e.reason.value for e in result.excluded] == ["personalization_opt_out"]
    assert "opted out" in result.excluded[0].detail

    # M02 is in the city but lacks the required qualification for I01.
    qual_and_opt_out = replace(by_id["M02"], personalization_opt_out=True)
    result = match_members(item_by_id["I01"], [qual_and_opt_out])
    assert [e.reason.value for e in result.excluded] == ["personalization_opt_out"]


def test_turning_opt_out_off_puts_the_member_back(item_by_id, crm):
    """Re-tagging through the CRM stub re-scores; nothing else changes."""
    item = item_by_id["I04"]
    before = match_members(item, crm.list_members())
    assert "M05" in {e.company_id for e in before.excluded}

    crm.update_tags("M05", personalization_opt_out=False, qualifications=["iso9001"])
    after = match_members(item, crm.list_members())
    ids = {m.company_id for m in after.matches}
    assert ids == {"M05"}
    assert after.matches[0].score == 60  # trade industry does not hit; the rest does
    assert after.matches[0].relevance == "suggested"
