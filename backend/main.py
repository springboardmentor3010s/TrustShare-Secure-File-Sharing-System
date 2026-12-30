
import json
import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from database import check_connections
from routers import auth
from routers import admin
from routers import files
from routers import sharing
from routers import organization_sharing
from routers import notifications
from routers import organizations
from routers import organization_files


app = FastAPI(
    title="TrustShare API",
    description="Secure File Sharing System",
    version="1.0.0"
)


# --------------------------------------------------
# IST TIMESTAMP CONVERSION
# --------------------------------------------------

IST = ZoneInfo("Asia/Kolkata")


def convert_timestamps_to_ist(data):
    """
    Recursively convert API timestamp fields to IST.

    Naive timestamps are treated as UTC.
    Database values are not modified.
    """

    if isinstance(data, dict):
        converted = {}

        for key, value in data.items():
            if (
                isinstance(value, str)
                and key.endswith("_at")
            ):
                try:
                    timestamp = datetime.fromisoformat(
                        value.replace("Z", "+00:00")
                    )

                    # Treat timestamps without timezone
                    # information as UTC.
                    if timestamp.tzinfo is None:
                        timestamp = timestamp.replace(
                            tzinfo=timezone.utc
                        )

                    converted[key] = timestamp.astimezone(
                        IST
                    ).isoformat()

                except ValueError:
                    converted[key] = value

            else:
                converted[key] = convert_timestamps_to_ist(
                    value
                )

        return converted

    if isinstance(data, list):
        return [
            convert_timestamps_to_ist(item)
            for item in data
        ]

    return data


# --------------------------------------------------
# GLOBAL API RESPONSE MIDDLEWARE
# --------------------------------------------------

@app.middleware("http")
async def ist_timestamp_middleware(
    request: Request,
    call_next
):
    response = await call_next(request)

    content_type = response.headers.get(
        "content-type", ""
    )

    # Only process JSON API responses.
    if "application/json" not in content_type.lower():
        return response

    try:
        body = b"".join(
            [chunk async for chunk in response.body_iterator]
        )

        if not body:
            return response

        data = json.loads(body)

        converted_data = convert_timestamps_to_ist(
            data
        )

        headers = {
            key: value
            for key, value in response.headers.items()
            if key.lower() not in (
                "content-length",
                "content-type",
                "content-encoding"
            )
        }

        return JSONResponse(
            content=converted_data,
            status_code=response.status_code,
            headers=headers,
            background=response.background
        )

    except (ValueError, TypeError):
        return response


# --------------------------------------------------
# ROUTERS
# --------------------------------------------------

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(files.router)
app.include_router(sharing.router)
app.include_router(organization_sharing.router)
app.include_router(notifications.router)
app.include_router(organizations.router)
app.include_router(organization_files.router)


# --------------------------------------------------
# CORS
# --------------------------------------------------

allowed_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000"
]

frontend_origin = os.getenv(
    "FRONTEND_ORIGIN", ""
).strip().rstrip("/")

if frontend_origin and frontend_origin != "*":
    allowed_origins.append(frontend_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# HOME
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to TrustShare API",
        "status": "Backend is running"
    }


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "TrustShare"
    }


# --------------------------------------------------
# DATABASE HEALTH
# --------------------------------------------------

@app.get("/health/databases")
def database_health():
    return check_connections()
