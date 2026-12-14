from typing import Any

from fastapi import APIRouter, Depends, Query, Response, status

from app.backend.flows.inventory_flow import InventoryFlow
from app.backend.flows.unit_of_work import SqlUnitOfWork, get_uow
from app.backend.models import InventoryCreate, InventoryRead, InventoryUpdate
from app.frontend.endpoints._flow import body_schema

router = APIRouter(prefix="/inventories", tags=["inventories"])

# Voorraadregels hebben een samengestelde sleutel (item_id, location_id);
# de routes op één regel gebruiken daarom beide sleutels (SCRUM-97).
KEY = "/{item_id}/{location_id}"


def get_flow(uow: SqlUnitOfWork = Depends(get_uow)) -> InventoryFlow:
    return InventoryFlow(uow)


@router.get("", response_model=list[InventoryRead], summary="Lijst van voorraadregels")
def list_inventories(
    item_id: int | None = Query(None),
    location_id: int | None = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: InventoryFlow = Depends(get_flow),
):
    """Geef voorraadregels (item per locatie) terug, optioneel gefilterd op item of locatie."""
    filters = {
        k: v
        for k, v in {"item_id": item_id, "location_id": location_id}.items()
        if v is not None
    }
    return flow.list(offset, limit, **filters)


@router.post(
    "",
    response_model=InventoryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Voorraadregel aanmaken of bijwerken",
    openapi_extra=body_schema(InventoryCreate),
    responses={200: {"description": "Bestaande regel bijgewerkt"}},
)
def create_inventory(
    data: dict[str, Any], response: Response, flow: InventoryFlow = Depends(get_flow)
):
    """Upsert op item_id + location_id: 201 bij een nieuwe regel, 200 bij bijwerken."""
    record, created = flow.upsert(data)
    if not created:
        response.status_code = status.HTTP_200_OK
    return record


@router.get(KEY, response_model=InventoryRead, summary="Voorraadregel ophalen")
def get_inventory(
    item_id: int, location_id: int, flow: InventoryFlow = Depends(get_flow)
):
    """Geef de voorraadregel van één item op één locatie terug."""
    return flow.get(item_id, location_id)


@router.put(
    KEY,
    response_model=InventoryRead,
    summary="Voorraadregel corrigeren",
    openapi_extra=body_schema(InventoryUpdate),
)
def update_inventory(
    item_id: int,
    location_id: int,
    data: dict[str, Any],
    flow: InventoryFlow = Depends(get_flow),
):
    """Corrigeer de aantallen van een voorraadregel; geen enkel aantal mag negatief zijn."""
    return flow.update(item_id, location_id, data)


@router.delete(
    KEY, status_code=status.HTTP_204_NO_CONTENT, summary="Voorraadregel verwijderen"
)
def delete_inventory(
    item_id: int, location_id: int, flow: InventoryFlow = Depends(get_flow)
):
    """Verwijder een voorraadregel; kan alleen als quantity_on_hand 0 is."""
    flow.delete(item_id, location_id)
