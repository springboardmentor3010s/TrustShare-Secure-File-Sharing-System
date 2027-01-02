# from fastapi import FastAPI
# from database import SessionLocal, init_db
# from routers import auth, files, sharing
# from fastapi.middleware.cors import CORSMiddleware
# import logging

# logger = logging.getLogger(__name__)

# # app = FastAPI()

# # app = FastAPI(title="TrustShare API", version="1.0.0")

# app = FastAPI(title="TrustShare API", version="1.0.0")

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=[
#         "http://localhost:3000",
#         "http://127.0.0.1:3000"
#     ],
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# # Initialize PostgreSQL Tables
# @app.on_event("startup")
# def startup_event():
#     init_db()
#     db = SessionLocal()
#     try:
#         try:
#             files.migrate_legacy_files(db)
#         except RuntimeError as exc:
#             logger.warning(
#                 "File storage validation skipped during startup: %s",
#                 exc
#             )
#     finally:
#         db.close()

# # Include Auth Router
# app.include_router(auth.router)
# app.include_router(sharing.router)
# app.include_router(files.router)

# @app.get("/")
# def root():
#     return {"message": "Welcome to TrustShare Secure File-Sharing API"}




from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
import asyncio
from pymongo.errors import PyMongoError
from sqlalchemy.exc import SQLAlchemyError
from database import SessionLocal, init_db
from routers import auth, files, sharing, audit, notifications, organizations
from database import activity_collection
from datetime import datetime, timezone
import logging
import os
from audit import record_audit_event
from expiry_reminders import send_expiry_reminders

logger = logging.getLogger(__name__)
expiry_reminder_task: asyncio.Task | None = None

app = FastAPI(title="TrustShare API", version="1.0.0")


@app.middleware("http")
async def activity_monitor(request: Request, call_next):
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response_headers = getattr(response, "headers", None)
        if response_headers is not None:
            response_headers["X-Content-Type-Options"] = "nosniff"
            response_headers["X-Frame-Options"] = "DENY"
            response_headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response_headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
            if request.url.path.startswith("/auth") or request.url.path.startswith("/files/shared"):
                response_headers["Cache-Control"] = "no-store"
        return response
    finally:
        if not request.url.path.startswith("/audit"):
            user = getattr(request.state, "user", None)
            try:
                activity_collection.insert_one({
                    "timestamp": datetime.now(timezone.utc),
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "user_id": getattr(user, "id", None),
                    "user_email": getattr(user, "email", None),
                    "client_ip": getattr(request.client, "host", None),
                    "user_agent": request.headers.get("user-agent"),
                })
            except Exception:
                logger.exception("Activity monitoring logging failed")
            is_login_request = request.url.path in (
                "/auth/login",
                "/auth/user/login",
                "/auth/admin/login",
            )
            if status_code >= 400 and not (
                is_login_request and status_code in (401, 403)
            ):
                action = (
                    "AUTHORIZATION_FAILED"
                    if status_code in (401, 403) and not is_login_request
                    else "API_REQUEST_FAILED"
                )
                record_audit_event(
                    action,
                    user_id=getattr(user, "id", None),
                    user_email=getattr(user, "email", None),
                    status="failure",
                    details={
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": status_code,
                    },
                    request=request,
                )
    return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000",
        ).split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def startup_event():
    init_db()
    db = SessionLocal()

    try:
        files.migrate_legacy_files(db)
    except RuntimeError as exc:
        logger.warning(
            "File storage validation skipped during startup: %s",
            exc
        )
    finally:
        db.close()
    global expiry_reminder_task
    expiry_reminder_task = asyncio.create_task(_expiry_reminder_loop())


async def _expiry_reminder_loop():
    while True:
        try:
            await asyncio.to_thread(send_expiry_reminders)
        except (PyMongoError, SQLAlchemyError):
            logger.exception("Share expiry reminder run failed")
        await asyncio.sleep(6 * 60 * 60)


@app.on_event("shutdown")
async def shutdown_event():
    if expiry_reminder_task is not None:
        expiry_reminder_task.cancel()
        try:
            await expiry_reminder_task
        except asyncio.CancelledError:
            pass

app.include_router(auth.router)
app.include_router(sharing.router)
app.include_router(files.router)
app.include_router(audit.router)
app.include_router(notifications.router)
app.include_router(organizations.router)


@app.get("/")
def root():
    return {
        "message": "Welcome to TrustShare Secure File-Sharing API"
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "trustshare-api",
    }
