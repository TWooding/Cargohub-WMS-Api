"""Unit tests voor de voorraadservice: per methode slagen, falen en de grenzen
(precies 0 over, 1 tekort)."""

from types import SimpleNamespace

import pytest

from app.backend.checks import InsufficientStock, InvalidInput, ReferenceNotFound
from app.backend.models import Inventory, Location
from app.backend.services.stock_service import StockService, free_stock
from tests.fakes import FakeRepository, FakeUnitOfWork

ITEM = 1
ITEM_WITHOUT_STOCK = 2
WAREHOUSE = 1  # locaties 1, 2 en 4
OTHER_WAREHOUSE = 2  # locatie 3
EMPTY_WAREHOUSE = 3  # locatie 5, zonder voorraad


def _row(location_id, on_hand, allocated=0, ordered=0, item_id=ITEM):
    return Inventory(
        item_id=item_id,
        location_id=location_id,
        quantity_on_hand=on_hand,
        quantity_expected=0,
        quantity_ordered=ordered,
        quantity_allocated=allocated,
    )


@pytest.fixture
def uow():
    locations = [
        SimpleNamespace(id=1, warehouse_id=WAREHOUSE),
        SimpleNamespace(id=2, warehouse_id=WAREHOUSE),
        SimpleNamespace(id=3, warehouse_id=OTHER_WAREHOUSE),
        SimpleNamespace(id=4, warehouse_id=WAREHOUSE),
        SimpleNamespace(id=5, warehouse_id=EMPTY_WAREHOUSE),
    ]
    inventories = [
        _row(1, on_hand=10, allocated=4, ordered=2),  # vrij 6
        _row(2, on_hand=8),  # vrij 8
        _row(3, on_hand=100, ordered=5),  # vrij 100, ander magazijn
    ]
    return FakeUnitOfWork(
        {
            Location: FakeRepository(locations),
            Inventory: FakeRepository(inventories, key=("item_id", "location_id")),
        }
    )


@pytest.fixture
def stock(uow):
    return StockService(uow)


def row(uow, location_id, item_id=ITEM):
    return uow.repo(Inventory).find_one(item_id=item_id, location_id=location_id)


def snapshot(uow):
    return {
        key: (
            r.quantity_on_hand,
            r.quantity_expected,
            r.quantity_ordered,
            r.quantity_allocated,
        )
        for key, r in uow.repo(Inventory).records.items()
    }


# ---- move (transfers) ------------------------------------------------------


def test_move_moves_on_hand(stock, uow):
    source, target = stock.move(ITEM, 1, 2, 5)
    assert (source.quantity_on_hand, target.quantity_on_hand) == (5, 13)


def test_move_exactly_all_free_stock_leaves_zero_free(stock, uow):
    stock.move(ITEM, 1, 2, 6)
    assert free_stock(row(uow, 1)) == 0


def test_move_one_short_is_409_and_changes_nothing(stock, uow):
    before = snapshot(uow)
    with pytest.raises(InsufficientStock) as info:
        stock.move(ITEM, 1, 2, 7)
    assert info.value.check_id == "CHK-10"
    assert info.value.status_code == 409
    assert snapshot(uow) == before


def test_move_creates_missing_target_row(stock, uow):
    stock.move(ITEM, 2, 4, 3)
    assert row(uow, 4).quantity_on_hand == 3
    assert row(uow, 4).quantity_allocated == 0


def test_move_to_unknown_location_is_422(stock):
    with pytest.raises(ReferenceNotFound) as info:
        stock.move(ITEM, 2, 99, 3)
    assert info.value.check_id == "CHK-02"


def test_move_without_source_row_is_409(stock):
    with pytest.raises(InsufficientStock):
        stock.move(ITEM, 4, 2, 1)


def test_move_to_same_location_is_422(stock):
    with pytest.raises(InvalidInput) as info:
        stock.move(ITEM, 1, 1, 1)
    assert info.value.check_id == "CHK-12"


