from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.backend.flows.item_type_flow import ItemTypeFlow
from app.backend.flows.unit_of_work import SqlUnitOfWork, get_uow
from app.backend.models import ItemTypeCreate, ItemTypeRead, ItemTypeUpdate
from app.frontend.endpoints._flow import body_schema

router = APIRouter(prefix="/item_types", tags=["item_types"])


def get_flow(uow: SqlUnitOfWork = Depends(get_uow)) -> ItemTypeFlow:
    return ItemTypeFlow(uow)


@router.get("", response_model=list[ItemTypeRead], summary="Lijst van producttypes")
def list_item_types(
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: ItemTypeFlow = Depends(get_flow),
):
    """Geef alle producttypes terug."""
    return flow.list(offset, limit)


@router.get(
    "/{item_type_id}", response_model=ItemTypeRead, summary="Producttype ophalen"
)
def get_item_type(item_type_id: int, flow: ItemTypeFlow = Depends(get_flow)):
    """Geef één producttype terug op basis van id."""
    return flow.get(item_type_id)


@router.get("/{item_type_id}/items", summary="Items van producttype")
def list_item_type_items(
    item_type_id: int,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: ItemTypeFlow = Depends(get_flow),
):
    """Geef alle items terug die bij dit producttype horen."""
    return flow.items(item_type_id, offset, limit)


@router.post(
    "",
    response_model=ItemTypeRead,
    status_code=status.HTTP_201_CREATED,
    summary="Producttype aanmaken",
    openapi_extra=body_schema(ItemTypeCreate),
)
def create_item_type(data: dict[str, Any], flow: ItemTypeFlow = Depends(get_flow)):
    """Maak een nieuw producttype aan."""
    return flow.create(data)


@router.put(
    "/{item_type_id}",
    response_model=ItemTypeRead,
    summary="Producttype bijwerken",
    openapi_extra=body_schema(ItemTypeUpdate),
)
def update_item_type(
    item_type_id: int,
    data: dict[str, Any],
    flow: ItemTypeFlow = Depends(get_flow),
):
    """Werk een bestaand producttype bij."""
    return flow.update(item_type_id, data)


@router.delete(
    "/{item_type_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Producttype verwijderen",
)
def delete_item_type(item_type_id: int, flow: ItemTypeFlow = Depends(get_flow)):
    """Verwijder een producttype."""
    flow.delete(item_type_id)
