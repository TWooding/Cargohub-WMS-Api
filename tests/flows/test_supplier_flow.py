import pytest

from app.backend.checks import CheckError, Conflict, InvalidInput, NotFound
from app.backend.flows.supplier_flow import SupplierFlow
from app.backend.models import Item, ItemRead, Supplier
from tests.fakes import FakeRepository, FakeUnitOfWork

DATA = {
    "code": "SUP-0001",
    "name": "FrieslandCampina Nederland B.V.",
    "address": "Jaydreef 711",
    "city": "Amersfoort",
    "zip_code": "9322HU",
    "province": "Utrecht",
    "country": "Netherlands",
    "contact_name": "Joelle Huijbrechts",
    "contact_phone": "+31459-606339",
    "reference": "Campina",
}


def _item(code: str, supplier_id: int) -> Item:
    return Item(
        item_line_id=1,
        item_group_id=1,
        item_type_id=1,
        supplier_id=supplier_id,
        item_code=code,
        description="Doos",
        barcode="123",
        model_number="M1",
        commodity_code="C1",
        unit_weight=1.5,
        case_size=1,
        order_multiple=1,
        packaging_type="box",
        supplier_sku="S1",
    )


@pytest.fixture
def uow():
    return FakeUnitOfWork(
        {
            Supplier: FakeRepository(
                [
                    Supplier(**DATA),
                    Supplier(
                        **{
                            **DATA,
                            "code": "SUP-0002",
                            "name": "Coca-Cola",
                            "city": "Rotterdam",
                        }
                    ),
                ]
            ),
            Item: FakeRepository(
                [
                    _item("ITM-000001", supplier_id=2),
                    _item("ITM-000002", supplier_id=2),
                ]
            ),
        }
    )


@pytest.fixture
def flow(uow):
    return SupplierFlow(uow)


def _codes(uow):
    return [s.code for s in uow.repo(Supplier).list()]


def _fails(exc, check_id, status, fn, *args):
    with pytest.raises(exc) as info:
        fn(*args)
    assert isinstance(info.value, CheckError)
    assert (info.value.check_id, info.value.status_code) == (check_id, status)
    return info.value


# ---- happy path -------------------------------------------------------------


def test_list(flow):
    assert [s.code for s in flow.list()] == ["SUP-0001", "SUP-0002"]
    assert [s.code for s in flow.list(offset=1, limit=1)] == ["SUP-0002"]


def test_get(flow):
    assert flow.get(2).city == "Rotterdam"


def test_create(flow, uow):
    record = flow.create({**DATA, "code": "SUP-0003"})
    assert (record.id, record.code) == (3, "SUP-0003")
    assert uow.commits == 1


def test_update(flow, uow):
    record = flow.update(1, {"city": "Utrecht", "contact_phone": "030-1234567"})
    assert (record.city, record.code) == ("Utrecht", "SUP-0001")
    assert uow.commits == 1


def test_update_keeps_own_code(flow):
    assert flow.update(1, {"code": "SUP-0001", "name": "Renamed"}).name == "Renamed"


def test_delete(flow, uow):
    flow.delete(1)
    assert _codes(uow) == ["SUP-0002"]
    assert uow.commits == 1


def test_items(flow):
    items = flow.items(2)
    assert all(isinstance(i, ItemRead) for i in items)
    assert [i.item_code for i in items] == ["ITM-000001", "ITM-000002"]
    assert [i.item_code for i in flow.items(2, offset=1, limit=1)] == ["ITM-000002"]
    assert flow.items(1) == []


# ---- CHK-09 beschermde velden -----------------------------------------------


def test_create_ignores_protected_fields(flow, uow):
    record = flow.create({**DATA, "code": "SUP-0003", "id": 1, "created_at": "x"})
    assert record.id == 3
    assert uow.repo(Supplier).get(1).code == "SUP-0001"


def test_update_ignores_protected_fields(flow, uow):
    flow.update(1, {"id": 2, "updated_at": "x", "city": "Delft"})
    assert uow.repo(Supplier).get(1).city == "Delft"
    assert uow.repo(Supplier).get(2).city == "Rotterdam"


# ---- CHK-04 schema ----------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        {k: v for k, v in DATA.items() if k != "city"},  # verplicht veld ontbreekt
        {k: v for k, v in DATA.items() if k != "contact_phone"},  # telefoon ontbreekt
        {**DATA, "code": "SUP-0003", "colour": "red"},  # onbekend veld
        {**DATA, "code": "SUP-0003", "name": "  "},  # leeg
        {**DATA, "code": "SUP-0003", "city": 12},  # verkeerd type
    ],
)
def test_create_invalid_schema(flow, uow, data):
    _fails(InvalidInput, "CHK-04", 422, flow.create, data)
    assert _codes(uow) == ["SUP-0001", "SUP-0002"]
    assert uow.rollbacks == 1


@pytest.mark.parametrize("data", [{"city": None}, {"colour": "red"}, {"name": ""}])
def test_update_invalid_schema(flow, uow, data):
    _fails(InvalidInput, "CHK-04", 422, flow.update, 1, data)
    assert uow.repo(Supplier).get(1).city == "Amersfoort"


# ---- CHK-03 code uniek ------------------------------------------------------


def test_create_duplicate_code(flow, uow):
    _fails(Conflict, "CHK-03", 409, flow.create, DATA)
    assert len(_codes(uow)) == 2
    assert uow.rollbacks == 1


def test_update_to_code_of_other_supplier(flow, uow):
    _fails(Conflict, "CHK-03", 409, flow.update, 1, {"code": "SUP-0002"})
    assert _codes(uow) == ["SUP-0001", "SUP-0002"]


# ---- CHK-11 contactgegevens -------------------------------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("zip_code", "12345"),
        ("contact_phone", "bel me"),
    ],
)
def test_create_invalid_contact(flow, uow, field, value):
    _fails(
        InvalidInput,
        "CHK-11",
        422,
        flow.create,
        {**DATA, "code": "SUP-0003", field: value},
    )
    assert len(_codes(uow)) == 2


@pytest.mark.parametrize(
    "field,value",
    [
        ("zip_code", "AB 1234"),
        ("contact_phone", "123"),
    ],
)
def test_update_invalid_contact(flow, uow, field, value):
    _fails(InvalidInput, "CHK-11", 422, flow.update, 1, {field: value})
    assert getattr(uow.repo(Supplier).get(1), field) == DATA[field]


# ---- CHK-01 bestaat ---------------------------------------------------------


@pytest.mark.parametrize("action", ["get", "update", "delete", "items"])
def test_unknown_id(flow, action):
    args = (99, {"city": "x"}) if action == "update" else (99,)
    error = _fails(NotFound, "CHK-01", 404, getattr(flow, action), *args)
    assert error.message == "Supplier not found"


# ---- CHK-08 geen items ------------------------------------------------------


def test_delete_with_items(flow, uow):
    error = _fails(Conflict, "CHK-08", 409, flow.delete, 2)
    assert error.message == "Still referenced by 2 items"
    assert _codes(uow) == ["SUP-0001", "SUP-0002"]
    assert uow.rollbacks == 1
