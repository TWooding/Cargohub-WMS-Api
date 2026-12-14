import pytest
from sqlmodel import select

from app.backend.models import Item, ItemType

URL = "/api/v2/item_types"


def _item(item_type_id: int) -> Item:
    return Item(
        item_line_id=1,
        item_group_id=1,
        item_type_id=item_type_id,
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


def _create(client, headers, name="Single"):
    return client.post(URL, json={"name": name, "description": "d"}, headers=headers)


def test_requires_auth(client):
    assert client.get(URL).status_code == 401


def test_create_returns_201(client, auth_headers):
    assert _create(client, auth_headers).status_code == 201


def test_get_returns_created_type(client, auth_headers):
    type_id = _create(client, auth_headers).json()["id"]
    response = client.get(f"{URL}/{type_id}", headers=auth_headers)
    assert response.json()["name"] == "Single"


def test_update_changes_description(client, auth_headers):
    type_id = _create(client, auth_headers).json()["id"]
    response = client.put(
        f"{URL}/{type_id}", json={"description": "new"}, headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json()["description"] == "new"


def test_list_returns_all_types(client, auth_headers):
    _create(client, auth_headers)
    assert len(client.get(URL, headers=auth_headers).json()) == 1


def test_items_of_new_type_is_empty(client, auth_headers):
    type_id = _create(client, auth_headers).json()["id"]
    assert client.get(f"{URL}/{type_id}/items", headers=auth_headers).json() == []


def test_delete_returns_204(client, auth_headers):
    type_id = _create(client, auth_headers).json()["id"]
    assert client.delete(f"{URL}/{type_id}", headers=auth_headers).status_code == 204


def test_deleted_type_is_404(client, auth_headers):
    type_id = _create(client, auth_headers).json()["id"]
    client.delete(f"{URL}/{type_id}", headers=auth_headers)
    assert client.get(f"{URL}/{type_id}", headers=auth_headers).status_code == 404


def test_duplicate_name_is_409(client, auth_headers):
    _create(client, auth_headers)
    response = _create(client, auth_headers)
    assert response.status_code == 409
    assert response.json()["check"] == "CHK-03"


def test_unknown_id_is_404(client, auth_headers):
    for method in ("get", "delete"):
        response = getattr(client, method)(f"{URL}/99", headers=auth_headers)
        assert response.status_code == 404
    response = client.put(f"{URL}/99", json={"name": "x"}, headers=auth_headers)
    assert response.status_code == 404
    assert client.get(f"{URL}/99/items", headers=auth_headers).status_code == 404


def test_invalid_input_is_422(client, auth_headers):
    bad = [{"name": "x"}, {"name": "x", "description": "d", "colour": "red"}, []]
    for body in bad:
        response = client.post(URL, json=body, headers=auth_headers)
        assert response.status_code == 422


def test_protected_fields_are_ignored(client, auth_headers):
    response = client.post(
        URL,
        json={"id": 500, "created_at": "x", "name": "Single", "description": "d"},
        headers=auth_headers,
    )
    assert response.status_code == 201
    assert response.json()["id"] != 500


def test_delete_with_items_is_409_and_keeps_data(client, auth_headers, session):
    type_id = _create(client, auth_headers).json()["id"]
    session.add(_item(type_id))
    session.commit()

    items = client.get(f"{URL}/{type_id}/items", headers=auth_headers).json()
    assert [i["item_code"] for i in items] == ["P000001"]
    response = client.delete(f"{URL}/{type_id}", headers=auth_headers)
    assert response.status_code == 409
    assert response.json()["check"] == "CHK-08"
    assert session.get(ItemType, type_id) is not None


def test_failed_update_leaves_database_unchanged(client, auth_headers, session):
    _create(client, auth_headers, "Single")
    other = _create(client, auth_headers, "Multipack").json()["id"]
    response = client.put(
        f"{URL}/{other}",
        json={"name": "Single", "description": "changed"},
        headers=auth_headers,
    )
    assert response.status_code == 409
    session.expire_all()
    names = sorted(
        (t.name, t.description) for t in session.exec(select(ItemType)).all()
    )
    assert names == [("Multipack", "d"), ("Single", "d")]


def test_side_effect_failure_rolls_back(client, auth_headers, session, monkeypatch):
    from app.backend.flows.item_type_flow import ItemTypeFlow

    def broken(self, action, record):
        raise RuntimeError("side effect failed")

    monkeypatch.setattr(ItemTypeFlow, "after_write", broken)
    with pytest.raises(RuntimeError):
        client.post(URL, json={"name": "X", "description": "d"}, headers=auth_headers)
    session.expire_all()
    assert session.exec(select(ItemType)).all() == []
