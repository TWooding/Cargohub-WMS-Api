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
