"""Incidents resource."""
from __future__ import annotations
from phantom_sdk.resources.base import BaseResource


class IncidentsResource(BaseResource):
    def list(self, page: int = 1, page_size: int = 25, status: str | None = None) -> dict:
        params = {"page": page, "page_size": page_size}
        if status: params["status"] = status
        return self._client.get("/incidents", params=params)

    def get(self, incident_id: str) -> dict:
        return self._client.get(f"/incidents/{incident_id}")

    def update(self, incident_id: str, data: dict) -> dict:
        return self._client.patch(f"/incidents/{incident_id}", json=data)

    def investigate(self, incident_id: str) -> dict:
        return self._client.post(f"/incidents/{incident_id}/investigate")
