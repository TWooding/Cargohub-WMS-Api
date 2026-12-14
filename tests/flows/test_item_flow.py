import pytest

from app.backend.checks import (
    CheckError,
    Conflict,
    InvalidInput,
    NotFound,
    ReferenceNotFound,
)
from app.backend.flows.item_flow import ItemFlow
from app.backend.models import (
    Inventory,
    InventoryRead,
    Item,
    ItemGroup,
    ItemLine,
    ItemType,
    Supplier,
)
from tests.fakes import FakeRepository, FakeUnitOfWork

DATA = {
    "item_line_id": 1,
    "item_group_id": 1,
    "item_type_id": 1,
    "supplier_id": 1,
    "item_code": "ITM-000001",
    "description": "Jumbo Summer Sprinkles IJsjes",
    "barcode": "4313291212776",
    "model_number": "VS-10414",
    "commodity_code": "6268604",
    "unit_weight": 0.336,
    "min_purchase_quantity": 24,
    "case_size": 6,
    "order_multiple": 1,
    "packaging_type": "Case",
    "supplier_sku": "SKU-9642297",
}


def _supplier(code: str = "SUP-0001") -> Supplier:
    return Supplier(
        code=code,
        name="Campina",
        address="Jaydreef 711",
        city="Amersfoort",
        zip_code="9322HU",
        province="Utrecht",
        country="Netherlands",
        contact_name="Joelle",
        contact_phone="+31459-606339",
        reference="Campina",
    )


@pytest.fixture
def uow():
    return FakeUnitOfWork(
        {
            ItemLine: FakeRepository([ItemLine(name="Zuivel", description="d")]),
            ItemGroup: FakeRepository([ItemGroup(name="Vers", description="d")]),
            ItemType: FakeRepository([ItemType(name="Single", description="d")]),
            Supplier: FakeRepository([_supplier()]),
            Item: FakeRepository(
                [
                    Item(**DATA),
                    Item(**{**DATA, "item_code": "ITM-000002", "description": "Soep"}),
                ]
            ),
            Inventory: FakeRepository(
                [
                    Inventory(
                        item_id=1,
                        location_id=10,
                        quantity_on_hand=100,
                        quantity_expected=25,
                        quantity_ordered=10,
                        quantity_allocated=30,
                    ),
                    Inventory(
                        item_id=1,
                        location_id=20,
                        quantity_on_hand=50,
                        quantity_expected=15,
                        quantity_ordered=5,
                        quantity_allocated=10,
                    ),
                    Inventory(
                        item_id=2,
                        location_id=10,
                        quantity_on_hand=999,
                        quantity_expected=999,
                        quantity_ordered=999,
                        quantity_allocated=999,
                    ),
                ]
            ),
        }
    )


@pytest.fixture
def flow(uow):
    return ItemFlow(uow)


def _codes(uow):
    return [i.item_code for i in uow.repo(Item).list()]


def _fails(exc, check_id, status, fn, *args):
    with pytest.raises(exc) as info:
        fn(*args)
    assert isinstance(info.value, CheckError)
    assert (info.value.check_id, info.value.status_code) == (check_id, status)
    return info.value


# ---- happy path -------------------------------------------------------------


def test_list_and_get(flow):
    assert [i.item_code for i in flow.list()] == ["ITM-000001", "ITM-000002"]
    assert [i.item_code for i in flow.list(offset=1, limit=1)] == ["ITM-000002"]
    assert flow.get(2).description == "Soep"


def test_create(flow, uow):
    record = flow.create({**DATA, "item_code": "ITM-000003"})
    assert (record.id, record.item_code, record.is_active) == (3, "ITM-000003", True)
    assert uow.commits == 1


def test_update(flow, uow):
    record = flow.update(1, {"description": "Nieuw", "unit_weight": 2.5})
    assert (record.description, record.unit_weight, record.item_code) == (
        "Nieuw",
        2.5,
        "ITM-000001",
    )
    assert uow.commits == 1


def test_update_keeps_own_code(flow):
    assert (
        flow.update(1, {"item_code": "ITM-000001", "description": "x"}).description
        == "x"
    )


def test_delete_soft_deletes(flow, uow):
    assert flow.delete(1) is None
    record = uow.repo(Item).get(1)
    assert record is not None
    assert record.is_active is False
    assert uow.repo(Item).get(2).is_active is True
    assert uow.commits == 1


def test_inventory(flow):
    rows = flow.inventory(1)
    assert all(isinstance(r, InventoryRead) for r in rows)
    assert [r.location_id for r in rows] == [10, 20]
    assert [r.location_id for r in flow.inventory(1, offset=1, limit=1)] == [20]


def test_inventory_totals(flow):
    totals = flow.inventory_totals(1)
    assert totals.total_expected == 40
    assert totals.total_ordered == 15
    assert totals.total_allocated == 40
    assert totals.total_available == 110  # (100 - 30) + (50 - 10)


def test_inventory_totals_empty(flow, uow):
    created = flow.create({**DATA, "item_code": "ITM-000003"})
    totals = flow.inventory_totals(created.id)
    assert totals.model_dump() == {
        "total_expected": 0,
        "total_ordered": 0,
        "total_allocated": 0,
        "total_available": 0,
    }


