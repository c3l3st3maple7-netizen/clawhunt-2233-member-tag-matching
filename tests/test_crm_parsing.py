"""CRM row parsing: the contract is read tolerantly at the edges, strictly in decisions."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.matching.crm import StubCrmClient
from app.matching.matcher import match_members
from app.matching.models import CrmRowError, MembershipStatus

ROOT = Path(__file__).resolve().parents[1]


def _row(company_id: str = "M01", **changes) -> dict:
    rows = json.loads((ROOT / "data" / "members.json").read_text(encoding="utf-8"))
    row = next(r for r in rows if r["company_id"] == company_id)
    row = dict(row)
    row.update(changes)
    return row


def test_a_row_without_a_display_name_falls_back_to_the_company_id():
    row = _row()
    row.pop("name")
    member = StubCrmClient(rows=[row]).list_members()[0]
    assert member.name == "M01"
    assert member.display_name == "M01"


def test_comma_joined_tags_are_split_instead_of_becoming_characters():
    member = StubCrmClient(rows=[_row(industry_tags="software, ai")]).list_members()[0]
    assert member.industry_tags == ("software", "ai")


@pytest.mark.parametrize(
    "value,expected",
    [
        (True, True),
        (False, False),
        ("true", True),
        ("TRUE", True),
        ("false", False),
        ("0", False),
        (0, False),
        (1, True),
        (None, False),
    ],
)
def test_boolean_fields_accept_the_forms_a_crm_export_carries(value, expected):
    member = StubCrmClient(rows=[_row(personalization_opt_out=value)]).list_members()[0]
    assert member.personalization_opt_out is expected


def test_an_unreadable_boolean_is_an_error_not_a_coercion():
    with pytest.raises(CrmRowError, match="personalization_opt_out"):
        StubCrmClient(rows=[_row(personalization_opt_out="maybe")]).list_members()


def test_an_unknown_membership_status_fails_closed_and_keeps_the_raw_value(item_by_id):
    member = StubCrmClient(rows=[_row(membership_status="frozen")]).list_members()[0]
    assert member.membership_status is MembershipStatus.UNKNOWN
    result = match_members(item_by_id["I01"], [member])
    assert result.matches == []
    assert result.excluded[0].reason.value == "membership_not_active"
    assert "frozen" in result.excluded[0].detail


def test_an_unknown_company_size_is_named_in_the_error():
    with pytest.raises(CrmRowError, match="company_size"):
        StubCrmClient(rows=[_row(company_size="gigantic")]).list_members()


def test_a_missing_region_code_becomes_empty_and_fails_closed(item_by_id):
    member = StubCrmClient(rows=[_row(region_code=None)]).list_members()[0]
    assert member.region_code == ""
    result = match_members(item_by_id["I01"], [member])
    assert {e.company_id: e.reason.value for e in result.excluded}["M01"] == "region_mismatch"
