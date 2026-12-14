from datetime import datetime

from sqlalchemy import TIMESTAMP, Column, func
from sqlmodel import Field, SQLModel

from app.backend.checks import InputDTO, UpdateDTO


class ItemBase(SQLModel):
    item_line_id: int = Field(foreign_key="item_line.id")
    item_group_id: int = Field(foreign_key="item_group.id")
    item_type_id: int = Field(foreign_key="item_type.id")
    supplier_id: int = Field(foreign_key="supplier.id")
    item_code: str
    description: str
    barcode: str
    model_number: str
    commodity_code: str
    unit_weight: float
    min_purchase_quantity: int | None = None
    case_size: int
    order_multiple: int
    packaging_type: str
    supplier_sku: str


class Item(ItemBase, table=True):
    """Database table."""

    id: int | None = Field(default=None, primary_key=True)
    is_active: bool = Field(default=True)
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


class ItemCreate(ItemBase, InputDTO):
    """Request body for POST (CHK-04/09 via InputDTO)."""

    min_purchase_quantity: int


class ItemUpdate(UpdateDTO):
    """Request body for PUT: every field optional, but never empty."""

    item_line_id: int | None = None
    item_group_id: int | None = None
    item_type_id: int | None = None
    supplier_id: int | None = None
    item_code: str | None = None
    description: str | None = None
    barcode: str | None = None
    model_number: str | None = None
    commodity_code: str | None = None
    unit_weight: float | None = None
    min_purchase_quantity: int | None = None
    case_size: int | None = None
    order_multiple: int | None = None
    packaging_type: str | None = None
    supplier_sku: str | None = None


class ItemRead(ItemBase):
    """Response body."""

    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ItemInventoryTotals(SQLModel):
    """Geaggregeerde voorraadtotalen van een item over alle locaties."""

    total_expected: int
    total_ordered: int
    total_allocated: int
    total_available: int
