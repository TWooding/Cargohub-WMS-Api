import json
from datetime import datetime

from sqlmodel import func, select

from app.backend.db_seed import DEFAULT_DATA_DIR, TABLES, load_rows, seed_legacy_data
from app.backend.models import Item, Order, Supplier, Warehouse
from app.backend.models.database_enums import OrderStatus


def _json_count(file_name: str) -> int:
    with open(DEFAULT_DATA_DIR / f"{file_name}.json", encoding="utf-8") as f:
        return len(json.load(f))


def test_seeds_every_table_from_legacy_data(session):
    assert seed_legacy_data(session) is True

    for file_name, table_class in TABLES.items():
        count = session.exec(select(func.count()).select_from(table_class)).one()
        assert count == _json_count(file_name), file_name


def test_converts_v1_fields(session):
    seed_legacy_data(session)

    supplier = session.get(Supplier, 1)
    assert supplier.contact_phone == "+31459-606339"

    item = session.get(Item, 1)
    assert item.item_code == "ITM-000001"
    assert item.min_purchase_quantity == 24
    assert item.commodity_code == "6268604"

    order = session.get(Order, 1)
    assert order.order_status == OrderStatus.shipped
    assert isinstance(order.order_date, datetime)
    assert order.shipping_notes is None


def test_skips_when_database_has_data(session):
    session.add(
        Warehouse(
            code="X",
            name="x",
            address="x",
            city="x",
            zip_code="x",
            province="x",
            country="x",
            contact_name="x",
            contact_phone="x",
            contact_email="x@x.nl",
        )
    )
    session.commit()

    assert seed_legacy_data(session) is False
    assert session.exec(select(func.count()).select_from(Warehouse)).one() == 1
    assert session.exec(select(func.count()).select_from(Item)).one() == 0


def test_second_run_is_a_no_op(session):
    assert seed_legacy_data(session) is True
    assert seed_legacy_data(session) is False
    assert session.exec(select(func.count()).select_from(Warehouse)).one() == 10


def test_missing_data_dir_is_skipped(session, tmp_path):
    assert seed_legacy_data(session, tmp_path / "bestaat-niet") is False


def test_unknown_fields_are_dropped(tmp_path):
    (tmp_path / "inventory.json").write_text(
        json.dumps(
            [
                {
                    "item_id": 1,
                    "location_id": 1,
                    "quantity_on_hand": 1,
                    "quantity_expected": 0,
                    "quantity_ordered": 5,
                    "quantity_allocated": 0,
                    "legacy_only_field": "x",
                }
            ]
        ),
        encoding="utf-8",
    )
    (row,) = load_rows("inventory", TABLES["inventory"], tmp_path)
    assert "legacy_only_field" not in row
    # Sinds SCRUM-146 is quantity_ordered een echte kolom en wordt hij wel geladen.
    assert row["quantity_ordered"] == 5
