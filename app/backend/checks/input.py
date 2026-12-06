"""Checks op de inkomende body, vóórdat er iets met de database gebeurt."""

import re
from collections.abc import Mapping
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.backend.checks.exceptions import InvalidInput

T = TypeVar("T", bound=BaseModel)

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


def validate_schema(schema: type[T], data: Any) -> T:
    """CHK-04 voor aanroepers zonder HTTP (CLI, seed, tests): dict -> DTO.

    De regels zelf (types, verplicht, onbekend, niet leeg, CHK-09) staan in de
    DTO-basisklassen in ``app.backend.checks.dto``. Via HTTP doet FastAPI deze stap.
    """
    if isinstance(data, schema):
        return data
    if not isinstance(data, Mapping):
        raise InvalidInput("CHK-04", "Body must be a JSON object")
    try:
        return schema.model_validate(dict(data))
    except ValidationError as e:
        raise InvalidInput("CHK-04", "Invalid input", validation_errors(e)) from e


def validation_errors(error: ValidationError) -> list[dict[str, Any]]:
    """Pydantic-fouten in een vorm die als JSON terug kan."""
    return error.errors(include_url=False, include_context=False, include_input=False)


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
