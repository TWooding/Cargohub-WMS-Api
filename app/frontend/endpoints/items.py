from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.backend.flows.item_flow import ItemFlow
from app.backend.flows.unit_of_work import SqlUnitOfWork, get_uow
from app.backend.models import (
    Inventory,
    ItemCreate,
    ItemInventoryTotals,
    ItemRead,
    ItemUpdate,
)
from app.frontend.endpoints._flow import body_schema

router = APIRouter(prefix="/items", tags=["items"])


def get_flow(uow: SqlUnitOfWork = Depends(get_uow)) -> ItemFlow:
    return ItemFlow(uow)


@router.get("", response_model=list[ItemRead], summary="Lijst van items")
def list_items(
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: ItemFlow = Depends(get_flow),
):
    """Geef alle items terug."""
    return flow.list(offset, limit)


@router.get("/{item_id}", response_model=ItemRead, summary="Item ophalen")
def get_item(item_id: int, flow: ItemFlow = Depends(get_flow)):
    """Geef één item terug op basis van id."""
    return flow.get(item_id)


@router.get(
    "/{item_id}/inventory",
    response_model=list[Inventory],
    summary="Voorraad van item",
)
def list_item_inventory(
    item_id: int,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: ItemFlow = Depends(get_flow),
):
    """Geef de voorraadregels van een item per locatie terug."""
    return flow.inventory(item_id, offset, limit)


@router.get(
    "/{item_id}/inventory/totals",
    response_model=ItemInventoryTotals,
    summary="Voorraadtotalen van item",
)
def get_item_inventory_totals(item_id: int, flow: ItemFlow = Depends(get_flow)):
    """Geef de voorraadtotalen van een item over alle locaties terug."""
    return flow.inventory_totals(item_id)


@router.post(
    "",
    response_model=ItemRead,
    status_code=status.HTTP_201_CREATED,
    summary="Item aanmaken",
    openapi_extra=body_schema(ItemCreate),
)
def create_item(data: dict[str, Any], flow: ItemFlow = Depends(get_flow)):
    """Maak een nieuw item aan."""
    return flow.create(data)


@router.put(
    "/{item_id}",
    response_model=ItemRead,
    summary="Item bijwerken",
    openapi_extra=body_schema(ItemUpdate),
)
def update_item(item_id: int, data: dict[str, Any], flow: ItemFlow = Depends(get_flow)):
    """Werk een bestaande item bij."""
    return flow.update(item_id, data)


@router.delete(
    "/{item_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Item verwijderen"
)
def delete_item(item_id: int, flow: ItemFlow = Depends(get_flow)):
    """Verwijder een item (soft delete)."""
    flow.delete(item_id)
