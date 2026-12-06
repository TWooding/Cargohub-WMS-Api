"""Repository-contract: de enige plek waar flows en checks data lezen of schrijven."""

from collections.abc import Mapping
from typing import Any, Protocol, TypeVar

T = TypeVar("T")


class Repository(Protocol[T]):
    """Opslag van één model. Implementaties committen nooit zelf; dat doet de unit of work."""

    def get(self, record_id: int) -> T | None: ...

    def list(self, offset: int = 0, limit: int = 100, **filters: Any) -> list[T]: ...

    def find_one(self, **filters: Any) -> T | None: ...

    def count(self, **filters: Any) -> int: ...

    def add(self, record: T) -> T: ...

    def update(self, record: T, data: Mapping[str, Any]) -> T: ...

    def delete(self, record: T) -> None: ...
