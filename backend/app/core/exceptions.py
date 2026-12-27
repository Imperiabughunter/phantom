"""Application exception hierarchy and HTTP exception handlers."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import Request, status
from fastapi.responses import JSONResponse


class PhantomException(Exception):
    """Base exception for all PHANTOM application errors."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    code: str = "INTERNAL_ERROR"
    message: str = "An unexpected error occurred."

    def __init__(self, message: str | None = None, details: dict | None = None):
        self.message = message or self.__class__.message
        self.details = details or {}
        super().__init__(self.message)


class NotFoundError(PhantomException):
    status_code = status.HTTP_404_NOT_FOUND
    code = "NOT_FOUND"
    message = "Resource not found."


class AuthenticationError(PhantomException):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "AUTHENTICATION_FAILED"
    message = "Authentication required."


class AuthorisationError(PhantomException):
    status_code = status.HTTP_403_FORBIDDEN
    code = "FORBIDDEN"
    message = "You do not have permission to perform this action."


class ValidationError(PhantomException):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "VALIDATION_ERROR"
    message = "Request validation failed."


class ConflictError(PhantomException):
    status_code = status.HTTP_409_CONFLICT
    code = "CONFLICT"
    message = "A resource conflict occurred."


class RateLimitError(PhantomException):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "RATE_LIMIT_EXCEEDED"
    message = "Rate limit exceeded. Please slow down."


class InfrastructureError(PhantomException):
    status_code = status.HTTP_502_BAD_GATEWAY
    code = "INFRASTRUCTURE_ERROR"
    message = "Infrastructure operation failed."


class ProviderUnavailableError(PhantomException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "PROVIDER_UNAVAILABLE"
    message = "Infrastructure provider is unavailable."


def _error_response(request: Request, exc: PhantomException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.code,
            "message": exc.message,
            "details": exc.details,
            "request_id": str(uuid.uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


async def phantom_exception_handler(request: Request, exc: PhantomException) -> JSONResponse:
    return _error_response(request, exc)


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "code": "INTERNAL_ERROR",
            "message": "An unexpected error occurred.",
            "details": {},
            "request_id": str(uuid.uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
