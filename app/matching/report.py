"""Human-readable reports: the rule table, the per-item match matrix, the hand check.

`python3 -m app.matching.report` regenerates docs/scoring-table.md and
docs/match-matrix.md from the fixtures, so the documentation cannot drift away from
the code that scores. The matrix prints the points of every dimension, which is exactly
the arithmetic a reviewer redoes by hand to check criterion 1.
"""

from __future__ import annotations

import json
from pathlib import Path

from .crm import DATA_DIR, StubCrmClient
from .matcher import match_all
from .models import Item, MatchResult
from .scoring import HIGH_RELEVANCE_AT, SUGGESTED_AT, TOTAL_POINTS, rule_table

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"
DIMENSIONS = ("industry", "qualification", "region", "company_size", "policy_type")


def load_items(path: Path | None = None) -> list[Item]:
    raw = json.loads(Path(path or DATA_DIR / "items.json").read_text(encoding="utf-8"))
    return [Item.from_dict(row) for row in raw]


def render_rule_table() -> str:
    lines = [
        "# Scoring rule table",
        "",
        f"Total {TOTAL_POINTS} points per member. Points are earned by a hit only: a dimension the item",
        "does not constrain has nothing to hit and awards 0, so an item reaches 100 only when it",
        "constrains all five dimensions. Bands: score >= "
        f"{HIGH_RELEVANCE_AT} is `high_relevance`, score >= {SUGGESTED_AT} is `suggested`,",
        "anything lower is not returned as a suggestion (`below_threshold`).",
        "",
        "Tags are compared after whitespace and case normalisation; `matched_tags` shows the",
        "item's own spelling. Every dimension's points are kept with the match, so the review",
        "screen explains a score without recomputing it.",
        "",
        "| Dimension | Points | Hit rule |",
        "|---|---:|---|",
    ]
    for row in rule_table():
        lines.append(f"| {row['dimension']} | {row['points']} | {row['rule']} |")
    lines += [
        "",
        "## Hard filters (applied before scoring, in this order)",
        "",
        "| # | Filter | Result |",
        "|---:|---|---|",
        "| 1 | company removed by a reviewer for this item | excluded `manual_exclusion` |",
        "| 2 | `personalization_opt_out = true` | excluded `personalization_opt_out` |",
        "| 3 | membership status not `active` | excluded `membership_not_active` |",
        "| 4 | item level province/city/district and the region does not cover the member | excluded `region_mismatch` |",
        "| 5 | a required qualification the member does not hold | excluded `qualification_missing` |",
        "",
        "At most 30 members are kept per item, highest score first, ties by company id.",
        "",
    ]
    return "\n".join(lines)


def render_item(result: MatchResult) -> str:
    lines = [f"### {result.item_id} · {result.item_title}", ""]
    if not result.matches:
        lines.append("_No member passes the filters._")
    else:
        labels = ("Ind", "Qual", "Region", "Size", "Policy")
        header = "| Company | " + " | ".join(labels) + " | Score | Relevance |"
        rule = "|---|" + "---:|" * (len(labels) + 2)
        lines += [header, rule]
        for match in result.matches:
            points = {d.dimension: d.points for d in match.dimensions}
            cells = " | ".join(str(points[name]) for name in DIMENSIONS)
            lines.append(
                f"| {match.company_id} {match.company_name} | {cells} | {match.score} | {match.relevance} |"
            )
    if result.truncated:
        lines += ["", f"_{result.truncated} further members did not fit the 30-row limit._"]
    if result.below_threshold:
        lines += [
            "",
            f"_{result.below_threshold} member(s) passed the filters but scored below 60 and are not shown._",
        ]
    lines += [
        "",
        f"Excluded: {len(result.excluded)} — "
        + ", ".join(f"{e.company_id}={e.reason.value}" for e in result.excluded),
        "",
    ]
    return "\n".join(lines)


def render_matrix(results: list[MatchResult]) -> str:
    lines = [
        "# Match matrix (fixtures)",
        "",
        "Points per dimension, summed to the score: only a hit earns its points. A member",
        "below the 60 bar is counted but not shown; a hard filter removes it entirely.",
        "",
    ]
    for result in results:
        lines.append(render_item(result))
    return "\n".join(lines)


def build_docs(docs_dir: Path | None = None) -> list[Path]:
    docs = Path(docs_dir or DOCS_DIR)
    docs.mkdir(parents=True, exist_ok=True)
    members = StubCrmClient().list_members()
    items = load_items()
    results = match_all(items, members)
    rule_path = docs / "scoring-table.md"
    matrix_path = docs / "match-matrix.md"
    rule_path.write_text(render_rule_table(), encoding="utf-8")
    matrix_path.write_text(render_matrix(results), encoding="utf-8")
    return [rule_path, matrix_path]


if __name__ == "__main__":  # pragma: no cover
    for path in build_docs():
        print(path)
