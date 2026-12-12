import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.backend.checks import (
    Conflict,
    InsufficientStock,
    InvalidInput,
    InvalidTransition,
    NotFound,
    ReferenceNotFound,
)
from app.frontend.errors import register_error_handlers
from app.main import app as main_app

EXCEPTIONS = [
    (NotFound, 404),
    (ReferenceNotFound, 422),
    (Conflict, 409),
    (InvalidInput, 422),
    (InvalidTransition, 409),
    (InsufficientStock, 409),
]


@pytest.fixture
def make_client():
    def _make(exc):
        app = FastAPI()
        register_error_handlers(app)

        @app.get("/api/v2/boom")
        @app.get("/api/v1/boom")
        def boom():
            raise exc

        return TestClient(app)

    return _make


@pytest.mark.parametrize(("exc_cls", "status"), EXCEPTIONS)
def test_check_error_becomes_status(make_client, exc_cls, status):
    client = make_client(exc_cls("CHK-XX", "boom"))
    response = client.get("/api/v2/boom")
    assert response.status_code == status
    assert response.json() == {"detail": "boom", "check": "CHK-XX"}


def test_errors_are_included(make_client):
    exc = InvalidInput("CHK-04", "Invalid input", [{"loc": ("name",), "msg": "x"}])
    response = make_client(exc).get("/api/v2/boom")
    assert response.json()["errors"] == [{"loc": ["name"], "msg": "x"}]


@pytest.mark.parametrize(("exc_cls", "status"), EXCEPTIONS)
def test_v1_keeps_status_with_plain_detail(make_client, exc_cls, status):
    response = make_client(exc_cls("CHK-XX", "boom")).get("/api/v1/boom")
    assert response.status_code == status
    assert response.json() == {"detail": "boom"}


def test_registered_on_main_app():
    from app.backend.checks import CheckError

    assert CheckError in main_app.exception_handlers
