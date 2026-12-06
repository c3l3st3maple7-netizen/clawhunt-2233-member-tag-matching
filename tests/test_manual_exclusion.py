"""AC4: a company a reviewer removed is not added back by a later re-match."""

from __future__ import annotations

import json

from app.matching.exclusions import ManualExclusionStore
from app.matching.matcher import match_members


def test_removed_company_stays_out_of_the_next_match(item_by_id, members):
    item = item_by_id["I01"]
    before = {m.company_id for m in match_members(item, members).matches}
    assert "M01" in before

    store = ManualExclusionStore()
    store.add("I01", "M01")
    after = match_members(item, members, manual_exclusions=store.for_item("I01"))

    matched = {m.company_id for m in after.matches}
    assert "M01" not in matched
    assert matched == before - {"M01"}
    assert {e.company_id: e.reason.value for e in after.excluded}["M01"] == "manual_exclusion"


def test_removed_company_stays_out_after_its_tags_change(item_by_id, crm):
    """A re-tagging rerun must not resurrect a company the reviewer removed."""
    item = item_by_id["I02"]
    store = ManualExclusionStore()
    store.add("I02", "M10")

    crm.update_tags("M10", subscribed_policy_types=["tax"])
    result = match_members(item, crm.list_members(), manual_exclusions=store.for_item("I02"))
    assert "M10" not in {m.company_id for m in result.matches}
    assert {e.company_id for e in result.excluded if e.reason.value == "manual_exclusion"} == {"M10"}


def test_exclusion_survives_a_store_round_trip(tmp_path, item_by_id, members):
    path = tmp_path / "exclusions.json"
    store = ManualExclusionStore(path)
    store.add("I01", "M06")
    store.add("I05", "M02")

    reloaded = ManualExclusionStore(path)
    assert reloaded.for_item("I01") == {"M06"}
    assert reloaded.for_item("I05") == {"M02"}
    assert json.loads(path.read_text(encoding="utf-8")) == {"I01": ["M06"], "I05": ["M02"]}

    result = match_members(item_by_id["I05"], members, manual_exclusions=reloaded.for_item("I05"))
    assert result.matches == []
    assert {e.company_id: e.reason.value for e in result.excluded}["M02"] == "manual_exclusion"


def test_removing_the_exclusion_restores_the_company(tmp_path, item_by_id, members):
    store = ManualExclusionStore(tmp_path / "ex.json")
    store.add("I01", "M10")
    assert "M10" not in {m.company_id for m in match_members(item_by_id["I01"], members, manual_exclusions=store.for_item("I01")).matches}

    store.remove("I01", "M10")
    assert "M10" in {m.company_id for m in match_members(item_by_id["I01"], members, manual_exclusions=store.for_item("I01")).matches}


def test_exclusion_is_per_item(item_by_id, members):
    store = ManualExclusionStore()
    store.add("I01", "M01")
    other = match_members(item_by_id["I02"], members, manual_exclusions=store.for_item("I02"))
    assert "M01" in {m.company_id for m in other.matches}


def test_a_single_id_passed_as_a_string_is_not_split_into_characters(item_by_id, members):
    result = match_members(item_by_id["I01"], members, manual_exclusions="M01")
    assert "M01" not in {m.company_id for m in result.matches}
    assert {e.company_id: e.reason.value for e in result.excluded}["M01"] == "manual_exclusion"


def test_match_item_reads_the_crm_snapshot_and_the_store(item_by_id, crm):
    from app.matching.matcher import match_item

    store = ManualExclusionStore()
    store.add("I01", "M10")
    result = match_item(item_by_id["I01"], crm, store=store)
    assert {m.company_id for m in result.matches} == {"M01", "M06"}
    assert {e.company_id: e.reason.value for e in result.excluded}["M10"] == "manual_exclusion"

    # A re-tagged snapshot goes through the same entry point, with the same removal.
    crm.update_tags("M10", industry_tags=["software", "culture"], subscribed_policy_types=["subsidy"])
    again = match_item(item_by_id["I01"], crm, store=store)
    assert "M10" not in {m.company_id for m in again.matches}


def test_two_store_instances_on_one_file_do_not_lose_a_removal(tmp_path):
    """A reviewer and a re-match can hold separate store objects on the same file."""
    path = tmp_path / "ex.json"
    first, second = ManualExclusionStore(path), ManualExclusionStore(path)
    first.add("I01", "M01")
    second.add("I01", "M02")
    assert first.for_item("I01") == {"M01", "M02"}
    assert second.for_item("I01") == {"M01", "M02"}
