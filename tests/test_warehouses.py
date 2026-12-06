WAREHOUSE = {
    "code": "YQZZNL56",
    "name": "Heemskerk cargo hub",
    "address": "Karlijndreef 281",
    "city": "Heemskerk",
    "zip_code": "4002 AS",
    "province": "Friesland",
    "country": "NL",
    "contact_name": "Fem Keijzer",
    "contact_phone": "(078) 0013363",
    "contact_email": "blamore@example.net",
}


def test_requires_api_key(client):
    assert client.get("/api/v2/warehouses").status_code == 401
    assert (
        client.get("/api/v2/warehouses", headers={"API_KEY": "wrong"}).status_code
        == 401
    )


def test_crud(client, auth_headers):
    created = client.post("/api/v2/warehouses", json=WAREHOUSE, headers=auth_headers)
    assert created.status_code == 201
    warehouse_id = created.json()["id"]

    fetched = client.get(f"/api/v2/warehouses/{warehouse_id}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["name"] == WAREHOUSE["name"]

    updated = client.put(
        f"/api/v2/warehouses/{warehouse_id}",
        json={"city": "Rotterdam"},
        headers=auth_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["city"] == "Rotterdam"
    assert updated.json()["code"] == WAREHOUSE["code"]

    assert len(client.get("/api/v2/warehouses", headers=auth_headers).json()) == 1

    assert (
        client.delete(
            f"/api/v2/warehouses/{warehouse_id}", headers=auth_headers
        ).status_code
        == 204
    )
    assert (
        client.get(
            f"/api/v2/warehouses/{warehouse_id}", headers=auth_headers
        ).status_code
        == 404
    )


def test_create_validation(client, auth_headers):
    response = client.post(
        "/api/v2/warehouses", json={"name": "only a name"}, headers=auth_headers
    )
    assert response.status_code == 422


URL = "/api/v2/warehouses"


def _create(client, headers, **overrides):
    return client.post(URL, json={**WAREHOUSE, **overrides}, headers=headers)


def test_duplicate_code_is_409(client, auth_headers):
    _create(client, auth_headers)
    response = _create(client, auth_headers)
    assert response.status_code == 409
    assert response.json()["check"] == "CHK-03"


def test_update_to_existing_code_is_409(client, auth_headers):
    _create(client, auth_headers)
    other = _create(client, auth_headers, code="GIOMNL90").json()["id"]
    response = client.put(
        f"{URL}/{other}", json={"code": WAREHOUSE["code"]}, headers=auth_headers
    )
    assert response.status_code == 409
    own = client.put(f"{URL}/{other}", json={"code": "GIOMNL90"}, headers=auth_headers)
    assert own.status_code == 200


def test_unknown_id_is_404(client, auth_headers):
    for method in ("get", "delete"):
        assert (
            getattr(client, method)(f"{URL}/99", headers=auth_headers).status_code
            == 404
        )
    response = client.put(f"{URL}/99", json={"city": "x"}, headers=auth_headers)
    assert response.status_code == 404
    response = client.get(f"{URL}/99/locations", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["check"] == "CHK-01"


def test_invalid_input_is_422(client, auth_headers):
    cases = [
        ({"colour": "red"}, "CHK-04"),
        ({"contact_email": "geen-mail"}, "CHK-11"),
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


def test_locations_and_delete_with_locations(client, auth_headers, session):
    from app.backend.models import Location

    warehouse_id = _create(client, auth_headers).json()["id"]
    url = f"{URL}/{warehouse_id}/locations"
    assert client.get(url, headers=auth_headers).json() == []

    session.add(Location(warehouse_id=warehouse_id, code="A.1.0", name="Row: A"))
    session.commit()

    locations = client.get(url, headers=auth_headers).json()
    assert [loc["code"] for loc in locations] == ["A.1.0"]
    response = client.delete(f"{URL}/{warehouse_id}", headers=auth_headers)
    assert response.status_code == 409
    assert response.json()["check"] == "CHK-08"
    assert client.get(f"{URL}/{warehouse_id}", headers=auth_headers).status_code == 200
