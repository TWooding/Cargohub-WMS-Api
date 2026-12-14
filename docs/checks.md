# Check-bibliotheek

Alle controles tussen endpoint en database staan in `app/backend/checks/`. Elke check bestaat precies één keer; flows roepen ze alleen aan en schrijven geen eigen variant. Elke fout is een `CheckError`-subklasse met een vaste HTTP-statuscode, die de exception handler (SCRUM-98) vertaalt naar de response.

## Exceptions

| Exception | Status |
|---|---|
| `NotFound` | 404 |
| `ReferenceNotFound` | 422 |
| `Conflict` | 409 |
| `InvalidInput` | 422 |
| `InvalidTransition` | 409 |
| `InsufficientStock` | 409 |

## Checkcatalogus

| ID | Check | Functie | Fout |
|---|---|---|---|
| CHK-01 | Record bestaat (op id of samengestelde sleutel) | `record_exists(repo, id, label)` / `record_exists(repo, **key)` | 404 `NotFound` |
| CHK-02 | Verwijzing bestaat (foreign key, bv. `warehouse_id`) | `reference_exists(repo, id, field)` | 422 `ReferenceNotFound` |
| CHK-03 | Veld is uniek, bij update het eigen record uitsluiten | `unique(repo, field, value, exclude_id=None, **scope)` | 409 `Conflict` |
| CHK-04 | Schema: verplichte velden, types, enum-waarden, onbekende velden | `validate_schema(schema, data, partial=False)` | 422 `InvalidInput` |
| CHK-05 | Getalgrenzen (>0, ≥0, ≥1) | `number_bounds(value, field, gt=, ge=)` | 422 `InvalidInput` |
| CHK-06 | Geen dubbele `item_id` in regels | `no_duplicate_items(lines, key="item_id")` | 422 `InvalidInput` |
| CHK-07 | Statusovergang toegestaan (overgangen per model als config) | `transition_allowed(current, new, transitions)` | 409 `InvalidTransition` |
| CHK-08 | Geen afhankelijke records bij verwijderen; variant op een aantal (bv. `quantity_on_hand` = 0) | `no_dependents(repo, field, id, label)` / `nothing_left(value, field)` | 409 `Conflict` |
| CHK-09 | Beschermde velden (`id`, `created_at`, `updated_at`) uit body negeren | `strip_protected(data)` | – |
| CHK-10 | Voldoende vrije voorraad (on_hand − allocated) | `sufficient_stock(on_hand, allocated, requested)` | 409 `InsufficientStock` |
| CHK-11 | Formaat contactgegevens (e-mail, postcode, telefoon) | `contact_format(email=, zip_code=, phone=)` | 422 `InvalidInput` |
| CHK-12 | Twee velden verschillen (bv. from_location ≠ to_location) | `fields_differ(a, b, names)` | 422 `InvalidInput` |
| CHK-13 | Datumvolgorde (bv. request_date ≥ order_date) | `date_order(earlier, later, names)` | 422 `InvalidInput` |

Opmerkingen:

- CHK-04 met `partial=True` (update) geeft alleen de meegestuurde velden terug; geen ervan mag `null` of leeg zijn.
- CHK-11 accepteert voorlopig een NL-postcode (`1234 AB` / `1234AB`) en telefoonnummers met 9–15 cijfers en de tekens `+ ( ) -` en spatie.
- Welke checks op v1 actief zijn volgt het besluit uit SCRUM-97.

## Check-matrix per model

C = create, U = update, D = delete.

| Model | Taak | C | U | D |
|---|---|---|---|---|
| Warehouse | SCRUM-140 | 04, 09, 03 code, 11 | 01 + C | 01, 08 locaties |
| Location | SCRUM-141 | 04, 09, 02 warehouse, 03 code per magazijn | 01 + C | 01, 08 voorraad/open transfers |
| Client | SCRUM-142 | 04, 09, 11 | 01 + C | 01, 08 orders |
| Supplier | SCRUM-143 | 04, 09, 03 code, 11 | 01 + C | 01, 08 items |
| Item line/group/type | SCRUM-144 | 04, 09, 03 name | 01 + C | 01, 08 items |
| Item | SCRUM-145 | 04, 09, 03 code, 02 line/group/type/supplier, 05 | 01 + C | 01, soft delete |
| Inventory | SCRUM-146 | 04, 09, 02 item/location, 05 ≥0 (upsert) | 01 (sleutel) + 05 | 01, 08 on_hand > 0 |
| Order | SCRUM-147 | 04, 09, 02 client/ship_to/bill_to/warehouse, 13 | 01, 07 | 01 + allocatie vrijgeven |
| Order items | SCRUM-148 | 01 order, 02 item, 05, 06, 10 | idem | – |
| Shipment | SCRUM-149 | 04, 09, 02 order | 01, 07 | 01 |
| Shipment items | SCRUM-150 | 01, 02 item, 05, 06 | idem | – |
| Transfer | SCRUM-151 | 04, 09, 02 locaties, 12, items 02/05/06 | 01, status niet via PUT | 01, 07 alleen Scheduled |
| Transfer commit | SCRUM-152 | 01, 07 Scheduled→Processed, 10 op bronlocatie | – | – |
| User | SCRUM-105 | 04, 09, 03 username, 02 role | 01 + C | 01, deactiveren |
