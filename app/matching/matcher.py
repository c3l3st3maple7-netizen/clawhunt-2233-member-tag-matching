"""match_members(item) -> MatchResult.

Hard filters run before scoring, in this order, so an excluded company never appears
in the result and the reason is recorded once:

    1. manually excluded for this item  (a human removed it from the list)
    2. personalization_opt_out = true
    3. membership status not active
    4. region mismatch (province / city / district items only)
    5. a required qualification the member does not hold

Scoring then runs on what is left, and only a real hit earns its points. A member that
scores below the suggested bar (60) is not a suggestion: it is counted as
``below_threshold`` and not returned in ``matches``. Matches are sorted by score (desc),
then by company id for a stable order, and the first ``MAX_MATCHES`` (30) are kept. The
count that did not fit is reported as ``truncated`` so the UI can say "30 of 34".

A paged CRM read can repeat a company at a cursor boundary. Only the last row for a
company id is used (the later row is the fresher one), and the number of repeats is
reported as ``duplicate_members`` instead of letting one company occupy two rows.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from .crm import CrmClient
from .exclusions import ExclusionStore
from .models import (
    ACTIVE_STATUSES,
    Excluded,
    ExclusionReason,
    Item,
    Match,
    MatchResult,
    Member,
    RegionLevel,
)
from .region import describe, region_matches
from .scoring import SUGGESTED_AT, normalize_tag, relevance, score

MAX_MATCHES = 30


def _exclusion(item: Item, member: Member, manual: set[str]) -> Excluded | None:
    if member.company_id in manual:
        return Excluded(
            member.company_id,
            member.display_name,
            ExclusionReason.MANUAL,
            "removed by a reviewer for this item",
        )
    if member.personalization_opt_out:
        return Excluded(
            member.company_id,
            member.display_name,
            ExclusionReason.OPT_OUT,
            "member opted out of personalised matching",
        )
    if member.membership_status not in ACTIVE_STATUSES:
        status = member.membership_status_raw or member.membership_status.value
        return Excluded(
            member.company_id,
            member.display_name,
            ExclusionReason.MEMBERSHIP,
            f"membership status is {status}",
        )
    if item.region_level is not RegionLevel.NATIONAL and not region_matches(
        item.region_level, item.region_code, member.region_code
    ):
        return Excluded(
            member.company_id,
            member.display_name,
            ExclusionReason.REGION,
            describe(item.region_level, item.region_code, member.region_code),
        )
    held = {normalize_tag(q) for q in member.qualifications}
    missing = [q for q in item.required_qualifications if normalize_tag(q) not in held]
    if missing:
        return Excluded(
            member.company_id,
            member.display_name,
            ExclusionReason.QUALIFICATION,
            "missing required qualification: " + ", ".join(sorted(missing)),
        )
    return None


def _unique_members(members: Iterable[Member]) -> tuple[list[Member], int]:
    by_id: dict[str, Member] = {}
    duplicates = 0
    for member in members:
        if member.company_id in by_id:
            duplicates += 1
        by_id[member.company_id] = member
    return list(by_id.values()), duplicates


def match_members(
    item: Item,
    members: Iterable[Member],
    *,
    manual_exclusions: Iterable[str] | str | None = None,
) -> MatchResult:
    if isinstance(manual_exclusions, str):
        manual = {manual_exclusions}
    else:
        manual = set(manual_exclusions or ())
    unique, duplicates = _unique_members(members)
    result = MatchResult(
        item_id=item.item_id,
        item_title=item.title,
        duplicate_members=duplicates,
    )
    ranked: list[Match] = []

    for member in unique:
        exclusion = _exclusion(item, member, manual)
        if exclusion is not None:
            result.excluded.append(exclusion)
            continue
        total, hits = score(item, member)
        ranked.append(
            Match(
                company_id=member.company_id,
                company_name=member.display_name,
                manager_id=member.manager_id,
                score=total,
                relevance=relevance(total),
                dimensions=hits,
            )
        )

    ranked.sort(key=lambda m: (-m.score, m.company_id))
    suggested = [match for match in ranked if match.score >= SUGGESTED_AT]
    result.matches = suggested[:MAX_MATCHES]
    result.truncated = max(0, len(suggested) - MAX_MATCHES)
    result.below_threshold = len(ranked) - len(suggested)
    result.excluded.sort(key=lambda e: e.company_id)
    return result


def match_all(
    items: Sequence[Item],
    members: Sequence[Member],
    *,
    manual_exclusions: dict[str, set[str]] | None = None,
) -> list[MatchResult]:
    """One result per item, sharing the same member snapshot (re-tagging reruns this).

    Read-only: it returns a new list of results and writes nothing - no store and no
    database is touched - so a bulk re-score cannot overwrite stored matches.
    """
    exclusions = manual_exclusions or {}
    return [
        match_members(item, members, manual_exclusions=exclusions.get(item.item_id, set()))
        for item in items
    ]


def match_item(item: Item, client: CrmClient, *, store: ExclusionStore | None = None) -> MatchResult:
    """The ticket's entry point: read the member snapshot from the CRM, then match.

    ``store`` is the reviewer-removal store (in-memory, JSON or PostgreSQL); without it
    there are no manual exclusions for this run.
    """
    manual = store.for_item(item.item_id) if store is not None else set()
    return match_members(item, client.list_members(), manual_exclusions=manual)
