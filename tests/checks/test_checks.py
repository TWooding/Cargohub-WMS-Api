from datetime import date
from types import SimpleNamespace

import pytest

from app.backend import checks
from app.backend.checks import (
    CheckError,
    Conflict,
    InputDTO,
    InsufficientStock,
    InvalidInput,
    InvalidTransition,
    NotFound,
    ReferenceNotFound,
    UpdateDTO,
)
from tests.fakes import FakeRepository


def _rec(**kw):
    return SimpleNamespace(id=None, **kw)


@pytest.fixture
def repo():
    return FakeRepository(
        [
            _rec(code="A", warehouse_id=1),
            _rec(code="B", warehouse_id=1),
            _rec(code="A", warehouse_id=2),
        ]
    )


def _raises(exc: type[CheckError], check_id: str, status: int):
    """Context manager die check-id én statuscode controleert."""

    class _Ctx:
        def __enter__(self):
            self.ctx = pytest.raises(exc)
            self.info = self.ctx.__enter__()
            return self.info

        def __exit__(self, *args):
            handled = self.ctx.__exit__(*args)
            assert self.info.value.check_id == check_id
            assert self.info.value.status_code == status
            return handled

    return _Ctx()


# ---- exceptions -------------------------------------------------------------


@pytest.mark.parametrize(
    ("exc", "status"),
    [
        (NotFound, 404),
        (ReferenceNotFound, 422),
        (Conflict, 409),
        (InvalidInput, 422),
        (InvalidTransition, 409),
        (InsufficientStock, 409),
    ],
)
def test_exception_status_codes(exc, status):
    error = exc("CHK-XX", "boom", [{"loc": ["x"]}])
    assert isinstance(error, CheckError)
    assert error.status_code == status
    assert str(error) == error.message == "boom"
    assert error.errors == [{"loc": ["x"]}]
    assert exc("CHK-XX", "boom").errors == []


# ---- CHK-01 -----------------------------------------------------------------


def test_chk01_record_exists_by_id(repo):
    assert checks.record_exists(repo, 1).code == "A"


def test_chk01_record_exists_by_composite_key(repo):
    assert checks.record_exists(repo, code="A", warehouse_id=2).id == 3


def test_chk01_record_missing(repo):
    with _raises(NotFound, "CHK-01", 404) as info:
        checks.record_exists(repo, 99, label="Warehouse")
    assert info.value.message == "Warehouse not found"


def test_chk01_composite_key_missing(repo):
    with _raises(NotFound, "CHK-01", 404):
        checks.record_exists(repo, code="B", warehouse_id=2)


# ---- CHK-02 -----------------------------------------------------------------


def test_chk02_reference_exists(repo):
    assert checks.reference_exists(repo, 2, "warehouse_id").code == "B"


def test_chk02_empty_optional_reference(repo):
    assert checks.reference_exists(repo, None, "warehouse_id") is None


def test_chk02_reference_missing(repo):
    with _raises(ReferenceNotFound, "CHK-02", 422) as info:
        checks.reference_exists(repo, 42, "warehouse_id")
    assert info.value.errors == [{"loc": ["warehouse_id"]}]


# ---- CHK-03 -----------------------------------------------------------------


def test_chk03_unique_value(repo):
    checks.unique(repo, "code", "Z")


def test_chk03_duplicate_value(repo):
    with _raises(Conflict, "CHK-03", 409):
        checks.unique(repo, "code", "B")


def test_chk03_update_excludes_own_record(repo):
    checks.unique(repo, "code", "B", exclude_id=2)


def test_chk03_update_to_value_of_other_record(repo):
    with _raises(Conflict, "CHK-03", 409):
        checks.unique(repo, "code", "B", exclude_id=1)


def test_chk03_scoped_uniqueness(repo):
    checks.unique(repo, "code", "B", warehouse_id=2)
    with _raises(Conflict, "CHK-03", 409):
        checks.unique(repo, "code", "A", warehouse_id=2)


# ---- CHK-04 -----------------------------------------------------------------


class _Schema(InputDTO):
    name: str
    amount: int
    note: str | None = None


