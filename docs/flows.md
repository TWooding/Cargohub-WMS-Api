# Flows

Elke model-flow erft van `BaseFlow` (`app/backend/flows/base.py`) en doorloopt dezelfde stappen van endpoint naar database. Routers bevatten geen databasecode, alleen een aanroep naar de flow.

## Pipeline

| Stap | Create | Update | Delete |
|---|---|---|---|
| 1. Input | CHK-09 `strip_protected`, CHK-04 `validate_schema` | idem, `partial=True` | – |
| 2. Bestaan | – | CHK-01 | CHK-01 |
| 3. Model-checks | `check_create(values)` | `check_update(record, values)` | `check_delete(record)` |
| 4. Wijziging | `repo.add` | `repo.update` | `repo.delete` |
| 5. Neveneffecten + audit | `after_write`, `audit` | idem | idem |
| 6. Transactie | commit; bij elke fout in stap 1–6 rollback | idem | idem |
| 7. Resultaat | record | record | `None` |

- Eén transactie per request: de router krijgt een `SqlUnitOfWork` via de dependency `get_uow`. Repositories flushen alleen; alleen de flow commit.
- Een `CheckError` uit de check-bibliotheek wordt door `app/frontend/errors.py` vertaald naar 404/409/422 (zie [checks.md](checks.md)).
- Logging gaat via `get_logger("flow.<Klasse>")` (SCRUM-64). De hook `audit` is de plek voor het audit log (SCRUM-132) en draait in dezelfde transactie.

## Nieuwe flow maken

Referentie: `app/backend/flows/item_type_flow.py` + `app/frontend/endpoints/item_types.py`.

1. Zorg voor `<Model>Create`, `<Model>Update` (alle velden optioneel) en `<Model>Read` in het model.
2. Schrijf de flow: zet `model`, `create_schema`, `update_schema`, `label` en implementeer alleen de hooks die het model volgens de check-matrix nodig heeft. Gebruik uitsluitend functies uit `app.backend.checks`.
3. Router: een `get_flow`-dependency op `get_uow`, body als `dict[str, Any]` met `openapi_extra=body_schema(<Model>Create)`, en per endpoint één flow-aanroep.
4. Tests: unit tests met `FakeUnitOfWork`/`FakeRepository` uit `tests/fakes.py` (happy path + één faaltest per check) en API-tests via de `client`-fixture.

## Voorraadservice

Voorraad wordt door vier flows aangepast (inventories, orders, shipments, transfers). Alle mutaties door orders, shipments en transfers lopen via `StockService` (`app/backend/services/stock_service.py`); de inventory-flow (`inventory_flow.py`) is alleen voor beheer van voorraadregels. `tests/test_stock_boundary.py` faalt zodra een ander bestand in `app/` het model `Inventory` gebruikt.

| Methode | Voor | Muteert | Regels |
|---|---|---|---|
| `move(item, from, to, amount)` | transfers | `quantity_on_hand` | `amount > 0` (CHK-05), `from ≠ to` (CHK-12), genoeg vrije voorraad op de bron (CHK-10); doelregel wordt aangemaakt als die ontbreekt |
| `allocate(item, warehouse, delta)` | orders | `quantity_allocated` | `delta > 0` reserveert op de locatie in het magazijn met de meeste vrije voorraad (PO-besluit SCRUM-91); past het daar niet, dan 409. `delta < 0` geeft vrij op de locatie met de meeste reservering |
| `order(item, delta)` | shipments | `quantity_ordered` | ophogen op de regel met de meeste vrije voorraad, verlagen op de regel met het hoogste `quantity_ordered` |

- Vrije voorraad = `quantity_on_hand − quantity_allocated`. Geen enkel aantal komt onder 0: anders `InsufficientStock` (CHK-10, 409). `delta = 0` geeft 422 (CHK-05).
- Bij gelijke stand wint de laagste `location_id`, zodat de keuze voorspelbaar is.
- De service commit nooit. Hij werkt in de unit of work van de aanroepende flow: een order en zijn allocatie slagen samen of worden samen teruggedraaid. Gebruik: `StockService(self.uow).allocate(...)` in een hook van de flow.

## Inventory-flow

Een voorraadregel heeft geen eigen id; de sleutel is `(item_id, location_id)` en de routes zijn `/inventories/{item_id}/{location_id}` (SCRUM-97). `POST /inventories` is een upsert: 201 bij een nieuwe regel, 200 bij bijwerken. Bij bijwerken worden alleen de meegestuurde aantallen overschreven, zodat bv. `quantity_allocated` van orders blijft staan.
