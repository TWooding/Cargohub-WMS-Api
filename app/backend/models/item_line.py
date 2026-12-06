from datetime import datetime

from sqlalchemy import TIMESTAMP, Column, func
from sqlmodel import Field, SQLModel


class ItemLineBase(SQLModel):
    name: str
    description: str


class ItemLine(ItemLineBase, table=True):
    """Database table."""

    __tablename__ = "item_line"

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


class ItemLineCreate(ItemLineBase):
    """Request body for POST."""


class ItemLineUpdate(SQLModel):
    """Request body for PUT: every field optional."""

    name: str | None = None
    description: str | None = None


class ItemLineRead(ItemLineBase):
    """Response body."""

    id: int
    created_at: datetime
    updated_at: datetime
