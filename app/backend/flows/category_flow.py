"""Generieke flow voor item-categorieën (SCRUM-144): item_line, item_group en item_type.

Alle drie modellen hebben dezelfde structuur (id, name, description, timestamps),
dus de logica staat één keer in ``CategoryFlow`` en elke categorie is een dunne subklasse.
"""

from typing import Any, ClassVar, TypeVar

from sqlmodel import SQLModel

from app.backend.checks import no_dependents, unique
from app.backend.flows.base import BaseFlow
from app.backend.models import (
    Item,
    ItemGroup,
    ItemGroupCreate,
    ItemGroupUpdate,
    ItemLine,
    ItemLineCreate,
    ItemLineUpdate,
    ItemType,
    ItemTypeCreate,
    ItemTypeUpdate,
)

C = TypeVar("C", bound=SQLModel)


class CategoryFlow(BaseFlow[C]):
    """Create: CHK-04, 09, 03 name. Update: 01 + create. Delete: 01, 08 items."""

    item_fk_field: ClassVar[str]

    def check_create(self, values: dict[str, Any]) -> None:
        unique(self.repo, "name", values["name"])

    def check_update(self, record: C, values: dict[str, Any]) -> None:
        if "name" in values:
            unique(self.repo, "name", values["name"], exclude_id=record.id)

    def check_delete(self, record: C) -> None:
        no_dependents(self.uow.repo(Item), self.item_fk_field, record.id, "items")

    def items(self, record_id: int, offset: int = 0, limit: int = 100) -> list[Item]:
        self.get(record_id)
        return self.uow.repo(Item).list(
            offset, limit, **{self.item_fk_field: record_id}
        )


class ItemLineFlow(CategoryFlow[ItemLine]):
    model = ItemLine
    create_schema = ItemLineCreate
    update_schema = ItemLineUpdate
    label = "Item line"
    item_fk_field = "item_line_id"


class ItemGroupFlow(CategoryFlow[ItemGroup]):
    model = ItemGroup
    create_schema = ItemGroupCreate
    update_schema = ItemGroupUpdate
    label = "Item group"
    item_fk_field = "item_group_id"


class ItemTypeFlow(CategoryFlow[ItemType]):
    model = ItemType
    create_schema = ItemTypeCreate
    update_schema = ItemTypeUpdate
    label = "Item type"
    item_fk_field = "item_type_id"
