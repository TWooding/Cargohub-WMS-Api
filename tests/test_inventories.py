import pytest

from app.backend.models import Inventory, Item, Location
from app.backend.repositories import SqlRepository

URL = "/api/v2/inventories"


@pytest.fixture
def stocked(session):
    """Item 1 en locaties 1 en 2 bestaan (SQLite controleert geen foreign keys)."""
    session.add(
        Item(
            item_line_id=1,
            item_group_id=1,
            item_type_id=1,
            supplier_id=1,
            item_code="P000001",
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
    )
    session.add(Location(warehouse_id=1, code="A.1.0", name="Row: A, Rack: 1"))
    session.add(Location(warehouse_id=1, code="A.2.0", name="Row: A, Rack: 2"))
    session.commit()
    return session


def _inventory(**overrides):
    return {
        "item_id": 1,
        "location_id": 1,
        "quantity_on_hand": 10,
        "quantity_expected": 0,
        "quantity_ordered": 0,
        "quantity_allocated": 0,
        **overrides,
    }


def test_requires_auth(client):
    assert client.get(URL).status_code == 401


def test_post_inventory_can_be_found_with_get(client, auth_headers, stocked):
    """v2-tegenhanger van de v1-xfail uit legacy/tests/test_write.py (A1/R1)."""
    assert client.post(URL, json=_inventory(), headers=auth_headers).status_code == 201
    found = client.get(URL, params={"item_id": 1}, headers=auth_headers).json()
    assert 1 in [x["location_id"] for x in found]


def test_post_existing_row_updates_it(client, auth_headers, stocked):
    client.post(URL, json=_inventory(), headers=auth_headers)
    response = client.post(
        URL, json=_inventory(quantity_on_hand=25), headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json()["quantity_on_hand"] == 25
    assert len(client.get(URL, headers=auth_headers).json()) == 1


def test_post_negative_quantity_is_422(client, auth_headers, stocked):
    response = client.post(
        URL, json=_inventory(quantity_allocated=-1), headers=auth_headers
    )
    assert response.status_code == 422
    assert response.json()["check"] == "CHK-05"


def test_post_unknown_item_is_422(client, auth_headers, stocked):
    response = client.post(URL, json=_inventory(item_id=99), headers=auth_headers)
    assert response.status_code == 422
    assert response.json()["check"] == "CHK-02"


def test_get_put_delete_on_composite_key(client, auth_headers, stocked):
    client.post(URL, json=_inventory(), headers=auth_headers)
    key = f"{URL}/1/1"

    assert client.get(key, headers=auth_headers).json()["quantity_on_hand"] == 10
    updated = client.put(key, json={"quantity_on_hand": 0}, headers=auth_headers)
    assert updated.status_code == 200
    assert updated.json()["quantity_on_hand"] == 0
    assert client.delete(key, headers=auth_headers).status_code == 204
    assert client.get(key, headers=auth_headers).status_code == 404


def test_put_negative_is_422(client, auth_headers, stocked):
    client.post(URL, json=_inventory(), headers=auth_headers)
    response = client.put(
        f"{URL}/1/1", json={"quantity_on_hand": -1}, headers=auth_headers
    )
    assert response.status_code == 422


def test_delete_with_stock_on_hand_is_409(client, auth_headers, stocked):
    client.post(URL, json=_inventory(quantity_on_hand=1), headers=auth_headers)
    response = client.delete(f"{URL}/1/1", headers=auth_headers)
    assert response.status_code == 409
    assert response.json()["check"] == "CHK-08"


def test_unknown_key_is_404(client, auth_headers, stocked):
    response = client.get(f"{URL}/1/2", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["check"] == "CHK-01"


def test_list_filters_on_location(client, auth_headers, stocked):
    client.post(URL, json=_inventory(), headers=auth_headers)
    client.post(URL, json=_inventory(location_id=2), headers=auth_headers)
    rows = client.get(URL, params={"location_id": 2}, headers=auth_headers).json()
    assert [(r["item_id"], r["location_id"]) for r in rows] == [(1, 2)]


def test_sql_repository_lists_composite_key_model(session, stocked):
    """``SqlRepository.list`` sorteert op de primaire sleutel; Inventory heeft geen ``id``."""
    repo = SqlRepository(session, Inventory)
    for location_id in (2, 1):
        repo.add(
            Inventory(
                item_id=1,
                location_id=location_id,
                quantity_on_hand=1,
                quantity_expected=0,
                quantity_allocated=0,
            )
        )
    assert [r.location_id for r in repo.list()] == [1, 2]
