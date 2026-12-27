"""GHOST resource."""
from __future__ import annotations
from phantom_sdk.resources.base import BaseResource


class GhostResource(BaseResource):
    def list_profiles(self, page: int = 1) -> dict:
        return self._client.get("/ghost/profiles", params={"page": page})

    def create_profile(self, data: dict) -> dict:
        return self._client.post("/ghost/profiles", json=data)

    def get_profile(self, profile_id: str) -> dict:
        return self._client.get(f"/ghost/profiles/{profile_id}")

    def list_environments(self, page: int = 1) -> dict:
        return self._client.get("/ghost/environments", params={"page": page})

    def create_environment(self, data: dict) -> dict:
        return self._client.post("/ghost/environments", json=data)

    def get_environment(self, env_id: str) -> dict:
        return self._client.get(f"/ghost/environments/{env_id}")

    def reset_environment(self, env_id: str) -> dict:
        return self._client.post(f"/ghost/environments/{env_id}/reset")

    def terminate_environment(self, env_id: str) -> dict:
        return self._client.post(f"/ghost/environments/{env_id}/terminate")

    def list_sessions(self, page: int = 1, environment_id: str | None = None) -> dict:
        params = {"page": page}
        if environment_id: params["environment_id"] = environment_id
        return self._client.get("/ghost/sessions", params=params)

    def get_session(self, session_id: str) -> dict:
        return self._client.get(f"/ghost/sessions/{session_id}")

    def get_session_activity(self, session_id: str) -> list:
        return self._client.get(f"/ghost/sessions/{session_id}/activity")

    def create_routing_policy(self, data: dict) -> dict:
        return self._client.post("/ghost/routing-policies", json=data)

    def probe_gateway(self, data: dict) -> dict:
        return self._client.post("/gateway/probe", json=data)
