"""In-memory test doubles voor de repository-laag."""

import copy
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any


class FakeRepository:
    """Gedraagt zich als ``SqlRepository``, maar houdt records in een dict."""

    def __init__(self, records: list[Any] | None = None):
        self.records: dict[Any, Any] = {}
        self._next_id = 1
        for record in records or []:
            self.add(record)

    @staticmethod
    def _matches(record: Any, filters: Mapping[str, Any]) -> bool:
        return all(getattr(record, k) == v for k, v in filters.items())

    def get(self, record_id: int) -> Any | None:
        return self.records.get(record_id)

    def list(self, offset: int = 0, limit: int = 100, **filters: Any) -> list[Any]:
        rows = [r for _, r in sorted(self.records.items()) if self._matches(r, filters)]
        return rows[offset : offset + limit]

    def find_one(self, **filters: Any) -> Any | None:
        return next(
            (r for r in self.records.values() if self._matches(r, filters)), None
        )

    def count(self, **filters: Any) -> int:
        return sum(1 for r in self.records.values() if self._matches(r, filters))

    def add(self, record: Any) -> Any:
        if hasattr(record, "id"):
            if record.id is None:
                record.id = self._next_id
            self._next_id = max(self._next_id, record.id + 1)
            key: Any = record.id
        else:
            key = self._next_id
            self._next_id += 1
        # Zoals de database: server_default/onupdate voor de tijdstempels.
        now = datetime.now(UTC)
        if hasattr(record, "created_at") and record.created_at is None:
            record.created_at = now
        if hasattr(record, "updated_at"):
            record.updated_at = now
        self.records[key] = record
        return record

    def update(self, record: Any, data: Mapping[str, Any]) -> Any:
        for field, value in data.items():
            setattr(record, field, value)
        return self.add(record)

    def delete(self, record: Any) -> None:
        if hasattr(record, "id"):
            self.records.pop(record.id, None)
        else:
            for key, existing in list(self.records.items()):
                if existing is record:
                    self.records.pop(key, None)
                    break

    def snapshot(self) -> tuple[dict[int, Any], int]:
        return copy.deepcopy(self.records), self._next_id

    def restore(self, state: tuple[dict[int, Any], int]) -> None:
        self.records, self._next_id = copy.deepcopy(state[0]), state[1]


class FakeUnitOfWork:
    """Unit of work over ``FakeRepository``'s; ``rollback`` zet de laatste commit terug."""

    def __init__(self, repos: dict[type, FakeRepository] | None = None):
        self.repos: dict[type, FakeRepository] = dict(repos or {})
        self.commits = 0
        self.rollbacks = 0
        self._mark()

    def _mark(self) -> None:
        self._state = {model: repo.snapshot() for model, repo in self.repos.items()}

    def repo(self, model: type) -> FakeRepository:
        if model not in self.repos:
            self.repos[model] = FakeRepository()
            self._state[model] = self.repos[model].snapshot()
        return self.repos[model]

    def commit(self) -> None:
        self.commits += 1
        self._mark()

    def rollback(self) -> None:
        self.rollbacks += 1
        for model, repo in self.repos.items():
            repo.restore(self._state[model])
