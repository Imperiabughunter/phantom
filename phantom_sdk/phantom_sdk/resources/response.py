"""RESPONSE resource."""
from __future__ import annotations
from phantom_sdk.resources.base import BaseResource


class ResponseResource(BaseResource):
    def list_recommendations(self, page: int = 1) -> dict:
        return self._client.get("/response/recommendations", params={"page": page})

    def create_recommendations_from_report(self, report_id: str) -> list:
        return self._client.post(f"/response/reports/{report_id}/recommendations")

    def list_actions(self, page: int = 1, status: str | None = None) -> dict:
        params = {"page": page}
        if status:
            params["status"] = status
        return self._client.get("/response/actions", params=params)

    def create_action(self, data: dict) -> dict:
        return self._client.post("/response/actions", json=data)

    def get_action(self, action_id: str) -> dict:
        return self._client.get(f"/response/actions/{action_id}")

    def approve(self, action_id: str) -> dict:
        return self._client.post(f"/response/actions/{action_id}/approve")

    def reject(self, action_id: str, reason: str | None = None) -> dict:
        return self._client.post(
            f"/response/actions/{action_id}/reject",
            json={"reason": reason} if reason else {},
        )

    def execute(self, action_id: str) -> dict:
        return self._client.post(f"/response/actions/{action_id}/execute")
