from app.backend.models import (
    Inventory,
    Item,
    ItemGroup,
    ItemLine,
    ItemType,
    Location,
    Supplier,
    Warehouse,
)

URL = "/api/v2/items"


def _seed_refs(session) -> dict[str, int]:
    line = ItemLine(name="Zuivel", description="d")
    group = ItemGroup(name="Vers", description="d")
    item_type = ItemType(name="Single", description="d")
    supplier = Supplier(
        code="SUP-0001",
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
    session.add_all([line, group, item_type, supplier])
    session.commit()
    return {
        "item_line_id": line.id,
        "item_group_id": group.id,
        "item_type_id": item_type.id,
        "supplier_id": supplier.id,
    }


def _payload(refs: dict[str, int], **overrides) -> dict:
    base = {
        **refs,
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
    return {**base, **overrides}


def test_requires_auth(client):
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers={"API_KEY": "wrong"}).status_code == 401


def test_crud_and_soft_delete(client, auth_headers, session):
    refs = _seed_refs(session)
    created = client.post(URL, json=_payload(refs), headers=auth_headers)
    assert created.status_code == 201
    body = created.json()
    item_id = body["id"]
    assert body["is_active"] is True

    fetched = client.get(f"{URL}/{item_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["item_code"] == "ITM-000001"

    updated = client.put(
        f"{URL}/{item_id}", json={"description": "Aangepast"}, headers=auth_headers
    )
    assert updated.status_code == 200
    assert updated.json()["description"] == "Aangepast"

    assert len(client.get(URL, headers=auth_headers).json()) == 1

    assert client.delete(f"{URL}/{item_id}", headers=auth_headers).status_code == 204
    session.expire_all()
    stored = session.get(Item, item_id)
    assert stored is not None
    assert stored.is_active is False


def test_duplicate_code_is_409(client, auth_headers, session):
    refs = _seed_refs(session)
    client.post(URL, json=_payload(refs), headers=auth_headers)
    response = client.post(URL, json=_payload(refs), headers=auth_headers)
    assert response.status_code == 409
    assert response.json()["check"] == "CHK-03"


def test_unknown_reference_is_422(client, auth_headers, session):
    refs = _seed_refs(session)
    response = client.post(
        URL, json=_payload(refs, supplier_id=999), headers=auth_headers
    )
    assert response.status_code == 422
    assert response.json()["check"] == "CHK-02"


def test_invalid_bounds_is_422(client, auth_headers, session):
    refs = _seed_refs(session)
    for overrides in (
        {"unit_weight": 0},
        {"case_size": 0},
        {"min_purchase_quantity": 0},
        {"order_multiple": 0},
    ):
        response = client.post(
            URL, json=_payload(refs, **overrides), headers=auth_headers
        )
        assert response.status_code == 422
        assert response.json()["check"] == "CHK-05"


def test_unknown_id_is_404(client, auth_headers):
    for method in ("get", "delete"):
        assert (
            getattr(client, method)(f"{URL}/99", headers=auth_headers).status_code
            == 404
        )
    assert (
        client.put(
            f"{URL}/99", json={"description": "x"}, headers=auth_headers
        ).status_code
        == 404
    )
    assert client.get(f"{URL}/99/inventory", headers=auth_headers).status_code == 404
    response = client.get(f"{URL}/99/inventory/totals", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["check"] == "CHK-01"


def test_protected_fields_are_ignored(client, auth_headers, session):
    refs = _seed_refs(session)
    response = client.post(
        URL,
        json=_payload(refs, id=500, created_at="1999-01-01"),
        headers=auth_headers,
    )
    assert response.status_code == 201
    assert response.json()["id"] != 500
    assert not response.json()["created_at"].startswith("1999")


def test_inventory_and_totals(client, auth_headers, session):
    refs = _seed_refs(session)
    item_id = client.post(URL, json=_payload(refs), headers=auth_headers).json()["id"]

    warehouse = Warehouse(
        code="WH-1",
        name="Hub",
        address="Straat 1",
        city="Utrecht",
        zip_code="1234 AB",
        province="Utrecht",
        country="NL",
        contact_name="Jan",
        contact_phone="030-1234567",
        contact_email="jan@example.com",
    )
    session.add(warehouse)
    session.flush()
    loc1 = Location(warehouse_id=warehouse.id, code="A.1.0", name="Row A")
    loc2 = Location(warehouse_id=warehouse.id, code="A.2.0", name="Row A")
    session.add_all([loc1, loc2])
    session.flush()
    session.add_all(
        [
            Inventory(
                item_id=item_id,
                location_id=loc1.id,
                quantity_on_hand=100,
                quantity_expected=20,
                quantity_ordered=10,
                quantity_allocated=30,
            ),
            Inventory(
                item_id=item_id,
                location_id=loc2.id,
                quantity_on_hand=50,
                quantity_expected=5,
                quantity_ordered=4,
                quantity_allocated=10,
            ),
        ]
    )
    session.commit()

    inv_res = client.get(f"{URL}/{item_id}/inventory", headers=auth_headers)
    assert inv_res.status_code == 200
    assert [r["location_id"] for r in inv_res.json()] == [loc1.id, loc2.id]

    totals_res = client.get(f"{URL}/{item_id}/inventory/totals", headers=auth_headers)
    assert totals_res.status_code == 200
    assert totals_res.json() == {
        "total_expected": 25,
        "total_ordered": 14,
        "total_allocated": 40,
        "total_available": 110,
    }
