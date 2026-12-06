from types import SimpleNamespace

import pytest

from app.backend.checks import CheckError, Conflict, InvalidInput, NotFound
from app.backend.flows.category_flow import (
    CategoryFlow,
    ItemGroupFlow,
    ItemLineFlow,
    ItemTypeFlow,
)
from app.backend.models import Item, ItemGroup, ItemLine, ItemRead, ItemType
from tests.fakes import FakeRepository, FakeUnitOfWork

CATEGORIES = [
    pytest.param((ItemLineFlow, ItemLine, "item_line_id", "Item line"), id="item_line"),
    pytest.param(
        (ItemGroupFlow, ItemGroup, "item_group_id", "Item group"), id="item_group"
    ),
    pytest.param((ItemTypeFlow, ItemType, "item_type_id", "Item type"), id="item_type"),
]


def _item(code: str, fk_field: str, fk_value: int) -> Item:
    fields = {
        "item_line_id": 1,
        "item_group_id": 1,
        "item_type_id": 1,
        "supplier_id": 1,
        fk_field: fk_value,
    }
    return Item(
        **fields,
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


@pytest.fixture(params=CATEGORIES)
def case(request):
    flow_cls, model, fk_field, label = request.param
    uow = FakeUnitOfWork(
        {
            model: FakeRepository(
                [
                    model(name="First", description="desc 1"),
                    model(name="Second", description="desc 2"),
                ]
            ),
            Item: FakeRepository(
                [
                    _item("ITM-1", fk_field, 2),
                    _item("ITM-2", fk_field, 2),
                ]
            ),
        }
    )
    return SimpleNamespace(
        flow=flow_cls(uow),
        uow=uow,
        model=model,
        fk_field=fk_field,
        label=label,
    )


def _fails(exc, check_id, status, fn, *args):
    with pytest.raises(exc) as info:
        fn(*args)
    assert isinstance(info.value, CheckError)
    assert (info.value.check_id, info.value.status_code) == (check_id, status)
    return info.value


def test_subclasses_inherit_category_flow():
    assert issubclass(ItemLineFlow, CategoryFlow)
    assert issubclass(ItemGroupFlow, CategoryFlow)
    assert issubclass(ItemTypeFlow, CategoryFlow)


# ---- happy path -------------------------------------------------------------


def test_list_and_get(case):
    assert [r.name for r in case.flow.list()] == ["First", "Second"]
    assert [r.name for r in case.flow.list(offset=1, limit=1)] == ["Second"]
    assert case.flow.get(2).name == "Second"


def test_create(case):
    record = case.flow.create({"name": "Third", "description": "desc 3"})
    assert (record.id, record.name) == (3, "Third")
    assert case.uow.commits == 1


def test_update_keeps_own_name(case):
    record = case.flow.update(1, {"name": "First", "description": "updated"})
    assert (record.name, record.description) == ("First", "updated")
    assert case.uow.commits == 1


def test_update_without_name(case):
    record = case.flow.update(1, {"description": "updated"})
    assert (record.name, record.description) == ("First", "updated")


def test_delete(case):
    case.flow.delete(1)
    assert case.uow.repo(case.model).get(1) is None
    assert case.uow.commits == 1


def test_items(case):
    items = case.flow.items(2)
    assert all(isinstance(i, ItemRead) for i in items)
    assert [i.item_code for i in items] == ["ITM-1", "ITM-2"]
    assert [i.item_code for i in case.flow.items(2, offset=1, limit=1)] == ["ITM-2"]
    assert case.flow.items(1) == []


# ---- CHK-09 beschermde velden -----------------------------------------------


def test_create_ignores_protected_fields(case):
    record = case.flow.create(
        {"id": 1, "created_at": "x", "name": "Third", "description": "desc 3"}
    )
    assert record.id == 3
    assert case.uow.repo(case.model).get(1).name == "First"


def test_update_ignores_protected_fields(case):
    case.flow.update(1, {"id": 2, "updated_at": "x", "description": "changed"})
    assert case.uow.repo(case.model).get(1).description == "changed"
    assert case.uow.repo(case.model).get(2).description == "desc 2"


# ---- CHK-04 schema ----------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        {"name": "Third"},  # verplicht veld ontbreekt
        {"name": "Third", "description": "d", "extra": 1},  # onbekend veld
        {"name": "  ", "description": "d"},  # leeg
        {"name": 123, "description": "d"},  # verkeerd type
    ],
)
def test_create_invalid_schema(case, data):
    _fails(InvalidInput, "CHK-04", 422, case.flow.create, data)
    assert case.uow.repo(case.model).count() == 2
    assert case.uow.rollbacks == 1


@pytest.mark.parametrize("data", [{"name": None}, {"extra": 1}, {"description": ""}])
def test_update_invalid_schema(case, data):
    _fails(InvalidInput, "CHK-04", 422, case.flow.update, 1, data)
    assert case.uow.repo(case.model).get(1).name == "First"
    assert case.uow.rollbacks == 1


# ---- CHK-03 name uniek ------------------------------------------------------


def test_create_duplicate_name(case):
    _fails(
        Conflict, "CHK-03", 409, case.flow.create, {"name": "First", "description": "x"}
    )
    assert case.uow.repo(case.model).count() == 2
    assert case.uow.rollbacks == 1


def test_update_to_existing_name(case):
    _fails(Conflict, "CHK-03", 409, case.flow.update, 1, {"name": "Second"})
    assert case.uow.repo(case.model).get(1).name == "First"
    assert case.uow.rollbacks == 1


# ---- CHK-01 bestaat ---------------------------------------------------------


@pytest.mark.parametrize("action", ["get", "update", "delete", "items"])
def test_unknown_id(case, action):
    args = (99, {"name": "x"}) if action == "update" else (99,)
    error = _fails(NotFound, "CHK-01", 404, getattr(case.flow, action), *args)
    assert error.message == f"{case.label} not found"


# ---- CHK-08 geen items ------------------------------------------------------


def test_delete_with_items(case):
    error = _fails(Conflict, "CHK-08", 409, case.flow.delete, 2)
    assert error.message == "Still referenced by 2 items"
    assert case.uow.repo(case.model).get(2) is not None
    assert case.uow.rollbacks == 1
