"""Events resource."""
from __future__ import annotations
from phantom_sdk.resources.base import BaseResource


class EventsResource(BaseResource):
    def create(self, data: dict) -> dict:
        """Submit a security event to PHANTOM."""
        return self._client.post("/events", json=data)

    def list(self, page: int = 1, page_size: int = 25,
             severity: str | None = None, event_type: str | None = None) -> dict:
        params = {"page": page, "page_size": page_size}
        if severity: params["severity"] = severity
        if event_type: params["event_type"] = event_type
        return self._client.get("/events", params=params)

    def get(self, event_id: str) -> dict:
        return self._client.get(f"/events/{event_id}")
