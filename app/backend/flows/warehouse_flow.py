from typing import Any

from app.backend.checks import contact_format, no_dependents, unique
from app.backend.flows.base import BaseFlow
from app.backend.models import Location, Warehouse, WarehouseCreate, WarehouseUpdate


class WarehouseFlow(BaseFlow[Warehouse]):
    """Create: CHK-04, 09, 03 code, 11. Update: 01 + create. Delete: 01, 08 locaties."""

    model = Warehouse
    create_schema = WarehouseCreate
    update_schema = WarehouseUpdate
    label = "Warehouse"

    def check_create(self, values: dict[str, Any]) -> None:
        self._check_values(values)

    def check_update(self, record: Warehouse, values: dict[str, Any]) -> None:
        self._check_values(values, exclude_id=record.id)

    def check_delete(self, record: Warehouse) -> None:
        no_dependents(self.uow.repo(Location), "warehouse_id", record.id, "locations")

    def locations(
        self, record_id: int, offset: int = 0, limit: int = 100
    ) -> list[Location]:
        self.get(record_id)
        return self.uow.repo(Location).list(offset, limit, warehouse_id=record_id)

    def _check_values(self, values: dict[str, Any], exclude_id: int | None = None):
        if "code" in values:
            unique(self.repo, "code", values["code"], exclude_id=exclude_id)
        contact_format(
            email=values.get("contact_email"),
            zip_code=values.get("zip_code"),
            phone=values.get("contact_phone"),
        )
