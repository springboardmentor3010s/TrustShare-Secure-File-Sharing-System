from fastapi import APIRouter

from app.api.v1.endpoints import (
    analytics,
    audit_logs,
    auth,
    files,
    folders,
    notifications,
    security,
    shares,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(folders.router)
api_router.include_router(files.router)
api_router.include_router(shares.router)
api_router.include_router(audit_logs.router)
api_router.include_router(notifications.router)
api_router.include_router(security.router)
api_router.include_router(analytics.router)
