"""Reviewer-removed companies, remembered per item.

The rule from the ticket: a company a reviewer removed from an item's suggestion list
is not added back by a later re-match, even after the item or the member's tags change.
Two implementations share the tiny ``ExclusionStore`` contract:

* ``ManualExclusionStore`` - a JSON file for local runs and tests. Writes take an
  exclusive lock (``fcntl.flock``) on a sibling ``.lock`` file and re-read the file
  before changing it, so two processes on the same host do not lose a removal; the file
  itself is replaced atomically.
* ``app.matching.persistence.SqlExclusionStore`` - the production store on PostgreSQL
  16, with the unified business columns (UUID id, org_id, site_id, timestamps,
  soft delete), transactions and a partial unique index.

Both are swappable behind the same three methods.
"""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class ExclusionStore(Protocol):
    def add(self, item_id: str, company_id: str, *, created_by: str = "system") -> None: ...

    def remove(self, item_id: str, company_id: str) -> None: ...

    def for_item(self, item_id: str) -> set[str]: ...


class ManualExclusionStore:
    """JSON-backed store for local runs: locked, atomic, reloadable."""

    def __init__(self, path: Path | str | None = None):
        self._path = Path(path) if path else None
        self._by_item: dict[str, set[str]] = {}
        if self._path and self._path.exists():
            self._by_item = self._read()

    def add(self, item_id: str, company_id: str, *, created_by: str = "system") -> None:
        with self._locked():
            self._by_item.setdefault(item_id, set()).add(company_id)
            self._flush()

    def remove(self, item_id: str, company_id: str) -> None:
        with self._locked():
            if company_id in self._by_item.get(item_id, set()):
                self._by_item[item_id].discard(company_id)
                self._flush()

    def for_item(self, item_id: str) -> set[str]:
        if self._path and self._path.exists():
            self._by_item = self._read()
        return set(self._by_item.get(item_id, set()))

    def as_dict(self) -> dict[str, list[str]]:
        return {item: sorted(companies) for item, companies in self._by_item.items()}

    def _read(self) -> dict[str, set[str]]:
        assert self._path is not None
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            # Dropping the file would silently put removed companies back in the list,
            # so a corrupt store is an error the operator must see.
            raise RuntimeError(f"unreadable exclusion store {self._path}: {exc}") from exc
        return {item: set(companies) for item, companies in raw.items()}

    @contextmanager
    def _locked(self) -> Iterator[None]:
        """Exclusive lock for read-modify-write, so two writers cannot lose a removal."""
        if not self._path:
            yield
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = self._path.with_name(self._path.name + ".lock")
        with lock_path.open("a+", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                # Re-read inside the lock: another process may have written meanwhile.
                if self._path.exists():
                    self._by_item = self._read()
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    def _flush(self) -> None:
        if not self._path:
            return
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
