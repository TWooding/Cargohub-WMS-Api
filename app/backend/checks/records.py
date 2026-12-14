"""Checks die de opgeslagen data raadplegen via een repository."""

from typing import Any

from app.backend.checks.exceptions import Conflict, NotFound, ReferenceNotFound
from app.backend.repositories import Repository


def record_exists(
    repo: Repository, record_id: int | None = None, label: str = "Record", **key: Any
) -> Any:
    """CHK-01: record bestaat op id of op een samengestelde sleutel (``**key``)."""
    record = repo.find_one(**key) if key else repo.get(record_id)
    if record is None:
        raise NotFound("CHK-01", f"{label} not found")
    return record


def reference_exists(repo: Repository, record_id: int | None, field: str) -> Any:
    """CHK-02: verwijzing (foreign key) bestaat. Een lege optionele verwijzing is goed."""
    if record_id is None:
        return None
    record = repo.get(record_id)
    if record is None:
        raise ReferenceNotFound(
            "CHK-02", f"{field} {record_id} does not exist", [{"loc": [field]}]
        )
    return record


def unique(
    repo: Repository,
    field: str,
    value: Any,
    exclude_id: int | None = None,
    **scope: Any,
) -> None:
    """CHK-03: ``field`` is uniek (binnen ``scope``); bij update het eigen record uitsluiten."""
    existing = repo.find_one(**{field: value}, **scope)
    if existing is not None and existing.id != exclude_id:
        raise Conflict("CHK-03", f"{field} '{value}' already exists")


def no_dependents(
    repo: Repository, field: str, record_id: int, label: str = "records"
) -> None:
    """CHK-08: er hangen geen afhankelijke records meer aan dit record."""
    count = repo.count(**{field: record_id})
    if count:
        raise Conflict("CHK-08", f"Still referenced by {count} {label}")


def nothing_left(value: int, field: str) -> None:
    """CHK-08 (variant op een aantal): het record mag pas weg als ``field`` 0 is,
    bv. een voorraadregel met ``quantity_on_hand > 0``."""
    if value > 0:
        raise Conflict("CHK-08", f"Cannot delete while {field} is {value}")
