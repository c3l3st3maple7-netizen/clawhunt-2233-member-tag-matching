"""Region rules for a Chinese administrative hierarchy, kept in one place.

Codes are the six-digit administrative division codes: a province is ``310000``,
a city ``310100``, a district ``310105``. A member's registered address carries a
district code (or a city/province code when the address is only known that deep).

Matching rule: the item's region must *contain* the member's region.

    item 310000 (province) covers member 310105 (district)
    item 310100 (city)     covers member 310105
    item 310105 (district) covers only 310105

A mismatch at province / city / district level is a hard exclusion (the policy does
not apply outside its jurisdiction); a national item restricts nobody.

This module stays independent of ``models`` so that ``models.Item`` can validate its
own region on construction without an import cycle. Region levels are therefore handled
by their string value.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .models import RegionLevel

PREFIX_BY_LEVEL = {"province": 2, "city": 4, "district": 6}


def level_value(level: RegionLevel | str) -> str:
    return str(getattr(level, "value", level))


def _clean(code: str | None) -> str:
    return "".join(ch for ch in str(code or "") if ch.isdigit())


def validate_region_code(code: str | None, level: RegionLevel | str) -> str:
    """Return the cleaned code, or raise if it cannot describe that level.

    A province code ends ``0000``, a city code ``00`` (but is not itself a province
    code), and a district code does not end ``00``. Anything else is a data error: it
    would otherwise be read at the wrong prefix width and silently move the border.
    """
    name = level_value(level)
    digits = _clean(code)
    if len(digits) != 6:
        raise ValueError(f"{name} region code must be six digits: {code!r}")
    if name == "province" and not digits.endswith("0000"):
        raise ValueError(f"province region code must end 0000: {code!r}")
    if name == "city" and (not digits.endswith("00") or digits.endswith("0000")):
        raise ValueError(f"city region code must end 00 and not be a province code: {code!r}")
    if name == "district" and digits.endswith("00"):
        raise ValueError(f"district region code must not end 00: {code!r}")
    if name not in PREFIX_BY_LEVEL:
        raise ValueError(f"unknown region level: {level!r}")
    return digits


def region_covers(item_level: RegionLevel | str, item_code: str | None, member_code: str) -> bool:
    name = level_value(item_level)
    if name == "national":
        return True
    code = _clean(item_code)
    member = _clean(member_code)
    width = PREFIX_BY_LEVEL.get(name)
    if width is None or len(code) < 6 or len(member) < 6:
        return False
    return bool(member[:width] == code[:width])


def region_matches(item_level: RegionLevel | str, item_code: str | None, member_code: str) -> bool:
    return region_covers(item_level, item_code, member_code)


def describe(item_level: RegionLevel | str, item_code: str | None, member_code: str) -> str:
    name = level_value(item_level)
    if name == "national":
        return "national policy, no regional restriction"
    return f"{name} {_clean(item_code)} does not cover member region {_clean(member_code)}"


def hit_label(item_level: RegionLevel | str, item_code: str | None) -> str:
    name = level_value(item_level)
    if name == "national":
        return "national"
    return f"{name}:{_clean(item_code)}"
