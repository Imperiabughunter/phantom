"""SDK authentication helpers."""
from __future__ import annotations


class APIKeyAuth:
    """API key authentication for the PHANTOM SDK."""

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("api_key must be a non-empty string.")
        self.api_key = api_key

    def headers(self) -> dict[str, str]:
        return {"X-API-Key": self.api_key}


class BearerAuth:
    """Bearer token authentication (for user sessions)."""

    def __init__(self, token: str):
        self.token = token

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}
