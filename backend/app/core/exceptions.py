from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import logger


class TrustShareError(Exception):
    """Base domain exception."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        error_code: str = "BAD_REQUEST",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code


class AuthenticationError(TrustShareError):
    def __init__(self, message: str = "Authentication credentials are invalid or expired.") -> None:
        super().__init__(message, status.HTTP_401_UNAUTHORIZED, "AUTHENTICATION_FAILED")


class AuthorizationError(TrustShareError):
    def __init__(self, message: str = "You do not have permission to perform this action.") -> None:
        super().__init__(message, status.HTTP_403_FORBIDDEN, "FORBIDDEN")


class ResourceNotFoundError(TrustShareError):
    def __init__(self, message: str = "Requested resource was not found.") -> None:
        super().__init__(message, status.HTTP_404_NOT_FOUND, "NOT_FOUND")


class ConflictError(TrustShareError):
    def __init__(self, message: str = "Resource conflict detected.") -> None:
        super().__init__(message, status.HTTP_409_CONFLICT, "CONFLICT")


class ValidationError(TrustShareError):
    def __init__(self, message: str = "Input validation failed.") -> None:
        super().__init__(message, 422, "VALIDATION_ERROR")


class QuotaExceededError(TrustShareError):
    def __init__(self, message: str = "Storage quota exceeded.") -> None:
        super().__init__(message, status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "QUOTA_EXCEEDED")


class EncryptionError(TrustShareError):
    def __init__(self, message: str = "Cryptographic operation or integrity verification failed.") -> None:
        super().__init__(message, status.HTTP_500_INTERNAL_SERVER_ERROR, "ENCRYPTION_ERROR")


class StorageConfigurationError(TrustShareError):
    def __init__(self, message: str = "Cloud storage service is not properly configured.") -> None:
        super().__init__(message, status.HTTP_503_SERVICE_UNAVAILABLE, "STORAGE_NOT_CONFIGURED")


class StorageOperationError(TrustShareError):
    def __init__(self, message: str = "Cloud storage operation failed.") -> None:
        super().__init__(message, status.HTTP_502_BAD_GATEWAY, "STORAGE_ERROR")


class RateLimitError(TrustShareError):
    def __init__(self, message: str = "Too many requests. Please slow down and retry.") -> None:
        super().__init__(message, status.HTTP_429_TOO_MANY_REQUESTS, "RATE_LIMIT_EXCEEDED")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(TrustShareError)
    async def handle_domain_error(_request: Request, exc: TrustShareError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "error_code": exc.error_code},
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(loc) for loc in err.get("loc", []) if loc != "body"),
                "message": err.get("msg", "Invalid value"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "detail": "Request validation failed.",
                "error_code": "VALIDATION_ERROR",
                "errors": errors,
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "An unexpected internal error occurred.",
                "error_code": "INTERNAL_SERVER_ERROR",
            },
        )
