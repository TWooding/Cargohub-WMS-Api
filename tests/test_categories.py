import pytest

from app.backend.models import Item, ItemGroup, ItemLine, ItemType, Supplier

CATEGORY_RESOURCES = [
    pytest.param("/api/v2/item_lines", ItemLine, "item_line_id", id="item_lines"),
    pytest.param("/api/v2/item_groups", ItemGroup, "item_group_id", id="item_groups"),
    pytest.param("/api/v2/item_types", ItemType, "item_type_id", id="item_types"),
]


def _seed_item_for_category(session, fk_field: str, category_id: int) -> Item:
    line_id = category_id
    if fk_field != "item_line_id":
        line = ItemLine(name="OtherLine", description="d")
        session.add(line)
        session.flush()
        line_id = line.id

    group_id = category_id
    if fk_field != "item_group_id":
        group = ItemGroup(name="OtherGroup", description="d")
        session.add(group)
        session.flush()
        group_id = group.id

    type_id = category_id
    if fk_field != "item_type_id":
        item_type = ItemType(name="OtherType", description="d")
        session.add(item_type)
        session.flush()
        type_id = item_type.id

    supplier = Supplier(
        code="SUP-CAT-1",
        name="Supplier",
        address="Straat 1",
        city="Utrecht",
        zip_code="1234 AB",
        province="Utrecht",
        country="NL",
        contact_name="Jan",
        contact_phone="030-1234567",
        reference="Ref",
    )
    session.add(supplier)
    session.flush()

    item = Item(
        item_line_id=line_id,
        item_group_id=group_id,
        item_type_id=type_id,
        supplier_id=supplier.id,
        item_code="ITM-CAT-1",
        description="Test item",
        barcode="1234567890",
        model_number="M1",
        commodity_code="C1",
        unit_weight=1.5,
        min_purchase_quantity=1,
        case_size=1,
        order_multiple=1,
        packaging_type="Box",
        supplier_sku="SKU-1",
    )
    session.add(item)
    session.commit()
    return item


@pytest.mark.parametrize("url,model,fk_field", CATEGORY_RESOURCES)
def test_requires_auth(client, url, model, fk_field):
    assert client.get(url).status_code == 401


@pytest.mark.parametrize("url,model,fk_field", CATEGORY_RESOURCES)
def test_crud(client, auth_headers, url, model, fk_field):
    created = client.post(
        url, json={"name": "Alpha", "description": "d"}, headers=auth_headers
    )
    assert created.status_code == 201
    record_id = created.json()["id"]

    assert client.get(f"{url}/{record_id}", headers=auth_headers).json()["name"] == (
        "Alpha"
    )
    updated = client.put(
        f"{url}/{record_id}", json={"description": "new"}, headers=auth_headers
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "new"
    assert len(client.get(url, headers=auth_headers).json()) == 1
    assert client.get(f"{url}/{record_id}/items", headers=auth_headers).json() == []
    assert client.delete(f"{url}/{record_id}", headers=auth_headers).status_code == 204
    assert client.get(f"{url}/{record_id}", headers=auth_headers).status_code == 404


@pytest.mark.parametrize("url,model,fk_field", CATEGORY_RESOURCES)
def test_duplicate_name_is_409(client, auth_headers, url, model, fk_field):
    client.post(url, json={"name": "Alpha", "description": "d"}, headers=auth_headers)
    response = client.post(
        url, json={"name": "Alpha", "description": "d"}, headers=auth_headers
    )
    assert response.status_code == 409
    assert response.json()["check"] == "CHK-03"


@pytest.mark.parametrize("url,model,fk_field", CATEGORY_RESOURCES)
def test_unknown_id_is_404(client, auth_headers, url, model, fk_field):
    for method in ("get", "delete"):
        assert (
            getattr(client, method)(f"{url}/99", headers=auth_headers).status_code
            == 404
        )
    assert (
        client.put(f"{url}/99", json={"name": "x"}, headers=auth_headers).status_code
        == 404
    )
    response = client.get(f"{url}/99/items", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["check"] == "CHK-01"


@pytest.mark.parametrize("url,model,fk_field", CATEGORY_RESOURCES)
def test_invalid_input_is_422(client, auth_headers, url, model, fk_field):
    for body in ({"name": "x"}, {"name": "x", "description": "d", "extra": 1}):
        response = client.post(url, json=body, headers=auth_headers)
        assert response.status_code == 422
        assert response.json()["check"] == "CHK-04"
    assert client.post(url, json=[], headers=auth_headers).status_code == 422


@pytest.mark.parametrize("url,model,fk_field", CATEGORY_RESOURCES)
def test_protected_fields_are_ignored(client, auth_headers, url, model, fk_field):
    response = client.post(
        url,
        json={
            "id": 500,
            "created_at": "1999-01-01",
            "name": "Alpha",
            "description": "d",
        },
        headers=auth_headers,
    )
    assert response.status_code == 201
    assert response.json()["id"] != 500
    assert not response.json()["created_at"].startswith("1999")


@pytest.mark.parametrize("url,model,fk_field", CATEGORY_RESOURCES)
def test_items_and_delete_with_items(
    client, auth_headers, session, url, model, fk_field
):
    record_id = client.post(
        url, json={"name": "Alpha", "description": "d"}, headers=auth_headers
    ).json()["id"]
    _seed_item_for_category(session, fk_field, record_id)

    items = client.get(f"{url}/{record_id}/items", headers=auth_headers).json()
    assert [i["item_code"] for i in items] == ["ITM-CAT-1"]

    response = client.delete(f"{url}/{record_id}", headers=auth_headers)
    assert response.status_code == 409
    assert response.json()["check"] == "CHK-08"
    assert session.get(model, record_id) is not None
