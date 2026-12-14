"""Vertaalt check-exceptions naar HTTP-responses (404, 409, 422)."""

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.backend.checks import CheckError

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


async def check_error_handler(request: Request, exc: CheckError) -> JSONResponse:
    is_v1 = request.url.path.startswith(V1_PREFIX)
    body = v1_check_error_body(exc) if is_v1 else check_error_body(exc)
    return JSONResponse(status_code=exc.status_code, content=jsonable_encoder(body))


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(CheckError, check_error_handler)
