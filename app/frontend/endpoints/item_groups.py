from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.backend.flows.category_flow import ItemGroupFlow
from app.backend.flows.unit_of_work import SqlUnitOfWork, get_uow
from app.backend.models import ItemGroupCreate, ItemGroupRead, ItemGroupUpdate
from app.frontend.endpoints._flow import body_schema

router = APIRouter(prefix="/item_groups", tags=["item_groups"])


def get_flow(uow: SqlUnitOfWork = Depends(get_uow)) -> ItemGroupFlow:
    return ItemGroupFlow(uow)


@router.get("", response_model=list[ItemGroupRead], summary="Lijst van productgroepen")
def list_item_groups(
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: ItemGroupFlow = Depends(get_flow),
):
    """Geef alle productgroepen terug."""
    return flow.list(offset, limit)


@router.get(
    "/{item_group_id}", response_model=ItemGroupRead, summary="Productgroep ophalen"
)
def get_item_group(item_group_id: int, flow: ItemGroupFlow = Depends(get_flow)):
    """Geef één productgroep terug op basis van id."""
    return flow.get(item_group_id)


@router.get("/{item_group_id}/items", summary="Items in productgroep")
def list_item_group_items(
    item_group_id: int,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: ItemGroupFlow = Depends(get_flow),
):
    """Geef alle items terug die bij deze productgroep horen."""
    return flow.items(item_group_id, offset, limit)


@router.post(
    "",
    response_model=ItemGroupRead,
    status_code=status.HTTP_201_CREATED,
    summary="Productgroep aanmaken",
    openapi_extra=body_schema(ItemGroupCreate),
)
def create_item_group(data: dict[str, Any], flow: ItemGroupFlow = Depends(get_flow)):
    """Maak een nieuwe productgroep aan."""
    return flow.create(data)


@router.put(
    "/{item_group_id}",
    response_model=ItemGroupRead,
    summary="Productgroep bijwerken",
    openapi_extra=body_schema(ItemGroupUpdate),
)
def update_item_group(
    item_group_id: int,
    data: dict[str, Any],
    flow: ItemGroupFlow = Depends(get_flow),
):
    """Werk een bestaande productgroep bij."""
    return flow.update(item_group_id, data)


@router.delete(
    "/{item_group_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Productgroep verwijderen",
)
def delete_item_group(item_group_id: int, flow: ItemGroupFlow = Depends(get_flow)):
    """Verwijder een productgroep."""
    flow.delete(item_group_id)
