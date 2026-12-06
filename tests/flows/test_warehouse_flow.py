import pytest

from app.backend.checks import CheckError, Conflict, InvalidInput, NotFound
from app.backend.flows.warehouse_flow import WarehouseFlow
from app.backend.models import Location, Warehouse
from tests.fakes import FakeRepository, FakeUnitOfWork

DATA = {
    "code": "YQZZNL56",
    "name": "Heemskerk cargo hub",
    "address": "Karlijndreef 281",
    "city": "Heemskerk",
    "zip_code": "4002 AS",
    "province": "Friesland",
    "country": "NL",
    "contact_name": "Fem Keijzer",
    "contact_phone": "(078) 0013363",
    "contact_email": "blamore@example.net",
}


@pytest.fixture
def uow():
    return FakeUnitOfWork(
        {
            Warehouse: FakeRepository(
                [
                    Warehouse(**DATA),
                    Warehouse(**{**DATA, "code": "GIOMNL90", "city": "Amsterdam"}),
                ]
            ),
            Location: FakeRepository(
                [
                    Location(warehouse_id=2, code="A.1.0", name="Row: A"),
                    Location(warehouse_id=2, code="A.2.0", name="Row: A"),
                ]
            ),
        }
    )


@pytest.fixture
def flow(uow):
    return WarehouseFlow(uow)


def _codes(uow):
    return [w.code for w in uow.repo(Warehouse).list()]


def _fails(exc, check_id, status, fn, *args):
    with pytest.raises(exc) as info:
        fn(*args)
    assert isinstance(info.value, CheckError)
    assert (info.value.check_id, info.value.status_code) == (check_id, status)
    return info.value


# ---- happy path -------------------------------------------------------------


def test_list(flow):
    assert [w.code for w in flow.list()] == ["YQZZNL56", "GIOMNL90"]
    assert [w.code for w in flow.list(offset=1, limit=1)] == ["GIOMNL90"]


def test_get(flow):
    assert flow.get(2).city == "Amsterdam"


def test_create(flow, uow):
    record = flow.create({**DATA, "code": "NEWCODE1"})
    assert (record.id, record.code) == (3, "NEWCODE1")
    assert uow.commits == 1


def test_update(flow, uow):
    record = flow.update(1, {"city": "Rotterdam", "contact_phone": "010-1234567"})
    assert (record.city, record.code) == ("Rotterdam", "YQZZNL56")
    assert uow.commits == 1


def test_update_keeps_own_code(flow):
    assert flow.update(1, {"code": "YQZZNL56", "name": "x"}).name == "x"


def test_delete(flow, uow):
    flow.delete(1)
    assert _codes(uow) == ["GIOMNL90"]
    assert uow.commits == 1


def test_locations(flow):
    assert [loc.code for loc in flow.locations(2)] == ["A.1.0", "A.2.0"]
    assert [loc.code for loc in flow.locations(2, offset=1)] == ["A.2.0"]
    assert flow.locations(1) == []


# ---- CHK-09 beschermde velden -----------------------------------------------


def test_create_ignores_protected_fields(flow, uow):
    record = flow.create({**DATA, "code": "NEW", "id": 1, "created_at": "x"})
    assert record.id == 3
    assert uow.repo(Warehouse).get(1).code == "YQZZNL56"


def test_update_ignores_protected_fields(flow, uow):
    flow.update(1, {"id": 2, "updated_at": "x", "city": "Delft"})
    assert uow.repo(Warehouse).get(1).city == "Delft"
    assert uow.repo(Warehouse).get(2).city == "Amsterdam"


# ---- CHK-04 schema ----------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        {k: v for k, v in DATA.items() if k != "city"},  # verplicht veld ontbreekt
        {**DATA, "code": "NEW", "colour": "red"},  # onbekend veld
        {**DATA, "code": "NEW", "name": "  "},  # leeg
        {**DATA, "code": "NEW", "city": 12},  # verkeerd type
    ],
)
def test_create_invalid_schema(flow, uow, data):
    _fails(InvalidInput, "CHK-04", 422, flow.create, data)
    assert _codes(uow) == ["YQZZNL56", "GIOMNL90"]
    assert uow.rollbacks == 1


@pytest.mark.parametrize("data", [{"city": None}, {"colour": "red"}, {"name": ""}])
def test_update_invalid_schema(flow, uow, data):
    _fails(InvalidInput, "CHK-04", 422, flow.update, 1, data)
    assert uow.repo(Warehouse).get(1).city == "Heemskerk"


# ---- CHK-03 code uniek ------------------------------------------------------


def test_create_duplicate_code(flow, uow):
    _fails(Conflict, "CHK-03", 409, flow.create, DATA)
    assert len(_codes(uow)) == 2
    assert uow.rollbacks == 1


def test_update_to_code_of_other_warehouse(flow, uow):
    _fails(Conflict, "CHK-03", 409, flow.update, 1, {"code": "GIOMNL90"})
    assert _codes(uow) == ["YQZZNL56", "GIOMNL90"]


# ---- CHK-11 contactgegevens -------------------------------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("contact_email", "geen-mail"),
        ("zip_code", "12345"),
        ("contact_phone", "bel me"),
    ],
)
def test_create_invalid_contact(flow, uow, field, value):
    _fails(
        InvalidInput, "CHK-11", 422, flow.create, {**DATA, "code": "N", field: value}
    )
    assert len(_codes(uow)) == 2


@pytest.mark.parametrize(
    "field,value",
    [
        ("contact_email", "a@b"),
        ("zip_code", "AB 1234"),
        ("contact_phone", "123"),
    ],
)
def test_update_invalid_contact(flow, uow, field, value):
    _fails(InvalidInput, "CHK-11", 422, flow.update, 1, {field: value})
    assert getattr(uow.repo(Warehouse).get(1), field) == DATA[field]


# ---- CHK-01 bestaat ---------------------------------------------------------


@pytest.mark.parametrize("action", ["get", "update", "delete", "locations"])
def test_unknown_id(flow, action):
    args = (99, {"city": "x"}) if action == "update" else (99,)
    error = _fails(NotFound, "CHK-01", 404, getattr(flow, action), *args)
    assert error.message == "Warehouse not found"


# ---- CHK-08 geen locaties ---------------------------------------------------


def test_delete_with_locations(flow, uow):
    error = _fails(Conflict, "CHK-08", 409, flow.delete, 2)
    assert error.message == "Still referenced by 2 locations"
    assert _codes(uow) == ["YQZZNL56", "GIOMNL90"]
    assert uow.rollbacks == 1
