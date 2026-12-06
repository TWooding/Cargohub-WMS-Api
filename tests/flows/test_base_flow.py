import logging

import pytest

from app.backend.checks import Conflict, InputDTO, InvalidInput, NotFound, UpdateDTO
from app.backend.flows.base import BaseFlow
from app.backend.models import ItemType, ItemTypeRead
from tests.fakes import FakeRepository, FakeUnitOfWork


class _Create(InputDTO):
    name: str
    description: str


class _Update(UpdateDTO):
    name: str | None = None
    description: str | None = None


class Boom(Exception):
    pass


class RecordingFlow(BaseFlow[ItemType, ItemTypeRead]):
    """Flow die elke hook registreert en op verzoek in een stap laat falen."""

    model = ItemType
    create_schema = _Create
    update_schema = _Update
    read_schema = ItemTypeRead
    label = "Item type"

    def __init__(self, uow, fail_in: str | None = None):
        super().__init__(uow)
        self.calls: list[str] = []
        self.fail_in = fail_in

    def _hit(self, step: str) -> None:
        self.calls.append(step)
        if step == self.fail_in:
            raise Boom(step)

    def check_create(self, values):
        self._hit("check_create")

    def check_update(self, record, values):
        self._hit("check_update")

    def check_delete(self, record):
        self._hit("check_delete")

    def after_write(self, action, record):
        self._hit(f"after_{action}")

    def audit(self, action, record):
        self._hit(f"audit_{action}")


@pytest.fixture
def repo():
    return FakeRepository([ItemType(name="Single", description="tier 1")])


@pytest.fixture
def uow(repo):
    return FakeUnitOfWork({ItemType: repo})


def _state(repo):
    return [(t.id, t.name, t.description) for t in repo.list()]


# ---- happy path -------------------------------------------------------------


def test_create_runs_all_steps_and_commits(uow, repo):
    flow = RecordingFlow(uow)
    record = flow.create({"name": "Multipack", "description": "tier 2"})
    assert isinstance(record, ItemTypeRead)
    assert record.id == 2
    assert repo.get(2).name == "Multipack"
    assert flow.calls == ["check_create", "after_create", "audit_create"]
    assert (uow.commits, uow.rollbacks) == (1, 0)


def test_update_runs_all_steps_and_commits(uow, repo):
    flow = RecordingFlow(uow)
    record = flow.update(1, {"description": "new"})
    assert (record.name, record.description) == ("Single", "new")
    assert flow.calls == ["check_update", "after_update", "audit_update"]
    assert uow.commits == 1


def test_delete_runs_all_steps_and_commits(uow, repo):
    flow = RecordingFlow(uow)
    assert flow.delete(1) is None
    assert repo.count() == 0
    assert flow.calls == ["check_delete", "after_delete", "audit_delete"]
    assert uow.commits == 1


def test_create_and_update_accept_dtos(uow, repo):
    flow = RecordingFlow(uow)
    created = flow.create(_Create(name="Box", description="d"))
    updated = flow.update(created.id, _Update(description="new"))
    assert (updated.name, updated.description) == ("Box", "new")


def test_get_and_list(uow, repo):
    flow = RecordingFlow(uow)
    repo.add(ItemType(name="Pallet", description="tier 3"))
    assert isinstance(flow.get(1), ItemTypeRead)
    assert all(isinstance(t, ItemTypeRead) for t in flow.list())
    assert flow.get(1).name == "Single"
    assert [t.name for t in flow.list()] == ["Single", "Pallet"]
    assert [t.name for t in flow.list(offset=1, limit=5)] == ["Pallet"]
    assert [t.name for t in flow.list(name="Pallet")] == ["Pallet"]
    assert uow.commits == 0


def test_default_hooks_are_noops(uow, repo):
    class Plain(BaseFlow[ItemType, ItemTypeRead]):
        model = ItemType
        create_schema = _Create
        update_schema = _Update
        read_schema = ItemTypeRead

    flow = Plain(uow)
    created = flow.create({"name": "Box", "description": "d"})
    flow.update(created.id, {"name": "Crate"})
    flow.delete(created.id)
    assert _state(repo) == [(1, "Single", "tier 1")]
    assert uow.commits == 3


# ---- stap 1: input ----------------------------------------------------------


def test_create_ignores_protected_fields(uow, repo):
    data = {"id": 99, "created_at": "x", "name": "Box", "description": "d"}
    record = RecordingFlow(uow).create(data)
    assert record.id == 2
    assert repo.get(99) is None


