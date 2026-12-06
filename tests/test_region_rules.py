"""AC2: a city-level policy never reaches a member outside that city.

Covered at the rule level (prefix containment) and against the fixtures, so a future
change to the region rules has to break one of these on purpose.
"""

from __future__ import annotations

import pytest

from app.matching.models import RegionLevel
from app.matching.region import describe, region_matches


@pytest.mark.parametrize(
    "level,item_code,member_code,expected",
    [
        (RegionLevel.NATIONAL, None, "310105", True),
        (RegionLevel.NATIONAL, None, "000000", True),
        (RegionLevel.PROVINCE, "310000", "310105", True),
        (RegionLevel.PROVINCE, "310000", "320102", False),
        (RegionLevel.CITY, "310100", "310105", True),
        (RegionLevel.CITY, "310100", "110108", False),
        (RegionLevel.DISTRICT, "310115", "310115", True),
        (RegionLevel.DISTRICT, "310115", "310105", False),
        (RegionLevel.CITY, "110100", "110108", True),
        (RegionLevel.CITY, None, "110108", False),
        (RegionLevel.CITY, "310100", "", False),
        (RegionLevel.PROVINCE, "3100", "310105", False),
    ],
)
def test_region_containment(level, item_code, member_code, expected):
    assert region_matches(level, item_code, member_code) is expected


def test_city_policy_excludes_a_member_in_another_city(run_item):
    result = run_item("I01")  # city 310100 (虚构上海)
    excluded = {e.company_id: e.reason.value for e in result.excluded}
    assert excluded["M03"] == "region_mismatch"  # 320102 (another province)
    assert excluded["M04"] == "region_mismatch"  # 110105 (another city)
    assert excluded["M09"] == "region_mismatch"  # 110108
    assert "M03" not in {m.company_id for m in result.matches}


def test_city_policy_keeps_a_member_in_the_same_city_other_district(run_item):
    matched = {m.company_id for m in run_item("I01").matches}
    assert {"M01", "M06", "M10"} <= matched  # 310105 / 310104 / 310110 under 310100


def test_district_policy_only_keeps_that_district(run_item):
    result = run_item("I05")  # district 310115
    assert [m.company_id for m in result.matches] == ["M02"]
    assert {e.company_id for e in result.excluded if e.reason.value == "region_mismatch"} >= {"M01", "M06", "M10"}


def test_national_policy_restricts_nobody_by_region(run_item):
    result = run_item("I02")
    assert not [e for e in result.excluded if e.reason.value == "region_mismatch"]
    region_points = {d.dimension: d for d in result.matches[0].dimensions}["region"]
    assert region_points.points == region_points.max_points == 20
    assert region_points.matched == ("national",)


def test_region_exclusion_explains_itself(run_item):
    result = run_item("I03")
    m03 = next(e for e in result.excluded if e.company_id == "M03")
    assert m03.reason.value == "region_mismatch"
    assert "110100" in m03.detail and "320102" in m03.detail
    assert describe(RegionLevel.CITY, "110100", "320102") == (
        "city 110100 does not cover member region 320102"
    )


def _item(**overrides):
    from app.matching.models import CompanySize, Item

    values = dict(
        item_id="R1",
        title="t",
        industry_tags=(),
        required_qualifications=(),
        region_level=RegionLevel.CITY,
        region_code="310100",
        policy_type="",
        target_company_sizes=(CompanySize.SMALL,),
    )
    values.update(overrides)
    return Item(**values)


@pytest.mark.parametrize(
    "level,code",
    [
        (RegionLevel.CITY, "310105"),  # district code under a city level
        (RegionLevel.PROVINCE, "310100"),  # city code under a province level
        (RegionLevel.DISTRICT, "310100"),  # city code under a district level
        (RegionLevel.CITY, "310000"),  # province code under a city level
        (RegionLevel.CITY, None),
        (RegionLevel.DISTRICT, "3101"),
        (RegionLevel.CITY, "31-01-05"),
    ],
)
def test_an_item_region_code_must_describe_its_declared_level(level, code):
    with pytest.raises(ValueError):
        _item(region_level=level, region_code=code)


def test_a_national_item_ignores_any_region_code():
    item = _item(region_level=RegionLevel.NATIONAL, region_code="310100")
    assert region_matches(item.region_level, item.region_code, "110108") is True


def test_a_malformed_member_code_never_matches_a_regional_item():
    assert region_matches(RegionLevel.CITY, "310100", "31010") is False
    assert region_matches(RegionLevel.CITY, "310100", "3101O5") is False
    assert region_matches(RegionLevel.CITY, "310100", "") is False
