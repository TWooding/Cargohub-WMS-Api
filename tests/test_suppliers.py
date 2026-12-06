from app.backend.models import Item, ItemGroup, ItemLine, ItemType

URL = "/api/v2/suppliers"

SUPPLIER = {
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


def _create(client, headers, **overrides):
    return client.post(URL, json={**SUPPLIER, **overrides}, headers=headers)


def _seed_item_for_supplier(session, supplier_id: int) -> Item:
    line = ItemLine(name="Zuivel", description="d")
    group = ItemGroup(name="Vers", description="d")
    item_type = ItemType(name="Single", description="d")
    session.add_all([line, group, item_type])
    session.flush()
    item = Item(
        item_line_id=line.id,
        item_group_id=group.id,
        item_type_id=item_type.id,
        supplier_id=supplier_id,
        item_code="ITM-000001",
        description="Melk",
        barcode="4313291212776",
        model_number="VS-10414",
        commodity_code="6268604",
        unit_weight=1.0,
        min_purchase_quantity=12,
        case_size=6,
        order_multiple=1,
        packaging_type="Case",
        supplier_sku="SKU-1",
    )
    session.add(item)
    session.commit()
    return item


def test_requires_auth(client):
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers={"API_KEY": "wrong"}).status_code == 401


def test_crud(client, auth_headers):
    created = _create(client, auth_headers)
    assert created.status_code == 201
    supplier_id = created.json()["id"]

    fetched = client.get(f"{URL}/{supplier_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["name"] == SUPPLIER["name"]

    updated = client.put(
        f"{URL}/{supplier_id}", json={"city": "Rotterdam"}, headers=auth_headers
    )
    assert updated.status_code == 200
    assert updated.json()["city"] == "Rotterdam"
    assert updated.json()["code"] == SUPPLIER["code"]

    assert len(client.get(URL, headers=auth_headers).json()) == 1
    assert (
        client.delete(f"{URL}/{supplier_id}", headers=auth_headers).status_code == 204
    )
    assert client.get(f"{URL}/{supplier_id}", headers=auth_headers).status_code == 404


def test_duplicate_code_is_409(client, auth_headers):
    _create(client, auth_headers)
    response = _create(client, auth_headers)
    assert response.status_code == 409
    assert response.json()["check"] == "CHK-03"


def test_update_to_existing_code_is_409(client, auth_headers):
    _create(client, auth_headers)
    other = _create(client, auth_headers, code="SUP-0002").json()["id"]
    response = client.put(
        f"{URL}/{other}", json={"code": SUPPLIER["code"]}, headers=auth_headers
    )
    assert response.status_code == 409
    own = client.put(f"{URL}/{other}", json={"code": "SUP-0002"}, headers=auth_headers)
    assert own.status_code == 200


def test_unknown_id_is_404(client, auth_headers):
    for method in ("get", "delete"):
        assert (
            getattr(client, method)(f"{URL}/99", headers=auth_headers).status_code
            == 404
        )
    assert (
        client.put(f"{URL}/99", json={"city": "x"}, headers=auth_headers).status_code
        == 404
    )
    response = client.get(f"{URL}/99/items", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["check"] == "CHK-01"


def test_invalid_input_is_422(client, auth_headers):
    cases = [
        ({"colour": "red"}, "CHK-04"),
        ({"zip_code": "12345"}, "CHK-11"),
        ({"contact_phone": "bel me"}, "CHK-11"),
    ]
    for overrides, check in cases:
        response = _create(client, auth_headers, **overrides)
        assert response.status_code == 422
        assert response.json()["check"] == check
    assert client.get(URL, headers=auth_headers).json() == []


def test_protected_fields_are_ignored(client, auth_headers):
    response = _create(client, auth_headers, id=500, created_at="1999-01-01")
    assert response.status_code == 201
    assert response.json()["id"] != 500
    assert not response.json()["created_at"].startswith("1999")


def test_items_and_delete_with_items(client, auth_headers, session):
    supplier_id = _create(client, auth_headers).json()["id"]
    url = f"{URL}/{supplier_id}/items"
    assert client.get(url, headers=auth_headers).json() == []

    _seed_item_for_supplier(session, supplier_id)

    items = client.get(url, headers=auth_headers).json()
    assert len(items) == 1
    assert items[0]["item_code"] == "ITM-000001"
    assert items[0]["supplier_id"] == supplier_id

    response = client.delete(f"{URL}/{supplier_id}", headers=auth_headers)
    assert response.status_code == 409
    assert response.json()["check"] == "CHK-08"
    assert client.get(f"{URL}/{supplier_id}", headers=auth_headers).status_code == 200
