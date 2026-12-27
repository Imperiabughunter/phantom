"""TRACE resource."""
from __future__ import annotations
from phantom_sdk.resources.base import BaseResource


class TraceResource(BaseResource):
    def lookup(self, indicator_type: str, value: str,
               investigation_id: str | None = None) -> dict:
        return self._client.post("/trace/lookup", json={
            "indicator_type": indicator_type,
            "value": value,
            "investigation_id": investigation_id,
        })

    def list_indicators(self, page: int = 1, indicator_type: str | None = None) -> dict:
        params = {"page": page}
        if indicator_type: params["indicator_type"] = indicator_type
        return self._client.get("/trace/indicators", params=params)

    def get_indicator(self, indicator_id: str) -> dict:
        return self._client.get(f"/trace/indicators/{indicator_id}")
