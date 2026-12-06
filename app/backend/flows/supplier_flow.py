from typing import Any

from app.backend.checks import contact_format, no_dependents, unique
from app.backend.flows.base import BaseFlow
from app.backend.models import Item, Supplier, SupplierCreate, SupplierUpdate


class SupplierFlow(BaseFlow[Supplier]):
    """Create: CHK-04, 09, 03 code, 11. Update: 01 + create. Delete: 01, 08 items."""

    model = Supplier
    create_schema = SupplierCreate
    update_schema = SupplierUpdate
    label = "Supplier"

    def check_create(self, values: dict[str, Any]) -> None:
        self._check_values(values)

    def check_update(self, record: Supplier, values: dict[str, Any]) -> None:
        self._check_values(values, exclude_id=record.id)

    def check_delete(self, record: Supplier) -> None:
        no_dependents(self.uow.repo(Item), "supplier_id", record.id, "items")

    def items(self, record_id: int, offset: int = 0, limit: int = 100) -> list[Item]:
        self.get(record_id)
        return self.uow.repo(Item).list(offset, limit, supplier_id=record_id)

    def _check_values(
        self, values: dict[str, Any], exclude_id: int | None = None
    ) -> None:
        if "code" in values:
            unique(self.repo, "code", values["code"], exclude_id=exclude_id)
        contact_format(
            zip_code=values.get("zip_code"),
            phone=values.get("contact_phone"),
        )
