"""Small CLI so the result can be inspected without writing Python.

    python3 -m app.matching.cli items
    python3 -m app.matching.cli match --item I01 [--exclude M01] [--json]
    python3 -m app.matching.cli matrix [--json]
"""

from __future__ import annotations

import argparse
import json

from .crm import StubCrmClient
from .exclusions import ManualExclusionStore
from .matcher import match_all, match_members
from .report import load_items, render_item, render_matrix


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.matching.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("items")

    one = sub.add_parser("match")
    one.add_argument("--item", required=True)
    one.add_argument("--exclude", action="append", default=[])
    one.add_argument("--exclusion-file", default=None)
    one.add_argument("--json", action="store_true")

    every = sub.add_parser("matrix")
    every.add_argument("--exclusion-file", default=None)
    every.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    members = StubCrmClient().list_members()
    items = load_items()

    if args.command == "items":
        for item in items:
            print(f"{item.item_id} {item.region_level.value} {item.title}")
        return 0

    if args.command == "match":
        found = next((i for i in items if i.item_id == args.item), None)
        if found is None:
            print(f"unknown item {args.item}")
            return 2
        manual = set(args.exclude)
        if args.exclusion_file:
            manual |= ManualExclusionStore(args.exclusion_file).for_item(found.item_id)
        result = match_members(found, members, manual_exclusions=manual)
        if args.json:
            print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        else:
            print(render_item(result))
        return 0

    exclusions: dict[str, set[str]] = {}
    if args.exclusion_file:
        exclusion_store = ManualExclusionStore(args.exclusion_file)
        exclusions = {item.item_id: exclusion_store.for_item(item.item_id) for item in items}
    results = match_all(items, members, manual_exclusions=exclusions)
    if args.json:
        print(json.dumps([r.as_dict() for r in results], ensure_ascii=False, indent=2))
    else:
        print(render_matrix(results))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
