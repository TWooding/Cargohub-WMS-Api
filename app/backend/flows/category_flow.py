"""Generieke flow voor item-categorieën (SCRUM-144): item_line, item_group en item_type.

Alle drie modellen hebben dezelfde structuur (id, name, description, timestamps),
dus de logica staat één keer in ``CategoryFlow`` en elke categorie is een dunne subklasse.
"""

from typing import Any, ClassVar, TypeVar

from pydantic import BaseModel
from sqlmodel import SQLModel

from app.backend.checks import no_dependents, unique
from app.backend.flows.base import BaseFlow
from app.backend.models import (
    Item,
    ItemGroup,
    ItemGroupCreate,
    ItemGroupRead,
    ItemGroupUpdate,
    ItemLine,
    ItemLineCreate,
    ItemLineRead,
    ItemLineUpdate,
    ItemRead,
    ItemType,
    ItemTypeCreate,
    ItemTypeRead,
    ItemTypeUpdate,
)

C = TypeVar("C", bound=SQLModel)
ReadT = TypeVar("ReadT", bound=BaseModel)


class CategoryFlow(BaseFlow[C, ReadT]):
    """Create: CHK-04, 09, 03 name. Update: 01 + create. Delete: 01, 08 items."""

    item_fk_field: ClassVar[str]

    def check_create(self, values: dict[str, Any]) -> None:
        unique(self.repo, "name", values["name"])

    def check_update(self, record: C, values: dict[str, Any]) -> None:
        if "name" in values:
            unique(self.repo, "name", values["name"], exclude_id=record.id)

    def check_delete(self, record: C) -> None:
        no_dependents(self.uow.repo(Item), self.item_fk_field, record.id, "items")

    def items(
        self, record_id: int, offset: int = 0, limit: int = 100
    ) -> list[ItemRead]:
        self.load(record_id)
        items = self.uow.repo(Item).list(
            offset, limit, **{self.item_fk_field: record_id}
        )
        return [ItemRead.model_validate(i, from_attributes=True) for i in items]


class ItemLineFlow(CategoryFlow[ItemLine, ItemLineRead]):
    model = ItemLine
    create_schema = ItemLineCreate
    update_schema = ItemLineUpdate
    read_schema = ItemLineRead
    label = "Item line"
    item_fk_field = "item_line_id"


class ItemGroupFlow(CategoryFlow[ItemGroup, ItemGroupRead]):
    model = ItemGroup
    create_schema = ItemGroupCreate
    update_schema = ItemGroupUpdate
    read_schema = ItemGroupRead
    label = "Item group"
    item_fk_field = "item_group_id"


class ItemTypeFlow(CategoryFlow[ItemType, ItemTypeRead]):
    model = ItemType
    create_schema = ItemTypeCreate
    update_schema = ItemTypeUpdate
    read_schema = ItemTypeRead
    label = "Item type"
    item_fk_field = "item_type_id"
