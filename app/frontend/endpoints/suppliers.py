from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.backend.flows.supplier_flow import SupplierFlow
from app.backend.flows.unit_of_work import SqlUnitOfWork, get_uow
from app.backend.models import SupplierCreate, SupplierRead, SupplierUpdate
from app.frontend.endpoints._flow import body_schema

router = APIRouter(prefix="/suppliers", tags=["suppliers"])


def get_flow(uow: SqlUnitOfWork = Depends(get_uow)) -> SupplierFlow:
    return SupplierFlow(uow)


@router.get("", response_model=list[SupplierRead], summary="Lijst van leveranciers")
def list_suppliers(
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: SupplierFlow = Depends(get_flow),
):
    """Geef alle leveranciers terug."""
    return flow.list(offset, limit)


@router.get(
    "/{supplier_id}", response_model=SupplierRead, summary="Leverancier ophalen"
)
def get_supplier(supplier_id: int, flow: SupplierFlow = Depends(get_flow)):
    """Geef één leverancier terug op basis van id."""
    return flow.get(supplier_id)


@router.get("/{supplier_id}/items", summary="Items van leverancier")
def list_supplier_items(
    supplier_id: int,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    flow: SupplierFlow = Depends(get_flow),
):
    """Geef alle items terug die door deze leverancier geleverd worden."""
    return flow.items(supplier_id, offset, limit)


@router.post(
    "",
    response_model=SupplierRead,
    status_code=status.HTTP_201_CREATED,
    summary="Leverancier aanmaken",
    openapi_extra=body_schema(SupplierCreate),
)
def create_supplier(data: dict[str, Any], flow: SupplierFlow = Depends(get_flow)):
    """Maak een nieuwe leverancier aan."""
    return flow.create(data)


@router.put(
    "/{supplier_id}",
    response_model=SupplierRead,
    summary="Leverancier bijwerken",
    openapi_extra=body_schema(SupplierUpdate),
)
def update_supplier(
    supplier_id: int, data: dict[str, Any], flow: SupplierFlow = Depends(get_flow)
):
    """Werk een bestaande leverancier bij."""
    return flow.update(supplier_id, data)


@router.delete(
    "/{supplier_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Leverancier verwijderen",
)
def delete_supplier(supplier_id: int, flow: SupplierFlow = Depends(get_flow)):
    """Verwijder een leverancier."""
    flow.delete(supplier_id)
