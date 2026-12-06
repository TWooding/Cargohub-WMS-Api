"""Basis-flow: elke model-flow doorloopt dezelfde stappen van endpoint naar database.

1. Input valideren (CHK-09 beschermde velden, CHK-04 schema)
2. Bestaan controleren (CHK-01) bij update/delete
3. Model-specifieke checks (hooks ``check_*``)
4. Wijziging uitvoeren via de repository
5. Neveneffecten (hook ``after_write``) en audit (hook ``audit``)
6. Commit; bij elke fout in stap 1-6 rollback
7. Resultaat teruggeven aan het endpoint
"""

from collections.abc import Callable, Mapping
from typing import Any, ClassVar, Generic, TypeVar

from pydantic import BaseModel
from sqlmodel import SQLModel

from app.backend.checks import record_exists, strip_protected, validate_schema
from app.backend.flows.unit_of_work import UnitOfWork
from app.core.logger import get_logger

M = TypeVar("M", bound=SQLModel)
R = TypeVar("R")


class BaseFlow(Generic[M]):
    model: ClassVar[type[SQLModel]]
    create_schema: ClassVar[type[BaseModel]]
    update_schema: ClassVar[type[BaseModel]]
    label: ClassVar[str] = "Record"

    def __init__(self, uow: UnitOfWork):
        self.uow = uow
        self.repo = uow.repo(self.model)
        self.log = get_logger(f"flow.{type(self).__name__}")

    # ---- lezen -------------------------------------------------------------

    def get(self, record_id: int) -> M:
        return record_exists(self.repo, record_id, self.label)

    def list(self, offset: int = 0, limit: int = 100, **filters: Any) -> list[M]:
        return self.repo.list(offset, limit, **filters)

    # ---- schrijven ---------------------------------------------------------

    def create(self, data: Mapping[str, Any]) -> M:
        def run() -> M:
            values = validate_schema(self.create_schema, strip_protected(data))
            self.check_create(values)
            record = self.repo.add(self.model.model_validate(values))
            self._after("create", record)
            return record

        return self._transaction("create", run)

    def update(self, record_id: int, data: Mapping[str, Any]) -> M:
        def run() -> M:
            values = validate_schema(
                self.update_schema, strip_protected(data), partial=True
            )
            record = self.get(record_id)
            self.check_update(record, values)
            record = self.repo.update(record, values)
            self._after("update", record)
            return record

        return self._transaction("update", run)

    def delete(self, record_id: int) -> None:
        def run() -> None:
            record = self.get(record_id)
            self.check_delete(record)
            self.repo.delete(record)
            self._after("delete", record)

        self._transaction("delete", run)

    # ---- hooks voor subklassen ----------------------------------------------

    def check_create(self, values: dict[str, Any]) -> None:
        """Stap 3 bij create: model-specifieke checks uit de check-bibliotheek."""

    def check_update(self, record: M, values: dict[str, Any]) -> None:
        """Stap 3 bij update: ``values`` bevat alleen de meegestuurde velden."""

    def check_delete(self, record: M) -> None:
        """Stap 3 bij delete, bv. CHK-08 geen afhankelijke records."""

    def after_write(self, action: str, record: M) -> None:
        """Stap 5: neveneffecten binnen dezelfde transactie (bv. voorraad bijwerken)."""

    def audit(self, action: str, record: M) -> None:
        """Stap 5: plek voor het audit log (SCRUM-132), in dezelfde transactie."""

    # ---- intern ------------------------------------------------------------

    def _after(self, action: str, record: M) -> None:
        self.after_write(action, record)
        self.audit(action, record)

    def _transaction(self, action: str, run: Callable[[], R]) -> R:
        try:
            result = run()
            self.uow.commit()
        except Exception as exc:
            self.uow.rollback()
            self.log.info("%s %s rolled back: %s", action, self.label, exc)
            raise
        self.log.info("%s %s committed", action, self.label)
        return result
