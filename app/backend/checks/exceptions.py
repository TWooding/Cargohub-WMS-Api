"""Eén exception-klasse per soort fout, elk met een vaste HTTP-statuscode."""

from typing import Any


class CheckError(Exception):
    """Basis voor alle check-fouten; de exception handler vertaalt ``status_code``."""

    status_code = 400

    def __init__(self, check_id: str, message: str, errors: list[Any] | None = None):
        super().__init__(message)
        self.check_id = check_id
        self.message = message
        self.errors = errors or []


class NotFound(CheckError):
    status_code = 404


class ReferenceNotFound(CheckError):
    status_code = 422


class Conflict(CheckError):
    status_code = 409


class InvalidInput(CheckError):
    status_code = 422


class InvalidTransition(CheckError):
    status_code = 409


class InsufficientStock(CheckError):
    status_code = 409