def test_update_ignores_protected_fields(uow, repo):
    RecordingFlow(uow).update(1, {"id": 50, "updated_at": "x", "name": "One"})
    assert _state(repo) == [(1, "One", "tier 1")]


@pytest.mark.parametrize(
    "data",
    [
        {"name": "Box"},  # verplicht veld ontbreekt
        {"name": "Box", "description": "d", "colour": "red"},  # onbekend veld
        {"name": " ", "description": "d"},  # leeg
        {"name": 5, "description": "d"},  # verkeerd type
    ],
)
def test_create_invalid_input_rolls_back(uow, repo, data):
    flow = RecordingFlow(uow)
    with pytest.raises(InvalidInput):
        flow.create(data)
    assert flow.calls == []
    assert _state(repo) == [(1, "Single", "tier 1")]
    assert (uow.commits, uow.rollbacks) == (0, 1)


@pytest.mark.parametrize("data", [{"name": None}, {"colour": "red"}, {"name": ""}])
def test_update_invalid_input_rolls_back(uow, repo, data):
    flow = RecordingFlow(uow)
    with pytest.raises(InvalidInput):
        flow.update(1, data)
    assert flow.calls == []
    assert _state(repo) == [(1, "Single", "tier 1")]
    assert uow.rollbacks == 1


# ---- stap 2: bestaan --------------------------------------------------------


def test_get_unknown_id(uow):
    with pytest.raises(NotFound) as info:
        RecordingFlow(uow).get(99)
    assert info.value.message == "Item type not found"


@pytest.mark.parametrize("action", ["update", "delete"])
def test_unknown_id_rolls_back(uow, repo, action):
    flow = RecordingFlow(uow)
    with pytest.raises(NotFound):
        if action == "update":
            flow.update(99, {"name": "x"})
        else:
            flow.delete(99)
    assert flow.calls == []
    assert (uow.commits, uow.rollbacks) == (0, 1)


# ---- stap 3-5: fout in elke stap laat de data ongewijzigd ------------------

STEPS = {
    "create": ["check_create", "after_create", "audit_create"],
    "update": ["check_update", "after_update", "audit_update"],
    "delete": ["check_delete", "after_delete", "audit_delete"],
}


def _run(flow, action):
    if action == "create":
        return flow.create({"name": "Box", "description": "d"})
    if action == "update":
        return flow.update(1, {"name": "Changed"})
    return flow.delete(1)


@pytest.mark.parametrize(
    ("action", "step"), [(a, s) for a, steps in STEPS.items() for s in steps]
)
def test_failure_in_step_rolls_back(uow, repo, action, step):
    flow = RecordingFlow(uow, fail_in=step)
    with pytest.raises(Boom):
        _run(flow, action)
    assert flow.calls == STEPS[action][: STEPS[action].index(step) + 1]
    assert _state(repo) == [(1, "Single", "tier 1")]
    assert (uow.commits, uow.rollbacks) == (0, 1)


def test_check_error_from_library_rolls_back(uow, repo):
    class Strict(RecordingFlow):
        def check_create(self, values):
            raise Conflict("CHK-03", "name already exists")

    with pytest.raises(Conflict):
        Strict(uow).create({"name": "Box", "description": "d"})
    assert repo.count() == 1
    assert uow.rollbacks == 1


# ---- stap 6: commit ---------------------------------------------------------


def test_failing_commit_rolls_back(uow, repo):
    def broken_commit():
        raise Boom("commit")

    uow.commit = broken_commit
    with pytest.raises(Boom):
        RecordingFlow(uow).create({"name": "Box", "description": "d"})
    assert _state(repo) == [(1, "Single", "tier 1")]
    assert uow.rollbacks == 1


# ---- logging ----------------------------------------------------------------


def test_logs_commit_and_rollback(uow, caplog):
    caplog.set_level(logging.INFO, logger="cargohub")
    flow = RecordingFlow(uow)
    flow.create({"name": "Box", "description": "d"})
    with pytest.raises(NotFound):
        flow.delete(99)
    names = {r.name for r in caplog.records}
    assert names == {"cargohub.flow.RecordingFlow"}
    messages = [r.getMessage() for r in caplog.records]
    assert messages[0] == "create Item type committed"
    assert messages[1].startswith("delete Item type rolled back")
