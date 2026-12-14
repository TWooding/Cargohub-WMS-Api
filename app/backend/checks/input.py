"""Checks op de inkomende body, vóórdat er iets met de database gebeurt."""

import re
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ValidationError

from app.backend.checks.exceptions import InvalidInput

PROTECTED_FIELDS = frozenset({"id", "created_at", "updated_at"})

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ZIP_CODE_RE = re.compile(r"^\d{4} ?[A-Za-z]{2}$")  # NL-postcode: 1234 AB / 1234AB
PHONE_RE = re.compile(r"^\+?[\d\s()\-]+$")
PHONE_DIGITS = range(9, 16)


def strip_protected(
    data: Mapping[str, Any], protected: frozenset[str] = PROTECTED_FIELDS
) -> dict[str, Any]:
    """CHK-09: beschermde velden uit de body negeren; het systeem zet ze zelf."""
    return {k: v for k, v in data.items() if k not in protected}


def validate_schema(
    schema: type[BaseModel], data: Any, *, partial: bool = False
) -> dict[str, Any]:
    """CHK-04: verplichte velden, types, enum-waarden en onbekende velden.

    ``partial=True`` (update): alleen meegestuurde velden, maar geen ervan mag leeg zijn.
    Geeft de gevalideerde velden terug als dict.
    """
    if not isinstance(data, Mapping):
        raise InvalidInput("CHK-04", "Body must be a JSON object")
    unknown = sorted(set(data) - set(schema.model_fields))
    if unknown:
        raise InvalidInput(
            "CHK-04",
            f"Unknown fields: {', '.join(unknown)}",
            [{"loc": [f], "msg": "unknown field"} for f in unknown],
        )
    try:
        model = schema.model_validate(dict(data))
    except ValidationError as e:
        raise InvalidInput(
            "CHK-04",
            "Invalid input",
            e.errors(include_url=False, include_context=False, include_input=False),
        ) from e
    values = model.model_dump(exclude_unset=partial)
    required = {k for k, f in schema.model_fields.items() if f.is_required()}
    empty = sorted(
        k
        for k, v in values.items()
        if (partial or k in required)
        and (v is None or (isinstance(v, str) and not v.strip()))
    )
    if empty:
        raise InvalidInput(
            "CHK-04",
            f"Fields may not be empty: {', '.join(empty)}",
            [{"loc": [f], "msg": "may not be empty"} for f in empty],
        )
    return values


def contact_format(
    *, email: str | None = None, zip_code: str | None = None, phone: str | None = None
) -> None:
    """CHK-11: formaat van e-mail, postcode en telefoon. ``None`` = niet meegestuurd."""
    errors = []
    if email is not None and not EMAIL_RE.match(email):
        errors.append({"loc": ["email"], "msg": "invalid e-mail address"})
    if zip_code is not None and not ZIP_CODE_RE.match(zip_code.strip()):
        errors.append({"loc": ["zip_code"], "msg": "invalid zip code"})
    if phone is not None and not (
        PHONE_RE.match(phone) and sum(c.isdigit() for c in phone) in PHONE_DIGITS
    ):
        errors.append({"loc": ["phone"], "msg": "invalid phone number"})
    if errors:
        fields = ", ".join(e["loc"][0] for e in errors)
        raise InvalidInput("CHK-11", f"Invalid contact details: {fields}", errors)
