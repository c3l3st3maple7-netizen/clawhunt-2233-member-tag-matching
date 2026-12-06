"""Reviewer-removed companies, remembered per item.

The rule from the ticket: a company a reviewer removed from an item's suggestion list
is not added back by a later re-match, even after the item or the member's tags change.
Two implementations share the tiny ``ExclusionStore`` contract:

* ``ManualExclusionStore`` - a JSON file, for local runs and tests;
* ``app.matching.persistence.SqlExclusionStore`` - the production store on PostgreSQL
  16, with the unified business columns (UUID id, org_id, site_id, timestamps,
  soft delete) so a removal is auditable and survives a restart.

Both are swappable behind the same three methods.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class ExclusionStore(Protocol):
    def add(self, item_id: str, company_id: str, *, created_by: str = "system") -> None: ...

    def remove(self, item_id: str, company_id: str) -> None: ...

    def for_item(self, item_id: str) -> set[str]: ...


class ManualExclusionStore:
    """JSON-backed store. Atomic writes: a crash cannot leave a half-written file."""

    def __init__(self, path: Path | str | None = None):
        self._path = Path(path) if path else None
        self._by_item: dict[str, set[str]] = {}
        if self._path and self._path.exists():
            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                # Dropping the file would silently put removed companies back in the
                # list, so a corrupt store is an error the operator must see.
                raise RuntimeError(f"unreadable exclusion store {self._path}: {exc}") from exc
            self._by_item = {item: set(companies) for item, companies in raw.items()}

    def add(self, item_id: str, company_id: str, *, created_by: str = "system") -> None:
        self._by_item.setdefault(item_id, set()).add(company_id)
        self._flush()

    def remove(self, item_id: str, company_id: str) -> None:
        if company_id in self._by_item.get(item_id, set()):
            self._by_item[item_id].discard(company_id)
            self._flush()

    def for_item(self, item_id: str) -> set[str]:
        return set(self._by_item.get(item_id, set()))

    def as_dict(self) -> dict[str, list[str]]:
        return {item: sorted(companies) for item, companies in self._by_item.items()}

    def _flush(self) -> None:
        if not self._path:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.as_dict(), ensure_ascii=False, indent=2)
        handle, temp_name = tempfile.mkstemp(
            dir=self._path.parent, prefix=self._path.name, suffix=".tmp"
        )
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, self._path)
        except BaseException:
            Path(temp_name).unlink(missing_ok=True)
            raise
