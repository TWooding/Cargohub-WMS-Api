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


def test_add_assigns_id(repo):
    assert repo.add(_warehouse("A1")).id is not None


def test_get_returns_record(repo):
    added = repo.add(_warehouse("A1"))
    assert repo.get(added.id).code == "A1"


def test_get_unknown_id_returns_none(repo):
    assert repo.get(9999) is None


def test_find_one_returns_match(repo):
    added = repo.add(_warehouse("A1"))
    assert repo.find_one(code="A1").id == added.id


def test_find_one_without_match_returns_none(repo):
    repo.add(_warehouse("A1"))
    assert repo.find_one(code="nope") is None


def test_list_count_and_filters(repo):
    for code, city in [("A1", "Delft"), ("A2", "Delft"), ("A3", "Gouda")]:
        repo.add(_warehouse(code, city))
    assert [w.code for w in repo.list()] == ["A1", "A2", "A3"]
    assert [w.code for w in repo.list(offset=1, limit=1)] == ["A2"]
    assert [w.code for w in repo.list(city="Delft")] == ["A1", "A2"]
    assert repo.count() == 3
    assert repo.count(city="Gouda") == 1


def test_update_changes_field(repo):
    record = repo.add(_warehouse("A1"))
    repo.update(record, {"city": "Leiden"})
    assert repo.get(record.id).city == "Leiden"


def test_deleted_record_is_gone(repo):
    record = repo.add(_warehouse("A1"))
    repo.delete(record)
    assert repo.get(record.id) is None


def test_delete_lowers_count(repo):
    record = repo.add(_warehouse("A1"))
    repo.delete(record)
    assert repo.count() == 0


def test_fake_snapshot_restore():
    repo = FakeRepository([_warehouse("A1")])
    state = repo.snapshot()
    repo.add(_warehouse("A2"))
    repo.update(repo.get(1), {"city": "Leiden"})
    repo.restore(state)
    assert repo.count() == 1
    assert repo.get(1).city == "Rotterdam"
