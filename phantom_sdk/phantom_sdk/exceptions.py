"""PHANTOM SDK exceptions."""


class PhantomSDKError(Exception):
    """Base exception for all PHANTOM SDK errors."""
    def __init__(self, message: str, status_code: int | None = None,
                 code: str | None = None, details: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.details = details or {}


class AuthenticationError(PhantomSDKError):
    """API key invalid, expired, or missing."""


class AuthorisationError(PhantomSDKError):
    """Insufficient permissions."""


class NotFoundError(PhantomSDKError):
    """Resource not found."""


class ValidationError(PhantomSDKError):
    """Request validation failed."""


class ConflictError(PhantomSDKError):
    """Resource conflict."""


class RateLimitError(PhantomSDKError):
    """Rate limit exceeded."""


class ServerError(PhantomSDKError):
    """Server-side error."""


_STATUS_MAP = {
    400: ValidationError,
    401: AuthenticationError,
    403: AuthorisationError,
    404: NotFoundError,
    409: ConflictError,
    422: ValidationError,
    429: RateLimitError,
}


def raise_for_status(status_code: int, body: dict) -> None:
    cls = _STATUS_MAP.get(status_code, ServerError if status_code >= 500 else PhantomSDKError)
    raise cls(
        body.get("message", f"HTTP {status_code}"),
        status_code=status_code,
        code=body.get("code"),
        details=body.get("details", {}),
    )
