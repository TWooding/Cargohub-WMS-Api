from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.backend.flows.category_flow import ItemLineFlow
from app.backend.flows.unit_of_work import SqlUnitOfWork, get_uow
from app.backend.models import ItemLineCreate, ItemLineRead, ItemLineUpdate
from app.frontend.endpoints._flow import body_schema

router = APIRouter(prefix="/item_lines", tags=["item_lines"])


def get_flow(uow: SqlUnitOfWork = Depends(get_uow)) -> ItemLineFlow:
    return ItemLineFlow(uow)


@router.get("", response_model=list[ItemLineRead], summary="Lijst van productlijnen")
def list_item_lines(
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: ItemLineFlow = Depends(get_flow),
):
    """Geef alle productlijnen terug."""
    return flow.list(offset, limit)


@router.get(
    "/{item_line_id}", response_model=ItemLineRead, summary="Productlijn ophalen"
)
def get_item_line(item_line_id: int, flow: ItemLineFlow = Depends(get_flow)):
    """Geef één productlijn terug op basis van id."""
    return flow.get(item_line_id)


@router.get("/{item_line_id}/items", summary="Items in productlijn")
def list_item_line_items(
    item_line_id: int,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: ItemLineFlow = Depends(get_flow),
):
    """Geef alle items terug die bij deze productlijn horen."""
    return flow.items(item_line_id, offset, limit)


@router.post(
    "",
    response_model=ItemLineRead,
    status_code=status.HTTP_201_CREATED,
    summary="Productlijn aanmaken",
    openapi_extra=body_schema(ItemLineCreate),
)
def create_item_line(data: dict[str, Any], flow: ItemLineFlow = Depends(get_flow)):
    """Maak een nieuwe productlijn aan."""
    return flow.create(data)


@router.put(
    "/{item_line_id}",
    response_model=ItemLineRead,
    summary="Productlijn bijwerken",
    openapi_extra=body_schema(ItemLineUpdate),
)
def update_item_line(
    item_line_id: int,
    data: dict[str, Any],
    flow: ItemLineFlow = Depends(get_flow),
):
    """Werk een bestaande productlijn bij."""
    return flow.update(item_line_id, data)


@router.delete(
    "/{item_line_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Productlijn verwijderen",
)
def delete_item_line(item_line_id: int, flow: ItemLineFlow = Depends(get_flow)):
    """Verwijder een productlijn."""
    flow.delete(item_line_id)
