# Flows

Elke model-flow erft van `BaseFlow` (`app/backend/flows/base.py`) en doorloopt dezelfde stappen van endpoint naar database. Routers bevatten geen databasecode, alleen een aanroep naar de flow.

In en uit gaan DTO's: de controller krijgt een input-DTO (`<Model>Create` / `<Model>Update`) en de flow geeft een read-DTO (`<Model>Read`) terug. Database-entities komen niet buiten de flow.

```
HTTP-body ──► <Model>Create/Update ──► Flow ──► Repository ──► database
               (CHK-04/09 via DTO)       │
HTTP-response ◄── <Model>Read ◄──────────┘
```

## Pipeline

| Stap | Create | Update | Delete |
|---|---|---|---|
| 1. Input | input-DTO: CHK-04 + CHK-09 (`InputDTO`) | idem (`UpdateDTO`, alleen meegestuurde velden) | – |
| 2. Bestaan | – | CHK-01 | CHK-01 |
| 3. Model-checks | `check_create(values)` | `check_update(record, values)` | `check_delete(record)` |
| 4. Wijziging | `repo.add` | `repo.update` | `repo.delete` |
| 5. Neveneffecten + audit | `after_write`, `audit` | idem | idem |
| 6. Transactie | commit; bij elke fout in stap 1–6 rollback | idem | idem |
| 7. Resultaat | read-DTO | read-DTO | `None` |

- Eén transactie per request: de router krijgt een `SqlUnitOfWork` via de dependency `get_uow`. Repositories flushen alleen; alleen de flow commit.
- FastAPI valideert de input-DTO al bij binnenkomst. Die fout krijgt hetzelfde formaat als een check-fout: `{"detail": ..., "check": "CHK-04", "errors": [...]}`.
- Een `CheckError` uit de check-bibliotheek wordt door `app/frontend/errors.py` vertaald naar 404/409/422 (zie [checks.md](checks.md)).
- De flow accepteert ook een gewone dict (CLI, seed, tests); die wordt dan via `validate_schema` eerst een DTO.
- Logging gaat via `get_logger("flow.<Klasse>")` (SCRUM-64). De hook `audit` is de plek voor het audit log (SCRUM-132) en draait in dezelfde transactie.

## Nieuwe flow maken

Referentie: `app/backend/flows/item_type_flow.py` + `app/frontend/endpoints/item_types.py`.

1. DTO's in het model: `<Model>Create(<Model>Base, InputDTO)`, `<Model>Update(UpdateDTO)` (alle velden optioneel) en `<Model>Read`.
2. Schrijf de flow: `BaseFlow[<Model>, <Model>Read]` met `model`, `create_schema`, `update_schema`, `read_schema`, `label` en implementeer alleen de hooks die het model volgens de check-matrix nodig heeft. Gebruik uitsluitend functies uit `app.backend.checks`.
3. Router: een `get_flow`-dependency op `get_uow`, de body getypeerd als input-DTO (`data: <Model>Create`), `response_model=<Model>Read`, en per endpoint één flow-aanroep. Gebruik in de flow `self.load(id)` als je de entity zelf nodig hebt en `self.to_read(record)` om terug te geven.
4. Tests: unit tests met `FakeUnitOfWork`/`FakeRepository` uit `tests/fakes.py` (happy path + één faaltest per check) en API-tests via de `client`-fixture.
