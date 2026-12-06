from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.backend.flows.unit_of_work import SqlUnitOfWork, get_uow
from app.backend.flows.warehouse_flow import WarehouseFlow
from app.backend.models import WarehouseCreate, WarehouseRead, WarehouseUpdate
from app.frontend.endpoints._flow import body_schema

router = APIRouter(prefix="/warehouses", tags=["warehouses"])


def get_flow(uow: SqlUnitOfWork = Depends(get_uow)) -> WarehouseFlow:
    return WarehouseFlow(uow)


@router.get("", response_model=list[WarehouseRead])
def list_warehouses(
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: WarehouseFlow = Depends(get_flow),
):
    return flow.list(offset, limit)


@router.get("/{warehouse_id}", response_model=WarehouseRead)
def get_warehouse(warehouse_id: int, flow: WarehouseFlow = Depends(get_flow)):
    return flow.get(warehouse_id)


@router.get("/{warehouse_id}/locations", summary="Locaties in magazijn")
def list_warehouse_locations(
    warehouse_id: int,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: WarehouseFlow = Depends(get_flow),
):
    """Geef alle locaties terug die in dit magazijn liggen."""
    return flow.locations(warehouse_id, offset, limit)


@router.post(
    "",
    response_model=WarehouseRead,
    status_code=status.HTTP_201_CREATED,
    openapi_extra=body_schema(WarehouseCreate),
)
def create_warehouse(data: dict[str, Any], flow: WarehouseFlow = Depends(get_flow)):
    return flow.create(data)


@router.put(
    "/{warehouse_id}",
    response_model=WarehouseRead,
    openapi_extra=body_schema(WarehouseUpdate),
)
def update_warehouse(
    warehouse_id: int, data: dict[str, Any], flow: WarehouseFlow = Depends(get_flow)
):
    return flow.update(warehouse_id, data)


@router.delete("/{warehouse_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_warehouse(warehouse_id: int, flow: WarehouseFlow = Depends(get_flow)):
    flow.delete(warehouse_id)
