
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from auth import (
    log_database_connection_status,
    router as auth_router,
)
from file_upload import router as file_router
from sharing import router as sharing_router
from notifications import router as notifications_router
from audit_logs import router as audit_router
from reports import router as reports_router
from storage_analytics import router as storage_analytics_router

# Teams router
from teams import router as teams_router


app = FastAPI(title="TrustShare API")


@app.on_event("startup")
def report_database_connection_status():
    log_database_connection_status()

configured_origins = os.getenv("TRUSTSHARE_CORS_ORIGINS")
if configured_origins is None:
    cors_origins = [
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174"
    ]
else:
    cors_origins = [
        origin.strip().rstrip("/")
        for origin in configured_origins.split(",")
        if origin.strip()
    ]

if "*" in cors_origins:
    raise RuntimeError(
        "TRUSTSHARE_CORS_ORIGINS must list explicit origins"
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Register routers
app.include_router(auth_router)
app.include_router(reports_router)
app.include_router(storage_analytics_router)
app.include_router(file_router)
app.include_router(sharing_router)
app.include_router(notifications_router)
app.include_router(audit_router)
app.include_router(teams_router)


@app.get("/")
def home():
    return {"message": "Welcome to TrustShare Backend"}


@app.get("/health")
def health():
    return {"status": "Backend is running"}