class _UpdateSchema(UpdateDTO):
    name: str | None = None
    amount: int | None = None


def test_chk04_valid_input():
    dto = checks.validate_schema(_Schema, {"name": "x", "amount": "3"})
    assert isinstance(dto, _Schema)
    assert dto.model_dump() == {"name": "x", "amount": 3, "note": None}


def test_chk04_dto_is_passed_through():
    dto = _Schema(name="x", amount=1)
    assert checks.validate_schema(_Schema, dto) is dto


def test_chk04_optional_field_may_be_none():
    data = {"name": "x", "amount": 1, "note": None}
    assert checks.validate_schema(_Schema, data).note is None


def test_chk04_missing_required_field():
    with _raises(InvalidInput, "CHK-04", 422) as info:
        checks.validate_schema(_Schema, {"name": "x"})
    assert info.value.errors[0]["loc"] == ("amount",)


def test_chk04_wrong_type():
    with _raises(InvalidInput, "CHK-04", 422):
        checks.validate_schema(_Schema, {"name": "x", "amount": "veel"})


def test_chk04_unknown_field():
    with _raises(InvalidInput, "CHK-04", 422) as info:
        checks.validate_schema(_Schema, {"name": "x", "amount": 1, "colour": "red"})
    assert info.value.errors[0]["loc"] == ("colour",)


def test_chk04_body_not_an_object():
    with _raises(InvalidInput, "CHK-04", 422):
        checks.validate_schema(_Schema, ["name"])


def test_chk04_required_field_blank():
    with _raises(InvalidInput, "CHK-04", 422) as info:
        checks.validate_schema(_Schema, {"name": "  ", "amount": 1})
    assert info.value.errors == [
        {"type": "empty", "loc": ("name",), "msg": "may not be empty"}
    ]


def test_chk04_update_keeps_only_sent_fields():
    dto = checks.validate_schema(_UpdateSchema, {"amount": 5})
    assert dto.changes() == {"amount": 5}


def test_chk04_update_rejects_null_and_blank():
    with _raises(InvalidInput, "CHK-04", 422) as info:
        checks.validate_schema(_UpdateSchema, {"name": "", "amount": None})
    assert sorted(e["loc"][0] for e in info.value.errors) == ["amount", "name"]


def test_chk04_enum_value():
    from enum import Enum

    class Colour(str, Enum):
        red = "red"

    class WithEnum(InputDTO):
        colour: Colour

    assert checks.validate_schema(WithEnum, {"colour": "red"}).colour == "red"
    with _raises(InvalidInput, "CHK-04", 422):
        checks.validate_schema(WithEnum, {"colour": "blue"})


# ---- CHK-05 -----------------------------------------------------------------


def test_chk05_within_bounds():
    checks.number_bounds(1, "qty", gt=0)
    checks.number_bounds(0, "qty", ge=0)
    checks.number_bounds(None, "qty", gt=0)


@pytest.mark.parametrize(
    ("value", "kw"), [(0, {"gt": 0}), (-1, {"ge": 0}), (0, {"ge": 1})]
)
def test_chk05_out_of_bounds(value, kw):
    with _raises(InvalidInput, "CHK-05", 422):
        checks.number_bounds(value, "qty", **kw)


# ---- CHK-06 -----------------------------------------------------------------


def test_chk06_unique_items():
    checks.no_duplicate_items([{"item_id": "P1"}, {"item_id": "P2"}])
    checks.no_duplicate_items([SimpleNamespace(item_id="P1")])


def test_chk06_duplicate_items():
    with _raises(InvalidInput, "CHK-06", 422) as info:
        checks.no_duplicate_items(
            [{"item_id": "P1"}, {"item_id": "P2"}, {"item_id": "P1"}]
        )
    assert "P1" in info.value.message


# ---- CHK-07 -----------------------------------------------------------------

FLOW = {"Scheduled": {"Processed"}, "Processed": set()}


def test_chk07_allowed_transition():
    checks.transition_allowed("Scheduled", "Processed", FLOW)
    checks.transition_allowed("Processed", "Processed", FLOW)


