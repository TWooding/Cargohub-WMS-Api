"""Architectuurtest (SCRUM-146): voorraad wordt alleen via ``StockService`` gemuteerd.

Orders-, shipments- en transfer-flows mogen het model ``Inventory`` niet zelf
gebruiken; ze roepen ``StockService.move/allocate/order`` aan. Deze test faalt
zodra een ander bestand in ``app/`` ``Inventory`` importeert of aanspreekt.
"""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"

ALLOWED = {
    "backend/models/__init__.py",
    "backend/models/inventory.py",
    "backend/services/stock_service.py",  # alle voorraadmutaties
    "backend/flows/inventory_flow.py",  # beheer van voorraadregels (CRUD)
    "backend/db_seed.py",  # eenmalig laden van v1-data
}


def _uses_inventory(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "Inventory":
            return True
        if isinstance(node, ast.ImportFrom) and any(
            alias.name == "Inventory" for alias in node.names
        ):
            return True
    return False


def test_only_stock_service_and_inventory_flow_touch_inventory():
    offenders = [
        str(path.relative_to(APP))
        for path in sorted(APP.rglob("*.py"))
        if str(path.relative_to(APP)) not in ALLOWED
        and _uses_inventory(ast.parse(path.read_text()))
    ]
    assert offenders == [], f"Gebruik StockService i.p.v. Inventory in: {offenders}"
