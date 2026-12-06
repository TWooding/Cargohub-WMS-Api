from types import SimpleNamespace

import pytest

from app.backend.checks import Conflict, InvalidInput, NotFound
from app.backend.flows.item_type_flow import ItemTypeFlow
from app.backend.models import Item, ItemType
from tests.fakes import FakeRepository, FakeUnitOfWork


@pytest.fixture
def uow():
    return FakeUnitOfWork(
        {
            ItemType: FakeRepository(
                [
                    ItemType(name="Single", description="tier 1"),
                    ItemType(name="Multipack", description="tier 2"),
                ]
            ),
            Item: FakeRepository(
                [
                    SimpleNamespace(id=None, item_type_id=2, item_code="P1"),
                    SimpleNamespace(id=None, item_type_id=2, item_code="P2"),
                ]
            ),
        }
    )


@pytest.fixture
def flow(uow):
    return ItemTypeFlow(uow)


def test_create(flow, uow):
    record = flow.create({"name": "Pallet", "description": "tier 3"})
    assert record.id == 3
    assert uow.commits == 1


def test_create_duplicate_name(flow, uow):
    with pytest.raises(Conflict) as info:
        flow.create({"name": "Single", "description": "again"})
    assert info.value.check_id == "CHK-03"
    assert uow.repo(ItemType).count() == 2


def test_create_invalid(flow):
    with pytest.raises(InvalidInput):
        flow.create({"name": "Pallet"})


def test_update_keeps_own_name(flow):
    assert flow.update(1, {"name": "Single", "description": "x"}).description == "x"


def test_update_without_name(flow):
    assert flow.update(1, {"description": "x"}).name == "Single"


def test_update_to_existing_name(flow):
    with pytest.raises(Conflict):
        flow.update(1, {"name": "Multipack"})


def test_update_unknown(flow):
    with pytest.raises(NotFound):
        flow.update(99, {"name": "x"})


def test_delete(flow, uow):
    flow.delete(1)
    assert uow.repo(ItemType).get(1) is None


def test_delete_with_items(flow, uow):
    with pytest.raises(Conflict) as info:
        flow.delete(2)
    assert info.value.check_id == "CHK-08"
    assert uow.repo(ItemType).get(2) is not None


def test_items(flow):
    assert [i.item_code for i in flow.items(2)] == ["P1", "P2"]
    assert flow.items(1) == []


def test_items_unknown_type(flow):
    with pytest.raises(NotFound):
        flow.items(99)
