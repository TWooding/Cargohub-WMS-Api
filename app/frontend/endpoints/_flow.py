"""Hulpjes voor endpoints die alleen een flow aanroepen."""

from typing import Any

from pydantic import BaseModel


def body_schema(schema: type[BaseModel]) -> dict[str, Any]:
    """``openapi_extra`` voor een ruwe dict-body: de flow valideert (CHK-09, CHK-04),
    de docs tonen toch het juiste schema."""
    return {
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": schema.model_json_schema()}},
        }
    }
