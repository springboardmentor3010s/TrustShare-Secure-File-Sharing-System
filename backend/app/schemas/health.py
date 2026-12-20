
"""Pydantic response schemas for database health checks."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator


DatabaseStatus = Literal["connected", "unavailable"]

HealthStatus = Literal["healthy", "unhealthy"]


class DatabaseHealthDetails(BaseModel):
    """Individual database connectivity statuses."""

    model_config = ConfigDict(extra="forbid")

    postgresql: DatabaseStatus
    mongodb: DatabaseStatus
    redis: DatabaseStatus


class DatabaseHealthResponse(BaseModel):
    """Overall database health-check API response."""

    model_config = ConfigDict(extra="forbid")

    status: HealthStatus
    databases: DatabaseHealthDetails

    @model_validator(mode="after")
    def validate_overall_status(self) -> Self:
        """Ensure overall health matches database statuses."""

        all_connected = all(
            status == "connected"
            for status in (
                self.databases.postgresql,
                self.databases.mongodb,
                self.databases.redis,
            )
        )

        expected_status = (
            "healthy" if all_connected else "unhealthy"
        )

        if self.status != expected_status:
            raise ValueError(
                "Overall health status must match database statuses"
            )

        return self
