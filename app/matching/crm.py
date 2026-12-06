"""CRM stub - the join point to S2-CRM.

In production the tags come from the CRM service:

    GET {CRM_BASE_URL}/internal/v1/members/tags
        ?org_id=…&site_id=…&updated_since=…
    → {"items": [{"company_id": …, "industry_tags": [...], "qualifications": [...],
                  "region_code": "310105", "company_size": "small",
                  "subscribed_policy_types": [...], "personalization_opt_out": false,
                  "membership_status": "active", "manager_id": "…"}],
       "next_cursor": "…"}

This module ships the same contract reading a local file, so the matcher runs with no
network and no credentials. To connect the real CRM, implement `CrmClient.list_members`
with that HTTP call (field names identical) and pass the client to
`matcher.match_item(item, client, store=...)`; the matcher and every test stay unchanged.
A production client is bound to one tenant (org_id / site_id from configuration) and
follows `next_cursor` until it is empty. There is deliberately no HTTP client in this
package.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

from .models import Member

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


class CrmClient(Protocol):
    def list_members(self) -> list[Member]: ...

    def get_member(self, company_id: str) -> Member | None: ...


class StubCrmClient:
    """Reads a JSON array of member rows - the fictional fixture set."""

    def __init__(self, rows: list[dict] | None = None, *, path: Path | None = None):
        if rows is None:
            source = path or DATA_DIR / "members.json"
            rows = json.loads(Path(source).read_text(encoding="utf-8"))
        self._rows = {row["company_id"]: row for row in rows}

    def list_members(self) -> list[Member]:
        return [Member.from_crm(row) for row in self._rows.values()]

    def get_member(self, company_id: str) -> Member | None:
        row = self._rows.get(company_id)
        return Member.from_crm(row) if row else None

    def update_tags(self, company_id: str, **changes) -> Member:
        """Stands in for the CRM's tag update, so a re-tagging can be exercised."""
        row = dict(self._rows[company_id])
        row.update(changes)
        self._rows[company_id] = row
        return Member.from_crm(row)
