"""API v1 yönlendirici paketi."""

from fastapi import APIRouter

from app.api.v1 import (
    account,
    analysis,
    auth,
    budgets,
    categories,
    dashboard,
    goals,
    health,
    imports,
    recommendations,
    reports,
    transactions,
)

router = APIRouter()
router.include_router(health.router, tags=["health"])
router.include_router(auth.router, prefix="/auth", tags=["auth"])
router.include_router(categories.router, prefix="/categories", tags=["categories"])
router.include_router(transactions.router, prefix="/transactions", tags=["transactions"])
router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
router.include_router(budgets.router, prefix="/budgets", tags=["budgets"])
router.include_router(goals.router, prefix="/goals", tags=["goals"])
router.include_router(analysis.router, prefix="/analysis", tags=["analysis"])
router.include_router(recommendations.router, prefix="/recommendations", tags=["recommendations"])
router.include_router(imports.router, prefix="/imports", tags=["imports"])
router.include_router(reports.router, prefix="/reports", tags=["reports"])
router.include_router(account.router, prefix="/account", tags=["account"])
