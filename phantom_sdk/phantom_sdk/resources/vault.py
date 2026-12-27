"""VAULT resource."""
from __future__ import annotations
from phantom_sdk.resources.base import BaseResource


class VaultResource(BaseResource):
    def list_evidence(self, page: int = 1, investigation_id: str | None = None) -> dict:
        params = {"page": page}
        if investigation_id: params["investigation_id"] = investigation_id
        return self._client.get("/vault/evidence", params=params)

    def store_evidence(self, title: str, evidence_type: str, source: str,
                       collection_method: str = "api_submission",
                       investigation_id: str | None = None,
                       incident_id: str | None = None) -> dict:
        data = {
            "title": title,
            "evidence_type": evidence_type,
            "source": source,
            "collection_method": collection_method,
        }
        if investigation_id: data["investigation_id"] = investigation_id
        if incident_id: data["incident_id"] = incident_id
        return self._client.post("/vault/evidence", data=data)

    def get_evidence(self, evidence_id: str) -> dict:
        return self._client.get(f"/vault/evidence/{evidence_id}")

    def verify(self, evidence_id: str) -> dict:
        return self._client.post(f"/vault/evidence/{evidence_id}/verify")

    def get_history(self, evidence_id: str) -> list:
        return self._client.get(f"/vault/evidence/{evidence_id}/history")
