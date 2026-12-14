"""Inventory-flow (SCRUM-146): CRUD op voorraadregels.

Een voorraadregel heeft geen eigen id; de sleutel is (item_id, location_id).
Daarom vervangen ``get``/``update``/``delete`` hier de id-varianten uit
``BaseFlow`` en is ``create`` een upsert. Pipeline, transactie en logging komen
uit ``BaseFlow``.

Deze flow is voor beheer (tellingen corrigeren). Mutaties door orders,
shipments en transfers lopen via ``StockService``.
"""

from collections.abc import Mapping
from typing import Any

from app.backend.checks import (
    nothing_left,
    number_bounds,
    record_exists,
    reference_exists,
    strip_protected,
    validate_schema,
)
from app.backend.flows.base import BaseFlow
from app.backend.models import (
    Inventory,
    InventoryCreate,
    InventoryUpdate,
    Item,
    Location,
)
from app.backend.models.inventory import QUANTITY_FIELDS


class InventoryFlow(BaseFlow[Inventory]):
    model = Inventory
    create_schema = InventoryCreate
    update_schema = InventoryUpdate
    label = "Inventory"

    # ---- lezen -------------------------------------------------------------

    def get(self, item_id: int, location_id: int) -> Inventory:  # type: ignore[override]
        """CHK-01 op de samengestelde sleutel."""
        return record_exists(
            self.repo, label=self.label, item_id=item_id, location_id=location_id
        )

    # ---- schrijven ---------------------------------------------------------

    def create(self, data: Mapping[str, Any]) -> Inventory:
        return self.upsert(data)[0]

    def upsert(self, data: Mapping[str, Any]) -> tuple[Inventory, bool]:
        """Maak de regel aan of werk hem bij. Geeft ``(record, aangemaakt)`` terug.

        Bij een bestaande regel worden alleen de meegestuurde aantallen
        overschreven, zodat bv. ``quantity_allocated`` van orders blijft staan.
        """

        def run() -> tuple[Inventory, bool]:
            body = strip_protected(data)
            values = validate_schema(self.create_schema, body)
            self.check_create(values)
            existing = self.repo.find_one(
                item_id=values["item_id"], location_id=values["location_id"]
            )
            if existing is None:
                record = self.repo.add(self.model.model_validate(values))
                self._after("create", record)
                return record, True
            changes = {k: values[k] for k in QUANTITY_FIELDS if k in body}
            record = self.repo.update(existing, changes)
            self._after("update", record)
            return record, False

        return self._transaction("upsert", run)

    def update(  # type: ignore[override]
        self, item_id: int, location_id: int, data: Mapping[str, Any]
    ) -> Inventory:
        def run() -> Inventory:
            values = validate_schema(
                self.update_schema, strip_protected(data), partial=True
            )
            record = self.get(item_id, location_id)
            self.check_update(record, values)
            record = self.repo.update(record, values)
            self._after("update", record)
            return record

        return self._transaction("update", run)

    def delete(self, item_id: int, location_id: int) -> None:  # type: ignore[override]
        def run() -> None:
            record = self.get(item_id, location_id)
            self.check_delete(record)
            self.repo.delete(record)
            self._after("delete", record)

        self._transaction("delete", run)

    # ---- checks (matrix SCRUM-124) -------------------------------------------

    def check_create(self, values: dict[str, Any]) -> None:
        reference_exists(self.uow.repo(Item), values["item_id"], "item_id")
        reference_exists(self.uow.repo(Location), values["location_id"], "location_id")
        self._quantities_not_negative(values)

    def check_update(self, record: Inventory, values: dict[str, Any]) -> None:
        self._quantities_not_negative(values)

    def check_delete(self, record: Inventory) -> None:
        nothing_left(record.quantity_on_hand, "quantity_on_hand")

    @staticmethod
    def _quantities_not_negative(values: dict[str, Any]) -> None:
        """CHK-05: alle ``quantity_*`` ≥ 0."""
        for field in QUANTITY_FIELDS:
            number_bounds(values.get(field), field, ge=0)
