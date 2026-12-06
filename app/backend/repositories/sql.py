from collections.abc import Mapping
from typing import Any, Generic, TypeVar

from sqlalchemy import func, inspect
from sqlmodel import Session, SQLModel, select

T = TypeVar("T", bound=SQLModel)


class SqlRepository(Generic[T]):
    """SQLModel-implementatie van ``Repository``: flusht, maar commit nooit."""

    def __init__(self, session: Session, model: type[T]):
        self.session = session
        self.model = model

    def _where(self, statement, filters: Mapping[str, Any]):
        for field, value in filters.items():
            statement = statement.where(getattr(self.model, field) == value)
        return statement

    def get(self, record_id: int) -> T | None:
        return self.session.get(self.model, record_id)

    def list(self, offset: int = 0, limit: int = 100, **filters: Any) -> list[T]:
        statement = self._where(select(self.model), filters)
        pk_cols = list(inspect(self.model).primary_key)
        statement = statement.order_by(*pk_cols).offset(offset).limit(limit)
        return list(self.session.exec(statement).all())

    def find_one(self, **filters: Any) -> T | None:
        return self.session.exec(self._where(select(self.model), filters)).first()

    def count(self, **filters: Any) -> int:
        statement = self._where(select(func.count()).select_from(self.model), filters)
        return self.session.exec(statement).one()

    def add(self, record: T) -> T:
        self.session.add(record)
        self.session.flush()
        self.session.refresh(record)
        return record

    def update(self, record: T, data: Mapping[str, Any]) -> T:
        record.sqlmodel_update(dict(data))
        return self.add(record)

    def delete(self, record: T) -> None:
        self.session.delete(record)
        self.session.flush()
