
from fastapi import FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware

from app.db.lifecycle import lifespan
from app.schemas.health import (
    DatabaseHealthDetails,
    DatabaseHealthResponse,
)
from app.services.health import get_database_health


app = FastAPI(
    title="TrustShare API",
    description="Secure File-Sharing and Digital Collaboration Platform",
    version="0.1.0",
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/", tags=["General"])
async def root():
    return {
        "application": "TrustShare",
        "message": "Welcome to TrustShare API",
        "version": "0.1.0",
    }


@app.get("/api/v1/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "service": "TrustShare Backend",
    }



@app.get(
    "/api/v1/health/databases",
    tags=["Health"],
    response_model=DatabaseHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Check database health",
    description=(
        "Perform live connectivity checks against "
        "PostgreSQL, MongoDB and Redis."
    ),
    responses={
        200: {
            "description": "All required databases are connected",
            "content": {
                "application/json": {
                    "example": {
                        "status": "healthy",
                        "databases": {
                            "postgresql": "connected",
                            "mongodb": "connected",
                            "redis": "connected",
                        },
                    }
                }
            },
        },
        503: {
            "model": DatabaseHealthResponse,
            "description": "One or more databases are unavailable",
            "content": {
                "application/json": {
                    "example": {
                        "status": "unhealthy",
                        "databases": {
                            "postgresql": "connected",
                            "mongodb": "connected",
                            "redis": "unavailable",
                        },
                    }
                }
            },
        },
    },
)

async def database_health_check(
    response: Response,
) -> DatabaseHealthResponse:
    """Return the current health of all required databases."""

    database_statuses = await get_database_health()

    details = DatabaseHealthDetails.model_validate(
        database_statuses
    )

    all_connected = all(
        value == "connected"
        for value in database_statuses.values()
    )

    if not all_connected:
        response.status_code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
        )

    response.headers["Cache-Control"] = "no-store"

    return DatabaseHealthResponse(
        status="healthy" if all_connected else "unhealthy",
        databases=details,
    )
