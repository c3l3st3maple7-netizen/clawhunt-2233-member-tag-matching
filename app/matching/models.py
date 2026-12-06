"""Domain objects for member/item matching. Fictional data only.

The CRM contract is deliberately read tolerantly at the edges (a paged CRM export can
carry string booleans, comma-joined tags, a missing display name or a status the ticket
does not know yet) and strictly in the middle: values that would change a jurisdiction
or a membership decision are validated rather than guessed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Literal

from .region import validate_region_code

Relevance = Literal["high_relevance", "suggested", "low"]


class RegionLevel(str, Enum):
    NATIONAL = "national"
    PROVINCE = "province"
    CITY = "city"
    DISTRICT = "district"


class MembershipStatus(str, Enum):
    ACTIVE = "active"
    PENDING = "pending"
    EXPIRED = "expired"
    SUSPENDED = "suspended"
    # Any status value the ticket has never seen ("frozen", "grace", ...). It fails
    # closed - an unknown status is never treated as active - and the raw value keeps
    # the reason readable on the review screen.
    UNKNOWN = "unknown"


class CompanySize(str, Enum):
    MICRO = "micro"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


ACTIVE_STATUSES = (MembershipStatus.ACTIVE,)


class CrmRowError(ValueError):
    """A CRM row that cannot be read without guessing a decision."""


_TRUE = {"true", "1", "yes", "y"}
_FALSE = {"false", "0", "no", "n", ""}


def _as_bool(value: object, *, field_name: str, company_id: str) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, int):
        return bool(value)
    text = str(value).strip().lower()
    if text in _TRUE:
        return True
    if text in _FALSE:
        return False
    raise CrmRowError(f"{company_id}: {field_name} is not a boolean: {value!r}")


def _as_tags(value: object) -> tuple[str, ...]:
    """Accept the CRM's list form, a comma-joined string, or null."""
    if value is None:
        return ()
    if isinstance(value, str):
        parts = value.split(",")
    elif isinstance(value, (list, tuple, set, frozenset)):
        parts = list(value)
    else:
        raise CrmRowError(f"tag field is neither a list nor a string: {value!r}")
    return tuple(str(part).strip() for part in parts if str(part).strip())


@dataclass(frozen=True)
class Member:
    company_id: str
    name: str
    industry_tags: tuple[str, ...]
    qualifications: tuple[str, ...]
    region_code: str  # 6-digit administrative code of the member's registered address
    company_size: CompanySize
    subscribed_policy_types: tuple[str, ...]
    personalization_opt_out: bool
    membership_status: MembershipStatus
    manager_id: str
    # The raw status string ("active", "frozen", ...) so an exclusion reads correctly.
    membership_status_raw: str = ""

    @property
    def display_name(self) -> str:
        return self.name or self.company_id

    @classmethod
    def from_crm(cls, row: dict) -> Member:
        company_id = str(row["company_id"])
        raw_status = str(row.get("membership_status") or "active").strip().lower()
        try:
            status = MembershipStatus(raw_status)
        except ValueError:
            status = MembershipStatus.UNKNOWN
        try:
            size = CompanySize(str(row["company_size"]).strip().lower())
        except KeyError as exc:
            raise CrmRowError(f"{company_id}: company_size is missing") from exc
        except ValueError as exc:
            raise CrmRowError(
                f"{company_id}: unknown company_size {row['company_size']!r}"
            ) from exc
        return cls(
            company_id=company_id,
            name=str(row.get("name") or company_id),
            industry_tags=_as_tags(row.get("industry_tags")),
            qualifications=_as_tags(row.get("qualifications")),
            region_code=str(row.get("region_code") or "").strip(),
            company_size=size,
            subscribed_policy_types=_as_tags(row.get("subscribed_policy_types")),
            personalization_opt_out=_as_bool(
                row.get("personalization_opt_out", False),
                field_name="personalization_opt_out",
                company_id=company_id,
            ),
            membership_status=status,
            manager_id=str(row.get("manager_id") or ""),
            membership_status_raw=raw_status,
        )


