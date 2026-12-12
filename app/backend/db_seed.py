"""Laadt de v1-data uit ``legacy/data/*.json`` in een lege database.

Draait bij elke start vanuit ``init_db()``, maar doet alleen iets als alle
domeintabellen leeg zijn. Alles gaat in één transactie: of alle tabellen
worden gevuld, of geen enkele.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Enum, Integer, String, insert, text
from sqlalchemy.sql.sqltypes import DateTime
from sqlmodel import Session, func, select

from app.backend.models import (
    Client,
    Inventory,
    Item,
    ItemGroup,
    ItemLine,
    ItemType,
    Location,
    Order,
    OrderItem,
    Shipment,
    ShipmentItem,
    Supplier,
    Transfer,
    TransferItem,
    Warehouse,
)
from app.core.logger import get_logger

logger = get_logger("seed")

# app/backend/db_seed.py -> projectroot (lokaal de repo, in de container /code).
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "legacy" / "data"

# Volgorde = foreign-key-volgorde: een tabel komt na de tabellen waar hij naar verwijst.
TABLES: dict[str, type] = {
    "warehouse": Warehouse,
    "client": Client,
    "item_group": ItemGroup,
    "item_line": ItemLine,
    "item_type": ItemType,
    "supplier": Supplier,
    "item": Item,
    "location": Location,
    "inventory": Inventory,
    "order": Order,
    "order_item": OrderItem,
    "shipment": Shipment,
    "shipment_item": ShipmentItem,
    "transfer": Transfer,
    "transfer_item": TransferItem,
}

# v1-veldnaam -> v2-kolomnaam, per bestand.
RENAMES: dict[str, dict[str, str]] = {
    "item": {"code": "item_code", "min_purchase_qty": "min_purchase_quantity"},
    "supplier": {"phone_number": "contact_phone"},
}

# Willekeurige vaste sleutel voor pg_advisory_xact_lock: voorkomt dat twee
# workers die tegelijk opstarten allebei gaan seeden.
_ADVISORY_LOCK_KEY = 81_0001


def _convert(value: Any, column) -> Any:
    """Zet een JSON-waarde om naar wat de kolom verwacht."""
    if value is None:
        return None
    col_type = column.type
    if isinstance(col_type, DateTime) and isinstance(value, str):
        return datetime.fromisoformat(value)
    if isinstance(col_type, Enum) and col_type.enum_class is not None:
        return col_type.enum_class(value)
    # SQLModel gebruikt AutoString (een TypeDecorator), dus naar impl kijken.
    if isinstance(getattr(col_type, "impl", col_type), String) and not isinstance(
        value, str
    ):
        return str(value)
    return value


def load_rows(file_name: str, table_class: type, data_dir: Path) -> list[dict]:
    """Leest één JSON-bestand en geeft rijen terug die passen op de tabel."""
    with open(data_dir / f"{file_name}.json", encoding="utf-8") as file:
        data = json.load(file)

    columns = {c.name: c for c in table_class.__table__.columns}
    renames = RENAMES.get(file_name, {})
    dropped: set[str] = set()
    rows = []
    for record in data:
        row = {}
        for key, value in record.items():
            name = renames.get(key, key)
            if name not in columns:
                dropped.add(key)
                continue
            row[name] = _convert(value, columns[name])
        rows.append(row)

    if dropped:
        logger.warning(
            "%s: velden zonder kolom in het v2-model genegeerd: %s",
            file_name,
            ", ".join(sorted(dropped)),
        )
    return rows


def _database_is_empty(session: Session) -> bool:
    return all(
        session.exec(select(func.count()).select_from(table_class)).one() == 0
        for table_class in TABLES.values()
    )


def _reset_sequences(session: Session) -> None:
    """Zet de id-sequences achter de hoogste id, anders botst de eerste POST."""
    preparer = session.get_bind().dialect.identifier_preparer
    for table_class in TABLES.values():
        table = table_class.__table__
        pk = list(table.primary_key.columns)
        if len(pk) != 1 or not isinstance(pk[0].type, Integer):
            continue
        quoted = preparer.quote(table.name)
        session.connection().execute(
            text(
                f"SELECT setval(pg_get_serial_sequence(:table, :column), "
                f"COALESCE((SELECT MAX({preparer.quote(pk[0].name)}) FROM {quoted}), 0) + 1, false)"
            ).bindparams(table=quoted, column=pk[0].name)
        )


def seed_legacy_data(session: Session, data_dir: Path | None = None) -> bool:
    """Vult de domeintabellen uit de v1-JSON als ze allemaal leeg zijn.

    Geeft True terug als er geseed is, False als dat niet nodig of niet mogelijk was.
    """
    data_dir = Path(data_dir or DEFAULT_DATA_DIR)
    is_postgres = session.get_bind().dialect.name == "postgresql"

    if is_postgres:
        session.connection().execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": _ADVISORY_LOCK_KEY}
        )

    if not _database_is_empty(session):
        logger.info("Database bevat al data; seeden overgeslagen")
        session.rollback()
        return False

    if not data_dir.is_dir():
        logger.warning("Seed-map %s niet gevonden; seeden overgeslagen", data_dir)
        session.rollback()
        return False

    logger.info("Lege database: v1-data laden uit %s", data_dir)
    try:
        for file_name, table_class in TABLES.items():
            rows = load_rows(file_name, table_class, data_dir)
            if rows:
                session.connection().execute(insert(table_class), rows)
            logger.info("%s: %d rijen geïmporteerd", file_name, len(rows))
        if is_postgres:
            _reset_sequences(session)
        session.commit()
    except Exception:
        session.rollback()
        logger.exception("Seeden mislukt; database teruggezet naar leeg")
        raise
    return True
