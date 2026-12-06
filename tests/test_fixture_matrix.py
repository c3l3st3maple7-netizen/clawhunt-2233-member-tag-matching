"""AC1: 10 fictional member companies x 5 fictional items, scores equal to the
hand-computed table in data/expected_matches.json - including the reason every other
company was excluded.
"""

from __future__ import annotations

import pytest

from tests.conftest import project


def test_every_item_matches_the_hand_computed_table(run_item, expected):
    for item_id, table in expected.items():
        result = run_item(item_id)
        assert project(result) == table, item_id


def test_matrix_covers_all_five_items_and_ten_companies(run_item, members, items):
    seen = set()
    for item in items:
        result = run_item(item.item_id)
        seen |= {m.company_id for m in result.matches}
        seen |= {e.company_id for e in result.excluded}
    # M04 appears in the matrix as an exclusion on other items; on I03 it is below the bar.
    assert seen == {m.company_id for m in members}
    assert len(items) == 5 and len(members) == 10


def test_each_company_is_accounted_for_exactly_once(run_item, items):
    for item in items:
        result = run_item(item.item_id)
        ids = [m.company_id for m in result.matches] + [e.company_id for e in result.excluded]
        # A surviving member below the 60 bar is not returned, but is counted.
        assert len(ids) == len(set(ids)), item.item_id
        assert len(ids) + result.below_threshold == 10, item.item_id


def test_results_are_sorted_by_score_then_company_id(run_item):
    for item_id in ("I01", "I02", "I03"):
        result = run_item(item_id)
        keys = [(-m.score, m.company_id) for m in result.matches]
        assert keys == sorted(keys), item_id


def test_scores_stay_inside_the_0_100_band(run_item, items):
    for item in items:
        for match in run_item(item.item_id).matches:
            assert 0 <= match.score <= 100
            assert sum(d.points for d in match.dimensions) == match.score


def test_high_relevance_and_suggested_bands_are_reported(run_item):
    i02 = run_item("I02")
    assert [(m.company_id, m.score, m.relevance) for m in i02.matches] == [
        ("M01", 100, "high_relevance"),
        ("M03", 100, "high_relevance"),
        ("M06", 95, "high_relevance"),
        ("M10", 85, "high_relevance"),  # exactly on the 85 boundary
    ]
    i03 = run_item("I03")  # the item constrains no qualification: at most 75 is reachable
    assert [(m.company_id, m.score, m.relevance) for m in i03.matches] == [
        ("M09", 70, "suggested"),
    ]
    assert i03.below_threshold == 1  # M04 scores 35 and is not a suggestion


def test_an_item_with_no_surviving_member_returns_an_empty_list(run_item):
    result = run_item("I04")
    assert result.matches == []
    assert result.truncated == 0
    reasons = {e.company_id: e.reason.value for e in result.excluded}
    assert reasons["M05"] == "personalization_opt_out"
    assert reasons["M08"] == "membership_not_active"
    assert reasons["M07"] == "region_mismatch"


@pytest.mark.parametrize("item_id,expected_ids", [("I01", ["M01", "M06", "M10"]), ("I02", ["M01", "M03", "M06", "M10"]), ("I05", ["M02"])])
def test_matched_company_sets(run_item, item_id, expected_ids):
    assert sorted(m.company_id for m in run_item(item_id).matches) == sorted(expected_ids)
