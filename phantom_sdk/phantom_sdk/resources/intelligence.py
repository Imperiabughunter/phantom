"""INTELLIGENCE resource."""
from __future__ import annotations
from phantom_sdk.resources.base import BaseResource


class IntelligenceResource(BaseResource):
    def generate_report(self, report_type: str,
                        incident_id: str | None = None,
                        investigation_id: str | None = None) -> dict:
        return self._client.post("/intelligence/reports", json={
            "report_type": report_type,
            "incident_id": incident_id,
            "investigation_id": investigation_id,
        })

    def list_reports(self, page: int = 1) -> dict:
        return self._client.get("/intelligence/reports", params={"page": page})

    def get_report(self, report_id: str) -> dict:
        return self._client.get(f"/intelligence/reports/{report_id}")

    def provider_status(self) -> dict:
        return self._client.get("/intelligence/provider-status")
