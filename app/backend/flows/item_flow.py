from typing import Any

from app.backend.checks import number_bounds, reference_exists, unique
from app.backend.flows.base import BaseFlow
from app.backend.models import (
    Inventory,
    InventoryRead,
    Item,
    ItemCreate,
    ItemGroup,
    ItemInventoryTotals,
    ItemLine,
    ItemRead,
    ItemType,
    ItemUpdate,
    Supplier,
)


class ItemFlow(BaseFlow[Item, ItemRead]):
    """Create: CHK-04, 09, 03 item_code, 02 refs, 05 bounds.
    Update: 01 + create. Delete: 01 + soft delete (``is_active = False``).
    """

    model = Item
    create_schema = ItemCreate
    update_schema = ItemUpdate
    read_schema = ItemRead
    label = "Item"

    def check_create(self, values: dict[str, Any]) -> None:
        self._check_values(values)

    def check_update(self, record: Item, values: dict[str, Any]) -> None:
        self._check_values(values, exclude_id=record.id)

    def delete(self, record_id: int) -> None:
        def run() -> None:
            record = self.load(record_id)
            self.check_delete(record)
            record = self.repo.update(record, {"is_active": False})
            self._after("delete", record)

        self._transaction("delete", run)

    def inventory(
        self, record_id: int, offset: int = 0, limit: int = 100
    ) -> list[InventoryRead]:
        self.load(record_id)
        rows = self.uow.repo(Inventory).list(offset, limit, item_id=record_id)
        return [InventoryRead.model_validate(r, from_attributes=True) for r in rows]

    def inventory_totals(self, record_id: int) -> ItemInventoryTotals:
        self.load(record_id)
        rows = self._all_inventory(record_id)
        return ItemInventoryTotals(
            total_expected=sum(r.quantity_expected for r in rows),
            total_ordered=sum(r.quantity_ordered for r in rows),
            total_allocated=sum(r.quantity_allocated for r in rows),
            total_available=sum(
                r.quantity_on_hand - r.quantity_allocated for r in rows
            ),
        )

    def _all_inventory(self, record_id: int) -> list[Inventory]:
        repo = self.uow.repo(Inventory)
        total = repo.count(item_id=record_id)
        if total == 0:
            return []
        return repo.list(offset=0, limit=total, item_id=record_id)

    def _check_values(
        self, values: dict[str, Any], exclude_id: int | None = None
    ) -> None:
        if "item_code" in values:
            unique(self.repo, "item_code", values["item_code"], exclude_id=exclude_id)
        reference_exists(
            self.uow.repo(ItemLine), values.get("item_line_id"), "item_line_id"
        )
        reference_exists(
            self.uow.repo(ItemGroup), values.get("item_group_id"), "item_group_id"
        )
        reference_exists(
            self.uow.repo(ItemType), values.get("item_type_id"), "item_type_id"
        )
        reference_exists(
            self.uow.repo(Supplier), values.get("supplier_id"), "supplier_id"
        )
        number_bounds(values.get("unit_weight"), "unit_weight", gt=0)
        number_bounds(values.get("case_size"), "case_size", ge=1)
        number_bounds(
            values.get("min_purchase_quantity"), "min_purchase_quantity", ge=1
        )
        number_bounds(values.get("order_multiple"), "order_multiple", ge=1)
