"""Basisklassen voor input-DTO's: hier worden CHK-04 en CHK-09 afgedwongen.

Elke Create-DTO erft van ``InputDTO``, elke Update-DTO van ``UpdateDTO``. FastAPI
valideert de body daarmee al bij binnenkomst; buiten HTTP doet ``validate_schema``
hetzelfde.
"""

from typing import Any, ClassVar

from pydantic import ConfigDict, ValidationInfo, field_validator, model_validator
from pydantic_core import PydanticCustomError
from sqlmodel import SQLModel

from app.backend.checks.input import strip_protected


class InputDTO(SQLModel):
    """CHK-04: types, verplichte velden, enum-waarden, geen onbekende velden en
    geen lege verplichte velden. CHK-09: ``id``/``created_at``/``updated_at`` negeren."""

    model_config = ConfigDict(extra="forbid")

    partial: ClassVar[bool] = False

    @model_validator(mode="before")
    @classmethod
    def _ignore_protected(cls, data: Any) -> Any:
        return strip_protected(data) if isinstance(data, dict) else data

    @field_validator("*", mode="after")
    @classmethod
    def _not_empty(cls, value: Any, info: ValidationInfo) -> Any:
        required = cls.partial or cls.model_fields[info.field_name].is_required()
        if required and (
            value is None or (isinstance(value, str) and not value.strip())
        ):
            raise PydanticCustomError("empty", "may not be empty")
        return value

    def changes(self) -> dict[str, Any]:
        """Alleen de meegestuurde velden (voor een gedeeltelijke update)."""
        return self.model_dump(exclude_unset=True)


class UpdateDTO(InputDTO):
    """Alle velden optioneel, maar een meegestuurd veld mag niet leeg of ``null`` zijn."""

    partial: ClassVar[bool] = True