@dataclass(frozen=True)
class Item:
    """A policy item / intelligence entry to be matched against the member base."""

    item_id: str
    title: str
    industry_tags: tuple[str, ...]
    required_qualifications: tuple[str, ...]
    region_level: RegionLevel
    region_code: str | None
    policy_type: str
    target_company_sizes: tuple[CompanySize, ...]

    def __post_init__(self) -> None:
        if self.region_level is RegionLevel.NATIONAL:
            return
        # A city-level item carrying a district code (or any other level/code
        # disagreement) would silently widen or narrow the jurisdiction, so it is a
        # data error rather than a guess.
        validate_region_code(self.region_code, self.region_level)

    @classmethod
    def from_dict(cls, row: dict) -> Item:
        return cls(
            item_id=row["item_id"],
            title=row["title"],
            industry_tags=_as_tags(row.get("industry_tags")),
            required_qualifications=_as_tags(row.get("required_qualifications")),
            region_level=RegionLevel(str(row.get("region_level") or "national").strip().lower()),
            region_code=row.get("region_code"),
            policy_type=str(row.get("policy_type") or "").strip(),
            target_company_sizes=tuple(
                CompanySize(str(size).strip().lower())
                for size in row.get("target_company_sizes") or ()
            ),
        )


class ExclusionReason(str, Enum):
    REGION = "region_mismatch"
    QUALIFICATION = "qualification_missing"
    OPT_OUT = "personalization_opt_out"
    MEMBERSHIP = "membership_not_active"
    MANUAL = "manual_exclusion"


@dataclass(frozen=True)
class DimensionHit:
    dimension: str
    points: int
    max_points: int
    matched: tuple[str, ...] = ()
    note: str = ""

    def as_dict(self) -> dict:
        return {
            "dimension": self.dimension,
            "points": self.points,
            "max_points": self.max_points,
            "matched": list(self.matched),
            "note": self.note,
        }


@dataclass(frozen=True)
class Match:
    company_id: str
    company_name: str
    manager_id: str
    score: int
    relevance: Relevance
    dimensions: tuple[DimensionHit, ...]

    def as_dict(self) -> dict:
        return {
            "company_id": self.company_id,
            "company_name": self.company_name,
            "manager_id": self.manager_id,
            "score": self.score,
            "relevance": self.relevance,
            "dimensions": [d.as_dict() for d in self.dimensions],
            "matched_tags": {
                d.dimension: list(d.matched) for d in self.dimensions if d.matched
            },
        }


@dataclass(frozen=True)
class Excluded:
    company_id: str
    company_name: str
    reason: ExclusionReason
    detail: str = ""

    def as_dict(self) -> dict:
        return {
            "company_id": self.company_id,
            "company_name": self.company_name,
            "reason": self.reason.value,
            "detail": self.detail,
        }


@dataclass
class MatchResult:
    item_id: str
    item_title: str
    matches: list[Match] = field(default_factory=list)
    excluded: list[Excluded] = field(default_factory=list)
    truncated: int = 0
    # Members that passed the hard filters but scored below the 60 suggested bar. They
    # are not suggestions, so they are not returned in ``matches``; the count keeps the
    # workbench honest about how many were considered and left out.
    below_threshold: int = 0
    # Repeated company rows in the CRM snapshot (a pager boundary); only the last row
    # was used. Reported so a data problem stays visible instead of changing the count.
    duplicate_members: int = 0

    def as_dict(self) -> dict:
        return {
            "item_id": self.item_id,
            "item_title": self.item_title,
            "matches": [m.as_dict() for m in self.matches],
            "excluded": [e.as_dict() for e in self.excluded],
            "truncated": self.truncated,
            "below_threshold": self.below_threshold,
            "duplicate_members": self.duplicate_members,
        }

    @property
    def suggested(self) -> list[Match]:
        """Every returned member is at or above the suggested bar (60).

        high_relevance (>= 85) is the stronger half of the suggested band, so it is
        included here as well; use ``high_relevance`` for the narrower list.
        """
        return list(self.matches)

    @property
    def high_relevance(self) -> list[Match]:
        return [m for m in self.matches if m.relevance == "high_relevance"]
