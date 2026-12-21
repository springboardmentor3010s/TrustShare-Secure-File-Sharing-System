from fastapi import APIRouter

from app.api.v1.endpoints import auth, files, folders, shares, users

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(folders.router)
api_router.include_router(files.router)
api_router.include_router(shares.router)