@pytest.mark.parametrize("amount", [0, -1])
def test_move_amount_must_be_positive(stock, amount):
    with pytest.raises(InvalidInput) as info:
        stock.move(ITEM, 1, 2, amount)
    assert info.value.check_id == "CHK-05"


# ---- allocate (orders) -------------------------------------------------------


def test_allocate_uses_location_with_most_free_stock_in_warehouse(stock):
    # Locatie 3 heeft meer vrij, maar ligt in een ander magazijn.
    record = stock.allocate(ITEM, WAREHOUSE, 3)
    assert (record.location_id, record.quantity_allocated) == (2, 3)


def test_allocate_exactly_free_stock_leaves_zero_free(stock, uow):
    stock.allocate(ITEM, WAREHOUSE, 8)
    assert free_stock(row(uow, 2)) == 0


def test_allocate_one_short_is_409(stock, uow):
    # Het magazijn heeft samen 14 vrij, maar de gekozen locatie maar 8 (SCRUM-91).
    before = snapshot(uow)
    with pytest.raises(InsufficientStock) as info:
        stock.allocate(ITEM, WAREHOUSE, 9)
    assert info.value.check_id == "CHK-10"
    assert snapshot(uow) == before


def test_allocate_tie_goes_to_lowest_location(stock, uow):
    row(uow, 2).quantity_on_hand = 6  # vrij 6, gelijk aan locatie 1
    assert stock.allocate(ITEM, WAREHOUSE, 1).location_id == 1


def test_allocate_in_warehouse_without_stock_is_409(stock):
    with pytest.raises(InsufficientStock):
        stock.allocate(ITEM, EMPTY_WAREHOUSE, 1)


def test_release_uses_location_with_most_allocated(stock):
    record = stock.allocate(ITEM, WAREHOUSE, -3)
    assert (record.location_id, record.quantity_allocated) == (1, 1)


def test_release_exactly_all_allocated_leaves_zero(stock, uow):
    stock.allocate(ITEM, WAREHOUSE, -4)
    assert row(uow, 1).quantity_allocated == 0


def test_release_one_more_than_allocated_is_409(stock, uow):
    before = snapshot(uow)
    with pytest.raises(InsufficientStock):
        stock.allocate(ITEM, WAREHOUSE, -5)
    assert snapshot(uow) == before


def test_allocate_zero_is_422(stock):
    with pytest.raises(InvalidInput) as info:
        stock.allocate(ITEM, WAREHOUSE, 0)
    assert info.value.check_id == "CHK-05"


# ---- order (shipments) -------------------------------------------------------


def test_order_increases_ordered_on_row_with_most_free_stock(stock):
    record = stock.order(ITEM, 4)
    assert (record.location_id, record.quantity_ordered) == (3, 9)


def test_order_decrease_uses_row_with_most_ordered(stock):
    record = stock.order(ITEM, -2)
    assert (record.location_id, record.quantity_ordered) == (3, 3)


def test_order_decrease_to_exactly_zero(stock, uow):
    stock.order(ITEM, -5)
    assert row(uow, 3).quantity_ordered == 0


def test_order_decrease_one_too_many_is_409(stock, uow):
    before = snapshot(uow)
    with pytest.raises(InsufficientStock) as info:
        stock.order(ITEM, -6)
    assert info.value.check_id == "CHK-10"
    assert snapshot(uow) == before


def test_order_item_without_inventory_is_409(stock):
    with pytest.raises(InsufficientStock):
        stock.order(ITEM_WITHOUT_STOCK, 1)


def test_order_zero_is_422(stock):
    with pytest.raises(InvalidInput):
        stock.order(ITEM, 0)


# ---- transactie ------------------------------------------------------------


def test_service_never_commits(stock, uow):
    stock.move(ITEM, 1, 2, 1)
    stock.allocate(ITEM, WAREHOUSE, 1)
    stock.order(ITEM, 1)
    assert (uow.commits, uow.rollbacks) == (0, 0)
