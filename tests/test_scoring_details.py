"""The scoring arithmetic, the explanation it carries, and the 30-row cap."""

from __future__ import annotations

from app.matching.matcher import MAX_MATCHES, match_members
from app.matching.models import CompanySize, Item, Member, RegionLevel
from app.matching.scoring import (
    HIGH_RELEVANCE_AT,
    SUGGESTED_AT,
    TOTAL_POINTS,
    WEIGHTS,
    relevance,
    rule_table,
    score,
)


def _member(**overrides) -> Member:
    values = dict(
        company_id="X1",
        name="虚构样例",
        industry_tags=("software",),
        qualifications=("hi_tech",),
        region_code="310105",
        company_size=CompanySize.SMALL,
        subscribed_policy_types=("subsidy",),
        personalization_opt_out=False,
        membership_status=__import__("app.matching.models", fromlist=["MembershipStatus"]).MembershipStatus.ACTIVE,
        manager_id="mgr-x",
    )
    values.update(overrides)
    return Member(**values)


def _item(**overrides) -> Item:
    values = dict(
        item_id="T1",
        title="t",
        industry_tags=("software",),
        required_qualifications=("hi_tech",),
        region_level=RegionLevel.CITY,
        region_code="310100",
        policy_type="subsidy",
        target_company_sizes=(CompanySize.SMALL,),
    )
    values.update(overrides)
    return Item(**values)


def test_weights_add_up_to_one_hundred():
    assert TOTAL_POINTS == 100
    assert WEIGHTS == {"industry": 40, "qualification": 25, "region": 20, "company_size": 10, "policy_type": 5}
    assert sum(row["points"] for row in rule_table()) == 100


def test_a_full_hit_scores_one_hundred():
    total, hits = score(_item(), _member())
    assert total == 100
    assert [h.points for h in hits] == [40, 25, 20, 10, 5]


def test_each_missed_dimension_costs_its_weight():
    total, hits = score(_item(), _member(industry_tags=("trade",), subscribed_policy_types=("talent",)))
    assert total == 55  # industry (40) and policy type (5) missed
    assert {h.dimension: h.points for h in hits} == {
        "industry": 0,
        "qualification": 25,
        "region": 20,
        "company_size": 10,
        "policy_type": 0,
    }


def test_dimension_without_a_requirement_awards_no_points():
    """Points are for a hit; an unconstrained dimension has nothing to hit."""
    total, hits = score(
        _item(industry_tags=(), required_qualifications=(), target_company_sizes=(), policy_type=""),
        _member(),
    )
    assert total == 20  # region is the only constrained dimension left
    points = {h.dimension: h.points for h in hits}
    assert points == {
        "industry": 0,
        "qualification": 0,
        "region": 20,
        "company_size": 0,
        "policy_type": 0,
    }
    notes = {h.dimension: h.note for h in hits}
    assert notes["industry"].startswith("item states no industry requirement")
    assert notes["qualification"].startswith("item requires no qualification")
    assert notes["company_size"].startswith("item targets no particular size")


def test_relevance_bands():
    assert relevance(100) == "high_relevance"
    assert relevance(HIGH_RELEVANCE_AT) == "high_relevance"
    assert relevance(HIGH_RELEVANCE_AT - 1) == "suggested"
    assert relevance(SUGGESTED_AT) == "suggested"
    assert relevance(SUGGESTED_AT - 1) == "low"


def test_matched_tags_explain_the_score(item_by_id, members):
    result = match_members(item_by_id["I03"], members)
    m09 = next(m for m in result.matches if m.company_id == "M09")
    tags = m09.as_dict()["matched_tags"]
    assert tags["industry"] == ["finance", "software"]
    assert tags["region"] == ["city:110100"]
    assert tags["company_size"] == ["large"]
    assert "qualification" not in tags  # the item requires none, so nothing matched


def test_at_most_thirty_members_are_kept(item_by_id):
    many = [
        _member(
            company_id=f"B{i:02d}",
            industry_tags=("software",),
            subscribed_policy_types=("subsidy",),
            region_code="310105",
            company_size=CompanySize.SMALL,
        )
        for i in range(35)
    ]
    result = match_members(_item(item_id="CAP"), many)
    assert len(result.matches) == MAX_MATCHES == 30
    assert result.truncated == 5
    assert [m.company_id for m in result.matches] == [f"B{i:02d}" for i in range(30)]


def test_the_cap_keeps_the_highest_scores(item_by_id):
    members = [
        _member(company_id="LOW", industry_tags=("trade",), subscribed_policy_types=()),
        _member(company_id="HIGH", industry_tags=("software",)),
    ]
    result = match_members(_item(), members)
    assert [(m.company_id, m.score) for m in result.matches] == [("HIGH", 100)]
    assert result.below_threshold == 1


def test_no_members_is_not_an_error():
    result = match_members(_item(), [])
    assert result.matches == [] and result.excluded == [] and result.truncated == 0


def test_suggested_contains_high_relevance(item_by_id, members):
    result = match_members(item_by_id["I01"], members)
    # Every match on I01 is high relevance; a caller asking for the suggested list must
    # still receive them (>= 60 includes >= 85).
    assert [m.company_id for m in result.suggested] == ["M01", "M10", "M06"]
    assert {m.company_id for m in result.high_relevance} == {"M01", "M10", "M06"}


def test_a_member_below_sixty_is_counted_not_returned():
    member = _member(industry_tags=("trade",), subscribed_policy_types=())
    result = match_members(_item(), [member])
    assert result.matches == []
    assert result.suggested == [] and result.high_relevance == []
    assert result.below_threshold == 1
    assert relevance(55) == "low"  # the band still exists for direct scoring callers


def test_tags_compare_case_and_whitespace_insensitively():
    member = _member(
        industry_tags=(" Software ",),
        qualifications=("HI_TECH",),
        subscribed_policy_types=(" Subsidy",),
    )
    total, hits = score(_item(), member)
    assert total == 100
    by_dimension = {hit.dimension: hit for hit in hits}
    # The label is the item's spelling, which is what the reviewer checked.
    assert by_dimension["industry"].matched == ("software",)
    assert by_dimension["qualification"].matched == ("hi_tech",)
    assert by_dimension["policy_type"].matched == ("subsidy",)


def test_a_required_qualification_written_in_another_case_is_not_missing(item_by_id):
    from dataclasses import replace

    members = [replace(_member(company_id="Q1"), qualifications=("HI_TECH",))]
    result = match_members(item_by_id["I01"], members)
    assert [m.company_id for m in result.matches] == ["Q1"]


def test_a_repeated_company_row_is_scored_once():
    twice = [_member(company_id="D1", name="first"), _member(company_id="D1", name="second")]
    result = match_members(_item(), twice)
    assert [m.company_id for m in result.matches] == ["D1"]
    assert result.duplicate_members == 1
    # The later row of a paged read is the fresher one.
    assert result.matches[0].company_name == "second"
    assert result.matches[0].manager_id == "mgr-x"
