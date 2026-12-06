"""Delivery contract: python-only, no network, no real identity, documented rules."""

from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "app"

FORBIDDEN = {"requests", "httpx", "aiohttp", "urllib", "urllib3", "socket", "http", "smtplib"}


def _imports() -> dict[str, set[str]]:
    found = {}
    for path in PKG.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names.add(node.module.split(".")[0])
        found[str(path.relative_to(ROOT))] = names
    return found


def test_no_network_client_in_the_package():
    offenders = {p: n & FORBIDDEN for p, n in _imports().items() if n & FORBIDDEN}
    assert offenders == {}, offenders


def test_no_real_company_names_in_fixtures():
    members = json.loads((ROOT / "data" / "members.json").read_text(encoding="utf-8"))
    items = json.loads((ROOT / "data" / "items.json").read_text(encoding="utf-8"))
    assert all("虚构" in row["name"] for row in members)
    assert all("虚构" in row["title"] for row in items)
    expected = json.loads((ROOT / "data" / "expected_matches.json").read_text(encoding="utf-8"))
    assert set(expected) == {row["item_id"] for row in items}


def test_member_fixture_rows_are_numbered_and_fictional():
    rows = json.loads((ROOT / "data" / "members.json").read_text(encoding="utf-8"))
    assert all(row["name"].startswith("虚构") for row in rows)
    assert all(row["company_id"].startswith("M") for row in rows)


def test_readme_documents_the_scoring_table_and_the_crm_join_point():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for token in ("industry", "qualification", "region", "company_size", "policy_type"):
        assert token in readme
    assert "S2-CRM" in readme
    assert "members/tags" in readme
    assert "high_relevance" in readme
    assert "manual" in readme.lower()
