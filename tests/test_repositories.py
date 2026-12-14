import pytest

from app.backend.models import Warehouse
from app.backend.repositories import SqlRepository
from tests.fakes import FakeRepository


def _warehouse(code: str, city: str = "Rotterdam") -> Warehouse:
    return Warehouse(
        code=code,
        name=f"Hub {code}",
        address="Straat 1",
        city=city,
        zip_code="1234 AB",
        province="Zuid-Holland",
        country="NL",
        contact_name="Jan",
        contact_phone="010 1234567",
        contact_email="jan@example.com",
    )


@pytest.fixture(params=["sql", "fake"])
def repo(request, session):
    if request.param == "sql":
        return SqlRepository(session, Warehouse)
    return FakeRepository()


def test_add_get_and_find(repo):
    added = repo.add(_warehouse("A1"))
    assert added.id is not None
    assert repo.get(added.id).code == "A1"
    assert repo.find_one(code="A1").id == added.id
    assert repo.find_one(code="nope") is None
    assert repo.get(9999) is None


def test_list_count_and_filters(repo):
    for code, city in [("A1", "Delft"), ("A2", "Delft"), ("A3", "Gouda")]:
        repo.add(_warehouse(code, city))
    assert [w.code for w in repo.list()] == ["A1", "A2", "A3"]
    assert [w.code for w in repo.list(offset=1, limit=1)] == ["A2"]
    assert [w.code for w in repo.list(city="Delft")] == ["A1", "A2"]
    assert repo.count() == 3
    assert repo.count(city="Gouda") == 1


def test_update_and_delete(repo):
    record = repo.add(_warehouse("A1"))
    repo.update(record, {"city": "Leiden"})
    assert repo.get(record.id).city == "Leiden"
    repo.delete(record)
    assert repo.get(record.id) is None
    assert repo.count() == 0


def test_fake_snapshot_restore():
    repo = FakeRepository([_warehouse("A1")])
    state = repo.snapshot()
    repo.add(_warehouse("A2"))
    repo.update(repo.get(1), {"city": "Leiden"})
    repo.restore(state)
    assert repo.count() == 1
    assert repo.get(1).city == "Rotterdam"
