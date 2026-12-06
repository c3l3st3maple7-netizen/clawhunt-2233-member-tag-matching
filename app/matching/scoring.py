"""Scoring table - the rule the customer asked for, in one readable file.

    industry hit            40
    qualification hit       25   (a missing *required* qualification excludes instead)
    region hit              20   (a region mismatch excludes for province/city/district items)
    company size hit        10
    subscribed policy hit    5
    ----------------------------
    total                  100

A dimension the item does not constrain (no industry tags, no qualifications, no size
list, no subscription type) awards its full points: the item states no requirement, so
there is nothing a member can fail. Every dimension records what matched, so the review
screen can explain a score without recomputing it.

Tags are compared after whitespace and case normalisation (a CRM export may write
" Software " or "HI_TECH"); the label recorded in ``matched_tags`` is the item's own
spelling, which is what the reviewer checked.

Relevance bands: score >= 85 high_relevance, score >= 60 suggested. Below 60 the
member is still listed (the workbench shows it as low relevance) unless a filter above
removed it.
"""

from __future__ import annotations

from .models import DimensionHit, Item, Member, Relevance
from .region import hit_label, region_matches

WEIGHTS = {
    "industry": 40,
    "qualification": 25,
    "region": 20,
    "company_size": 10,
    "policy_type": 5,
}

TOTAL_POINTS = sum(WEIGHTS.values())
HIGH_RELEVANCE_AT = 85
SUGGESTED_AT = 60


def normalize_tag(tag: object) -> str:
    """Case- and whitespace-insensitive form used only for comparison."""
    return " ".join(str(tag).split()).casefold()


def _matched_labels(required: tuple[str, ...], held: tuple[str, ...]) -> tuple[str, ...]:
    held_forms = {normalize_tag(tag) for tag in held}
    hits = {normalize_tag(tag): tag for tag in required if normalize_tag(tag) in held_forms}
    return tuple(sorted(hits.values(), key=normalize_tag))


def industry_hit(item: Item, member: Member) -> DimensionHit:
    if not item.industry_tags:
        return DimensionHit(
            "industry",
            WEIGHTS["industry"],
            WEIGHTS["industry"],
            (),
            "item states no industry requirement",
        )
    matched = _matched_labels(item.industry_tags, member.industry_tags)
    points = WEIGHTS["industry"] if matched else 0
    return DimensionHit("industry", points, WEIGHTS["industry"], matched)


def qualification_hit(item: Item, member: Member) -> DimensionHit:
    if not item.required_qualifications:
        return DimensionHit(
            "qualification",
            WEIGHTS["qualification"],
            WEIGHTS["qualification"],
            (),
            "item requires no qualification",
        )
    matched = _matched_labels(item.required_qualifications, member.qualifications)
    points = WEIGHTS["qualification"] if matched else 0
    return DimensionHit("qualification", points, WEIGHTS["qualification"], matched)


def region_hit(item: Item, member: Member) -> DimensionHit:
    ok = region_matches(item.region_level, item.region_code, member.region_code)
    points = WEIGHTS["region"] if ok else 0
    label = hit_label(item.region_level, item.region_code)
    matched = (label,) if ok else ()
    return DimensionHit("region", points, WEIGHTS["region"], matched)


def size_hit(item: Item, member: Member) -> DimensionHit:
    if not item.target_company_sizes:
        return DimensionHit(
            "company_size",
            WEIGHTS["company_size"],
            WEIGHTS["company_size"],
            (),
            "item targets every size",
        )
    matched = (member.company_size.value,) if member.company_size in item.target_company_sizes else ()
    points = WEIGHTS["company_size"] if matched else 0
    return DimensionHit("company_size", points, WEIGHTS["company_size"], matched)


def policy_type_hit(item: Item, member: Member) -> DimensionHit:
    if not item.policy_type:
        return DimensionHit(
            "policy_type",
            WEIGHTS["policy_type"],
            WEIGHTS["policy_type"],
            (),
            "item states no policy type",
        )
    wanted = normalize_tag(item.policy_type)
    subscribed = {normalize_tag(tag) for tag in member.subscribed_policy_types}
    matched = (item.policy_type,) if wanted in subscribed else ()
    points = WEIGHTS["policy_type"] if matched else 0
    return DimensionHit("policy_type", points, WEIGHTS["policy_type"], matched)


def dimensions(item: Item, member: Member) -> tuple[DimensionHit, ...]:
    return (
        industry_hit(item, member),
        qualification_hit(item, member),
        region_hit(item, member),
        size_hit(item, member),
        policy_type_hit(item, member),
    )


def score(item: Item, member: Member) -> tuple[int, tuple[DimensionHit, ...]]:
    hits = dimensions(item, member)
    return sum(hit.points for hit in hits), hits


def relevance(total: int) -> Relevance:
    if total >= HIGH_RELEVANCE_AT:
        return "high_relevance"
    if total >= SUGGESTED_AT:
        return "suggested"
    return "low"


def rule_table() -> list[dict]:
    return [
        {"dimension": "industry", "points": WEIGHTS["industry"], "rule": "any shared industry tag"},
        {
            "dimension": "qualification",
            "points": WEIGHTS["qualification"],
            "rule": "member holds a required qualification",
        },
        {
            "dimension": "region",
            "points": WEIGHTS["region"],
            "rule": "item region covers the member's region",
        },
        {
            "dimension": "company_size",
            "points": WEIGHTS["company_size"],
            "rule": "member size is in the item's target sizes",
        },
        {
            "dimension": "policy_type",
            "points": WEIGHTS["policy_type"],
            "rule": "member subscribes to the policy type",
        },
    ]


assert TOTAL_POINTS == 100

__all__ = [
    "HIGH_RELEVANCE_AT",
    "SUGGESTED_AT",
    "TOTAL_POINTS",
    "WEIGHTS",
    "dimensions",
    "normalize_tag",
    "relevance",
    "rule_table",
    "score",
]
