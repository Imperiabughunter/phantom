"""CYBER DETECTIVE resource."""
from __future__ import annotations
from phantom_sdk.resources.base import BaseResource


class DetectiveResource(BaseResource):
    def list_investigations(self, page: int = 1) -> dict:
        return self._client.get("/detective/investigations", params={"page": page})

    def create_investigation(self, data: dict) -> dict:
        return self._client.post("/detective/investigations", json=data)

    def get_investigation(self, inv_id: str) -> dict:
        return self._client.get(f"/detective/investigations/{inv_id}")

    def update_investigation(self, inv_id: str, data: dict) -> dict:
        return self._client.patch(f"/detective/investigations/{inv_id}", json=data)

    def get_timeline(self, inv_id: str) -> list:
        return self._client.get(f"/detective/investigations/{inv_id}/timeline")

    def get_relationships(self, inv_id: str) -> list:
        return self._client.get(f"/detective/investigations/{inv_id}/relationships")

    def add_finding(self, inv_id: str, data: dict) -> dict:
        return self._client.post(f"/detective/investigations/{inv_id}/findings", json=data)

    def add_relationship(self, inv_id: str, data: dict) -> dict:
        return self._client.post(f"/detective/investigations/{inv_id}/relationships", json=data)

    def register_callback_client(self, data: dict) -> dict:
        return self._client.post("/detective/callbacks/register", json=data)

    def list_callbacks(self, inv_id: str) -> list:
        return self._client.get(f"/detective/investigations/{inv_id}/callbacks")
