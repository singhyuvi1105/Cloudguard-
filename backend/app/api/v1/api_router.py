from fastapi import APIRouter

from app.api.v1.endpoints import (
    analytics,
    anomalies,
    auth,
    cloud_accounts,
    dashboard,
    forecasts,
    governance,
    health,
    imports,
    orgs,
    recommendations,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(orgs.router)
api_router.include_router(cloud_accounts.router)
api_router.include_router(imports.router)
api_router.include_router(dashboard.router)
api_router.include_router(analytics.router)
api_router.include_router(anomalies.router)
api_router.include_router(forecasts.router)
api_router.include_router(recommendations.router)
api_router.include_router(governance.router)
