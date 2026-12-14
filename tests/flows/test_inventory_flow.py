from types import SimpleNamespace

import pytest

from app.backend.checks import Conflict, InvalidInput, NotFound, ReferenceNotFound
from app.backend.flows.inventory_flow import InventoryFlow
from app.backend.models import Inventory, Item, Location
from tests.fakes import FakeRepository, FakeUnitOfWork


def _row(item_id, location_id, on_hand, allocated=0):
    return Inventory(
        item_id=item_id,
        location_id=location_id,
        quantity_on_hand=on_hand,
        quantity_expected=0,
        quantity_ordered=0,
        quantity_allocated=allocated,
    )


@pytest.fixture
def uow():
    return FakeUnitOfWork(
        {
            Item: FakeRepository([SimpleNamespace(id=1), SimpleNamespace(id=2)]),
            Location: FakeRepository([SimpleNamespace(id=1), SimpleNamespace(id=2)]),
            Inventory: FakeRepository(
                [_row(1, 1, on_hand=10, allocated=4), _row(2, 1, on_hand=0)],
                key=("item_id", "location_id"),
            ),
        }
    )


@pytest.fixture
def flow(uow):
    return InventoryFlow(uow)


def body(**overrides):
    return {"item_id": 1, "location_id": 2, "quantity_on_hand": 5, **overrides}


# ---- create (upsert) -------------------------------------------------------


def test_upsert_creates_new_row(flow, uow):
    record, created = flow.upsert(body())
    assert created
    assert (record.quantity_on_hand, record.quantity_allocated) == (5, 0)
    assert uow.repo(Inventory).count() == 3
    assert uow.commits == 1


def test_upsert_updates_existing_row_and_keeps_unsent_fields(flow, uow):
    record, created = flow.upsert(body(location_id=1, quantity_on_hand=20))
    assert not created
    # quantity_allocated (van orders) is niet meegestuurd en blijft dus staan.
    assert (record.quantity_on_hand, record.quantity_allocated) == (20, 4)
    assert uow.repo(Inventory).count() == 2


def test_create_returns_record(flow):
    assert flow.create(body()).location_id == 2


@pytest.mark.parametrize(
    "field",
    [
        "quantity_on_hand",
        "quantity_expected",
        "quantity_ordered",
        "quantity_allocated",
    ],
)
def test_upsert_negative_quantity_is_422(flow, uow, field):
    with pytest.raises(InvalidInput) as info:
        flow.upsert(body(**{field: -1}))
    assert info.value.check_id == "CHK-05"
    assert uow.repo(Inventory).count() == 2
    assert uow.rollbacks == 1


def test_upsert_zero_quantity_is_allowed(flow):
    record, _ = flow.upsert(body(quantity_on_hand=0))
    assert record.quantity_on_hand == 0


@pytest.mark.parametrize(
    "field,check", [("item_id", "CHK-02"), ("location_id", "CHK-02")]
)
def test_upsert_unknown_reference_is_422(flow, field, check):
    with pytest.raises(ReferenceNotFound) as info:
        flow.upsert(body(**{field: 99}))
    assert info.value.check_id == check


def test_upsert_missing_field_is_422(flow):
    data = body()
    del data["quantity_on_hand"]
    with pytest.raises(InvalidInput) as info:
        flow.upsert(data)
    assert info.value.check_id == "CHK-04"


def test_upsert_unknown_field_is_422(flow):
    with pytest.raises(InvalidInput) as info:
        flow.upsert(body(colour="red"))
    assert info.value.check_id == "CHK-04"


def test_upsert_ignores_protected_fields(flow):
    record, _ = flow.upsert(body(created_at="1999-01-01"))
    assert record.created_at is None


# ---- lezen -------------------------------------------------------------------


def test_get_on_composite_key(flow):
    assert flow.get(1, 1).quantity_on_hand == 10


def test_get_missing_is_404(flow):
    with pytest.raises(NotFound) as info:
        flow.get(1, 2)
    assert info.value.check_id == "CHK-01"


def test_list_filters(flow):
    assert [r.item_id for r in flow.list(location_id=1)] == [1, 2]
    assert len(flow.list(item_id=2)) == 1


# ---- update ------------------------------------------------------------------


def test_update(flow, uow):
    record = flow.update(1, 1, {"quantity_on_hand": 7})
    assert (record.quantity_on_hand, record.quantity_allocated) == (7, 4)
    assert uow.commits == 1


def test_update_negative_is_422(flow, uow):
    with pytest.raises(InvalidInput) as info:
        flow.update(1, 1, {"quantity_allocated": -1})
    assert info.value.check_id == "CHK-05"
    assert flow.get(1, 1).quantity_allocated == 4


def test_update_missing_is_404(flow):
    with pytest.raises(NotFound):
        flow.update(1, 2, {"quantity_on_hand": 1})


def test_update_cannot_change_key(flow):
    with pytest.raises(InvalidInput) as info:
        flow.update(1, 1, {"location_id": 2})
    assert info.value.check_id == "CHK-04"


# ---- delete ------------------------------------------------------------------


def test_delete_with_stock_on_hand_is_409(flow, uow):
    with pytest.raises(Conflict) as info:
        flow.delete(1, 1)
    assert info.value.check_id == "CHK-08"
    assert uow.repo(Inventory).count() == 2


def test_delete_with_zero_on_hand(flow, uow):
    flow.delete(2, 1)
    assert uow.repo(Inventory).count() == 1
    assert uow.commits == 1


def test_delete_missing_is_404(flow):
    with pytest.raises(NotFound):
        flow.delete(1, 2)
