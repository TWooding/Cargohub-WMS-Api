"""Vertaalt check-exceptions naar HTTP-responses (404, 409, 422)."""

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.backend.checks import CheckError, InvalidInput

V1_PREFIX = "/api/v1"


def check_error_body(exc: CheckError) -> dict:
    body = {"detail": exc.message, "check": exc.check_id}
    if exc.errors:
        body["errors"] = exc.errors
    return body


def v1_check_error_body(exc: CheckError) -> dict:
    """Body voor v1-routes. Het v1-gedrag volgt het besluit uit SCRUM-97;
    tot die tijd houdt v1 de standaard FastAPI-vorm ``{"detail": ...}`` aan."""
    return {"detail": exc.message}


def _is_v1(request: Request) -> bool:
    return request.url.path.startswith(V1_PREFIX)


async def check_error_handler(request: Request, exc: CheckError) -> JSONResponse:
    body = v1_check_error_body(exc) if _is_v1(request) else check_error_body(exc)
    return JSONResponse(status_code=exc.status_code, content=jsonable_encoder(body))


async def request_validation_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """FastAPI valideert de input-DTO (CHK-04/09) al bij binnenkomst; geef die fout
    dezelfde vorm als een ``InvalidInput`` uit de flow. v1 houdt het FastAPI-formaat."""
    if _is_v1(request):
        return await request_validation_exception_handler(request, exc)
    errors = [
        {k: v for k, v in e.items() if k in ("type", "loc", "msg")}
        for e in exc.errors()
    ]
    return await check_error_handler(
        request, InvalidInput("CHK-04", "Invalid input", errors)
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(CheckError, check_error_handler)
    app.add_exception_handler(RequestValidationError, request_validation_handler)
