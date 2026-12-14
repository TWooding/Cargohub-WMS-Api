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


@pytest.fixture
def validation_client():
    from app.backend.checks import InputDTO

    class Body(InputDTO):
        name: str

    app = FastAPI()
    register_error_handlers(app)

    @app.post("/api/v2/things")
    @app.post("/api/v1/things")
    def create(body: Body):
        return body

    return TestClient(app)


def test_request_validation_becomes_chk04(validation_client):
    response = validation_client.post("/api/v2/things", json={"name": "x", "z": 1})
    assert response.status_code == 422
    assert response.json() == {
        "detail": "Invalid input",
        "check": "CHK-04",
        "errors": [
            {
                "type": "extra_forbidden",
                "loc": ["body", "z"],
                "msg": "Extra inputs are not permitted",
            }
        ],
    }


def test_request_validation_v1_keeps_fastapi_format(validation_client):
    response = validation_client.post("/api/v1/things", json={})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "name"]


def test_protected_fields_ignored_at_request(validation_client):
    response = validation_client.post("/api/v2/things", json={"id": 1, "name": "x"})
    assert response.json() == {"name": "x"}
