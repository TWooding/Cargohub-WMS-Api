"""Bedrijfsregels die alleen naar waarden kijken, zonder database."""

from collections.abc import Iterable, Mapping
from typing import Any

from app.backend.checks.exceptions import (
    InsufficientStock,
    InvalidInput,
    InvalidTransition,
)


def number_bounds(
    value: float | None,
    field: str,
    *,
    gt: float | None = None,
    ge: float | None = None,
) -> None:
    """CHK-05: getalgrenzen (> gt en/of >= ge). ``None`` = niet meegestuurd."""
    if value is None:
        return
    if gt is not None and not value > gt:
        raise InvalidInput("CHK-05", f"{field} must be greater than {gt}")
    if ge is not None and not value >= ge:
        raise InvalidInput("CHK-05", f"{field} must be at least {ge}")


def _value(line: Any, key: str) -> Any:
    return line[key] if isinstance(line, Mapping) else getattr(line, key)


def no_duplicate_items(lines: Iterable[Any], key: str = "item_id") -> None:
    """CHK-06: elke ``key`` komt maar één keer voor in de regels."""
    seen, duplicates = set(), set()
    for line in lines:
        value = _value(line, key)
        (duplicates if value in seen else seen).add(value)
    if duplicates:
        listed = ", ".join(str(d) for d in sorted(duplicates, key=str))
        raise InvalidInput("CHK-06", f"Duplicate {key}: {listed}")


def transition_allowed(
    current: str,
    new: str,
    transitions: Mapping[str, Iterable[str]],
    field: str = "status",
) -> None:
    """CHK-07: generieke state machine; ``transitions`` is de config per model.

    Gelijk blijven is altijd toegestaan.
    """
    if current != new and new not in transitions.get(current, ()):
        raise InvalidTransition(
            "CHK-07", f"{field} cannot change from '{current}' to '{new}'"
        )


def sufficient_stock(on_hand: int, allocated: int, requested: int) -> None:
    """CHK-10: genoeg vrije voorraad (on_hand - allocated) voor ``requested``."""
    available = on_hand - allocated
    if requested > available:
        raise InsufficientStock(
            "CHK-10",
            f"Insufficient stock: requested {requested}, available {available}",
        )


def fields_differ(a: Any, b: Any, names: tuple[str, str]) -> None:
    """CHK-12: twee velden hebben een verschillende waarde."""
    if a == b:
        raise InvalidInput("CHK-12", f"{names[0]} and {names[1]} must differ")


def date_order(earlier: Any, later: Any, names: tuple[str, str]) -> None:
    """CHK-13: ``later`` ligt niet vóór ``earlier``. Ontbreekt er één, dan geen check."""
    if earlier is not None and later is not None and later < earlier:
        raise InvalidInput("CHK-13", f"{names[1]} may not be before {names[0]}")
