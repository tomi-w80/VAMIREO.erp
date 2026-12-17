"""Schnittstelle von VAMIREO.erp unter /api/erp/v1 (API-002, E-06)."""

from fastapi import APIRouter

from app.api.erp import (
    batches,
    boms,
    catalogs,
    dashboard,
    deliveries,
    fibu,
    forms,
    imports,
    inventory,
    invoices,
    items,
    labels,
    mail_texts,
    partners,
    planning,
    production,
    purchase,
    returns,
    roasting,
    sales,
    sales_orders,
    stock,
    warehouses,
    work_groups,
)

router = APIRouter(prefix="/erp/v1")
for module in (
    batches,
    boms,
    catalogs,
    dashboard,
    deliveries,
    fibu,
    forms,
    imports,
    inventory,
    invoices,
    items,
    labels,
    mail_texts,
    partners,
    planning,
    production,
    purchase,
    returns,
    roasting,
    sales,
    sales_orders,
    stock,
    warehouses,
    work_groups,
):
    router.include_router(module.router)
