from datetime import datetime

from sqlalchemy import TIMESTAMP, Column, func
from sqlmodel import Field, SQLModel

QUANTITY_FIELDS = (
    "quantity_on_hand",
    "quantity_expected",
    "quantity_ordered",
    "quantity_allocated",
)


class InventoryBase(SQLModel):
    item_id: int = Field(foreign_key="item.id", primary_key=True)
    location_id: int = Field(foreign_key="location.id", primary_key=True)
    quantity_on_hand: int
    quantity_expected: int
    quantity_ordered: int = 0
    quantity_allocated: int


class Inventory(InventoryBase, table=True):
    """Database table. Sleutel: (item_id, location_id); er is geen eigen id."""

    created_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
        ),
    )
    updated_at: datetime | None = Field(
        default=None,
        sa_column=Column(
            TIMESTAMP(timezone=True),
            nullable=False,
            server_default=func.now(),
            onupdate=func.now(),
        ),
    )


class InventoryCreate(SQLModel):
    """Request body voor POST (upsert op item_id + location_id).

    Bij een bestaande regel worden alleen de meegestuurde aantallen overschreven.
    """

    item_id: int
    location_id: int
    quantity_on_hand: int
    quantity_expected: int = 0
    quantity_ordered: int = 0
    quantity_allocated: int = 0


class InventoryUpdate(SQLModel):
    """Request body voor PUT: alleen aantallen, de sleutel staat in het pad."""

    quantity_on_hand: int | None = None
    quantity_expected: int | None = None
    quantity_ordered: int | None = None
    quantity_allocated: int | None = None


class InventoryRead(SQLModel):
    """Response body."""

    item_id: int
    location_id: int
    quantity_on_hand: int
    quantity_expected: int
    quantity_ordered: int
    quantity_allocated: int
    created_at: datetime
    updated_at: datetime