def test_chk07_forbidden_transition():
    with _raises(InvalidTransition, "CHK-07", 409):
        checks.transition_allowed("Processed", "Scheduled", FLOW)


def test_chk07_unknown_current_state():
    with _raises(InvalidTransition, "CHK-07", 409):
        checks.transition_allowed("Lost", "Scheduled", FLOW)


# ---- CHK-08 -----------------------------------------------------------------


def test_chk08_no_dependents(repo):
    checks.no_dependents(repo, "warehouse_id", 3, "locations")


def test_chk08_has_dependents(repo):
    with _raises(Conflict, "CHK-08", 409) as info:
        checks.no_dependents(repo, "warehouse_id", 1, "locations")
    assert info.value.message == "Still referenced by 2 locations"


# ---- CHK-09 -----------------------------------------------------------------


def test_chk09_strips_protected_fields():
    data = {"id": 5, "created_at": "x", "updated_at": "y", "name": "n"}
    assert checks.strip_protected(data) == {"name": "n"}
    assert data["id"] == 5  # origineel blijft ongewijzigd


def test_chk09_dto_ignores_protected_fields():
    dto = _Schema.model_validate({"id": 5, "created_at": "x", "name": "n", "amount": 1})
    assert dto.model_dump() == {"name": "n", "amount": 1, "note": None}
    assert _UpdateSchema.model_validate({"id": 5, "updated_at": "x"}).changes() == {}


def test_chk09_without_protected_fields_is_unchanged():
    assert checks.strip_protected({"name": "n"}) == {"name": "n"}


# ---- CHK-10 -----------------------------------------------------------------


def test_chk10_enough_stock():
    checks.sufficient_stock(on_hand=10, allocated=4, requested=6)


def test_chk10_insufficient_stock():
    with _raises(InsufficientStock, "CHK-10", 409):
        checks.sufficient_stock(on_hand=10, allocated=4, requested=7)


# ---- CHK-11 -----------------------------------------------------------------


@pytest.mark.parametrize(
    "phone",
    ["(078) 0013363", "(078)-0013363", "+31-6123456", "+31(0)10 1234567", "0612345678"],
)
def test_chk11_valid_contact(phone):
    checks.contact_format(email="a.b@example.net", zip_code="4002 AS", phone=phone)
    checks.contact_format(zip_code="4002AS")
    checks.contact_format()


@pytest.mark.parametrize(
    ("kw", "field"),
    [
        ({"email": "geen-mail"}, "email"),
        ({"email": "a@b"}, "email"),
        ({"zip_code": "12345"}, "zip_code"),
        ({"zip_code": "AB 1234"}, "zip_code"),
        ({"phone": "bel me"}, "phone"),
        ({"phone": "123"}, "phone"),
    ],
)
def test_chk11_invalid_contact(kw, field):
    with _raises(InvalidInput, "CHK-11", 422) as info:
        checks.contact_format(**kw)
    assert info.value.errors[0]["loc"] == [field]


def test_chk11_reports_all_invalid_fields():
    with _raises(InvalidInput, "CHK-11", 422) as info:
        checks.contact_format(email="x", zip_code="y", phone="z")
    assert len(info.value.errors) == 3


# ---- CHK-12 -----------------------------------------------------------------


def test_chk12_fields_differ():
    checks.fields_differ(1, 2, ("from_location", "to_location"))


def test_chk12_fields_equal():
    with _raises(InvalidInput, "CHK-12", 422):
        checks.fields_differ(1, 1, ("from_location", "to_location"))


# ---- CHK-13 -----------------------------------------------------------------


def test_chk13_dates_in_order():
    names = ("order_date", "request_date")
    checks.date_order(date(2026, 1, 1), date(2026, 1, 1), names)
    checks.date_order(date(2026, 1, 1), date(2026, 2, 1), names)
    checks.date_order(None, date(2026, 2, 1), names)


def test_chk13_dates_out_of_order():
    with _raises(InvalidInput, "CHK-13", 422):
        checks.date_order(
            date(2026, 2, 1), date(2026, 1, 1), ("order_date", "request_date")
        )
