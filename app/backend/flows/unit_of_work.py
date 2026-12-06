"""Unit of work: één databasetransactie per request."""

from collections.abc import Iterator
from typing import Any, Protocol

from fastapi import Depends
from sqlmodel import Session

from app.backend.database import get_session
from app.backend.repositories import Repository, SqlRepository


class UnitOfWork(Protocol):
    def repo(self, model: type[Any]) -> Repository: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


class SqlUnitOfWork:
    """Alle repositories delen één sessie; alleen ``commit`` maakt wijzigingen definitief."""

    def __init__(self, session: Session):
        self.session = session
        self._repos: dict[type, SqlRepository] = {}

    def repo(self, model: type[Any]) -> SqlRepository:
        if model not in self._repos:
            self._repos[model] = SqlRepository(self.session, model)
        return self._repos[model]

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()


def get_uow(session: Session = Depends(get_session)) -> Iterator[SqlUnitOfWork]:
    """FastAPI-dependency: rolt terug als de request met een exception eindigt."""
    uow = SqlUnitOfWork(session)
    try:
        yield uow
    except Exception:
        uow.rollback()
        raise