def test_inventory_totals_aggregates_over_100_locations(flow, uow):
    created = flow.create({**DATA, "item_code": "ITM-000003"})
    inv_repo = uow.repo(Inventory)
    for loc_id in range(1, 106):
        inv_repo.add(
            Inventory(
                item_id=created.id,
                location_id=loc_id,
                quantity_on_hand=3,
                quantity_expected=2,
                quantity_ordered=1,
                quantity_allocated=1,
            )
        )
    totals = flow.inventory_totals(created.id)
    assert totals.total_expected == 210
    assert totals.total_ordered == 105
    assert totals.total_allocated == 105
    assert totals.total_available == 210


# ---- CHK-09 beschermde velden -----------------------------------------------


def test_create_ignores_protected_fields(flow, uow):
    record = flow.create(
        {**DATA, "item_code": "ITM-000003", "id": 1, "created_at": "x"}
    )
    assert record.id == 3
    assert uow.repo(Item).get(1).item_code == "ITM-000001"


def test_update_ignores_protected_fields(flow, uow):
    flow.update(1, {"id": 2, "updated_at": "x", "description": "Changed"})
    assert uow.repo(Item).get(1).description == "Changed"
    assert uow.repo(Item).get(2).description == "Soep"


# ---- CHK-04 schema ----------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        {k: v for k, v in DATA.items() if k != "description"},
        {k: v for k, v in DATA.items() if k != "min_purchase_quantity"},
        {**DATA, "item_code": "ITM-000003", "colour": "red"},
        {**DATA, "item_code": "ITM-000003", "description": "  "},
        {**DATA, "item_code": "ITM-000003", "case_size": "zes"},
    ],
)
def test_create_invalid_schema(flow, uow, data):
    _fails(InvalidInput, "CHK-04", 422, flow.create, data)
    assert _codes(uow) == ["ITM-000001", "ITM-000002"]
    assert uow.rollbacks == 1


@pytest.mark.parametrize(
    "data", [{"description": None}, {"colour": "red"}, {"barcode": ""}]
)
def test_update_invalid_schema(flow, uow, data):
    _fails(InvalidInput, "CHK-04", 422, flow.update, 1, data)
    assert uow.repo(Item).get(1).description == DATA["description"]


# ---- CHK-03 item_code uniek -------------------------------------------------


def test_create_duplicate_code(flow, uow):
    _fails(Conflict, "CHK-03", 409, flow.create, DATA)
    assert len(_codes(uow)) == 2
    assert uow.rollbacks == 1


def test_update_to_code_of_other_item(flow, uow):
    _fails(Conflict, "CHK-03", 409, flow.update, 1, {"item_code": "ITM-000002"})
    assert _codes(uow) == ["ITM-000001", "ITM-000002"]


# ---- CHK-02 foreign keys bestaan --------------------------------------------


@pytest.mark.parametrize(
    "field", ["item_line_id", "item_group_id", "item_type_id", "supplier_id"]
)
def test_create_unknown_reference(flow, uow, field):
    _fails(
        ReferenceNotFound,
        "CHK-02",
        422,
        flow.create,
        {**DATA, "item_code": "ITM-000003", field: 999},
    )
    assert len(_codes(uow)) == 2
    assert uow.rollbacks == 1


@pytest.mark.parametrize(
    "field", ["item_line_id", "item_group_id", "item_type_id", "supplier_id"]
)
def test_update_unknown_reference(flow, uow, field):
    _fails(ReferenceNotFound, "CHK-02", 422, flow.update, 1, {field: 999})
    assert getattr(uow.repo(Item).get(1), field) == 1
    assert uow.rollbacks == 1


# ---- CHK-05 getalgrenzen ----------------------------------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("unit_weight", 0),
        ("unit_weight", -1.5),
        ("case_size", 0),
        ("min_purchase_quantity", 0),
        ("order_multiple", 0),
    ],
)
def test_create_invalid_bounds(flow, uow, field, value):
    _fails(
        InvalidInput,
        "CHK-05",
        422,
        flow.create,
        {**DATA, "item_code": "ITM-000003", field: value},
    )
    assert len(_codes(uow)) == 2
    assert uow.rollbacks == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("unit_weight", 0),
        ("case_size", 0),
        ("min_purchase_quantity", -5),
        ("order_multiple", 0),
    ],
)
def test_update_invalid_bounds(flow, uow, field, value):
    _fails(InvalidInput, "CHK-05", 422, flow.update, 1, {field: value})
    assert getattr(uow.repo(Item).get(1), field) == DATA[field]
    assert uow.rollbacks == 1


# ---- CHK-01 bestaat ---------------------------------------------------------


@pytest.mark.parametrize(
    "action", ["get", "update", "delete", "inventory", "inventory_totals"]
)
def test_unknown_id(flow, action):
    args = (99, {"description": "x"}) if action == "update" else (99,)
    error = _fails(NotFound, "CHK-01", 404, getattr(flow, action), *args)
    assert error.message == "Item not found"


def test_delete_failure_in_after_write_rolls_back(uow):
    class FailingDeleteFlow(ItemFlow):
        def after_write(self, action, record):
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        FailingDeleteFlow(uow).delete(1)
    assert uow.repo(Item).get(1).is_active is True
    assert uow.rollbacks == 1
