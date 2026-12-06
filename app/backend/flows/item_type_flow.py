"""Referentie-flow (SCRUM-144): zo ziet een model-flow eruit.

Alleen de model-specifieke checks staan hier; validatie, bestaan, transactie,
rollback en logging komen uit ``BaseFlow``.
"""

from typing import Any

from app.backend.checks import no_dependents, unique
from app.backend.flows.base import BaseFlow
from app.backend.models import (
    Item,
    ItemRead,
    ItemType,
    ItemTypeCreate,
    ItemTypeRead,
    ItemTypeUpdate,
)


class ItemTypeFlow(BaseFlow[ItemType, ItemTypeRead]):
    model = ItemType
    create_schema = ItemTypeCreate
    update_schema = ItemTypeUpdate
    read_schema = ItemTypeRead
    label = "Item type"

    def check_create(self, values: dict[str, Any]) -> None:
        unique(self.repo, "name", values["name"])

    def check_update(self, record: ItemType, values: dict[str, Any]) -> None:
        if "name" in values:
            unique(self.repo, "name", values["name"], exclude_id=record.id)

    def check_delete(self, record: ItemType) -> None:
        no_dependents(self.uow.repo(Item), "item_type_id", record.id, "items")

    def items(
        self, record_id: int, offset: int = 0, limit: int = 100
    ) -> list[ItemRead]:
        self.load(record_id)
        items = self.uow.repo(Item).list(offset, limit, item_type_id=record_id)
        return [ItemRead.model_validate(i, from_attributes=True) for i in items]
