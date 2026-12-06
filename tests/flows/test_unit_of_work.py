import pytest
from sqlmodel import select

from app.backend.flows.unit_of_work import SqlUnitOfWork, get_uow
from app.backend.models import ItemType
from tests.fakes import FakeRepository, FakeUnitOfWork


def _names(session):
    return [t.name for t in session.exec(select(ItemType)).all()]


def test_sql_uow_reuses_repository(session):
    uow = SqlUnitOfWork(session)
    assert uow.repo(ItemType) is uow.repo(ItemType)


def test_sql_uow_commit_and_rollback(session):
    uow = SqlUnitOfWork(session)
    uow.repo(ItemType).add(ItemType(name="kept", description="d"))
    uow.commit()
    uow.repo(ItemType).add(ItemType(name="dropped", description="d"))
    uow.rollback()
    assert _names(session) == ["kept"]


def test_get_uow_rolls_back_on_exception(session):
    dependency = get_uow(session)
    uow = next(dependency)
    uow.repo(ItemType).add(ItemType(name="dropped", description="d"))
    with pytest.raises(RuntimeError):
        dependency.throw(RuntimeError("boom"))
    assert _names(session) == []


def test_get_uow_closes_cleanly(session):
    dependency = get_uow(session)
    next(dependency)
    with pytest.raises(StopIteration):
        next(dependency)


def test_fake_uow_rollback_restores_last_commit():
    repo = FakeRepository()
    uow = FakeUnitOfWork({ItemType: repo})
    repo.add(ItemType(name="kept", description="d"))
    uow.commit()
    repo.add(ItemType(name="dropped", description="d"))
    other = uow.repo(str)  # nieuwe repo na de start
    other.add(ItemType(name="x", description="d"))
    uow.rollback()
    assert [t.name for t in repo.list()] == ["kept"]
    assert other.count() == 0
    assert (uow.commits, uow.rollbacks) == (1, 1)
