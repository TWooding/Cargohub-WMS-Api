from datetime import datetime

from sqlalchemy import TIMESTAMP, Column, func
from sqlmodel import Field, SQLModel

from app.backend.checks import InputDTO, UpdateDTO


class ItemTypeBase(SQLModel):
    name: str
    description: str


class ItemType(ItemTypeBase, table=True):
    """Database table."""

    __tablename__ = "item_type"

    id: int | None = Field(default=None, primary_key=True)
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


class ItemTypeCreate(ItemTypeBase, InputDTO):
    """Request body for POST (CHK-04/09 via InputDTO)."""


class ItemTypeUpdate(UpdateDTO):
    """Request body for PUT: every field optional, but never empty."""

    name: str | None = None
    description: str | None = None


class ItemTypeRead(ItemTypeBase):
    """Response body."""

    id: int
    created_at: datetime
    updated_at: datetime
