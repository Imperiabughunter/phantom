"""PHANTOM SDK — PhantomClient."""
from __future__ import annotations

import httpx

from phantom_sdk.auth import APIKeyAuth, BearerAuth
from phantom_sdk.exceptions import raise_for_status
from phantom_sdk.resources.events import EventsResource
from phantom_sdk.resources.incidents import IncidentsResource
from phantom_sdk.resources.ghost import GhostResource
from phantom_sdk.resources.parallel import ParallelResource
from phantom_sdk.resources.detective import DetectiveResource
from phantom_sdk.resources.trace import TraceResource
from phantom_sdk.resources.vault import VaultResource
from phantom_sdk.resources.intelligence import IntelligenceResource
from phantom_sdk.resources.response import ResponseResource


class PhantomClient:
    """
    Official PHANTOM Python SDK client.

    Usage::

        from phantom_sdk import PhantomClient

        client = PhantomClient(
            api_key="phx_your_key_here",
            base_url="http://localhost:8000",
            org_id="your-org-id",
        )

        event = client.events.create({
            "event_type": "authentication_failure",
            "source_ip": "203.0.113.42",
            "severity": "high",
        })
    """

    def __init__(
        self,
        api_key: str | None = None,
        bearer_token: str | None = None,
        base_url: str = "http://localhost:8000",
        org_id: str | None = None,
        timeout: float = 30.0,
        max_retries: int = 2,
    ):
        if not api_key and not bearer_token:
            raise ValueError("Provide either api_key or bearer_token.")

        self._base_url = base_url.rstrip("/")
        self._org_id = org_id
        self._timeout = timeout
        self._max_retries = max_retries
        self._auth = APIKeyAuth(api_key) if api_key else BearerAuth(bearer_token)

        self._http = httpx.Client(
            base_url=self._base_url,
            timeout=self._timeout,
            headers=self._build_headers(),
        )

        # Resources
        self.events = EventsResource(self)
        self.incidents = IncidentsResource(self)
        self.ghost = GhostResource(self)
        self.parallel = ParallelResource(self)
        self.detective = DetectiveResource(self)
        self.trace = TraceResource(self)
        self.vault = VaultResource(self)
        self.intelligence = IntelligenceResource(self)
        self.response = ResponseResource(self)

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **self._auth.headers()}
        if self._org_id:
            headers["X-Organisation-Id"] = self._org_id
        return headers

    def request(
        self,
        method: str,
        path: str,
        *,
        json: dict | None = None,
        data: dict | None = None,
        files: dict | None = None,
        params: dict | None = None,
    ) -> dict | list | None:
        url = f"/api/v1{path}"
        headers = self._build_headers()

        if files:
            # Multipart — remove Content-Type so httpx sets boundary
            headers.pop("Content-Type", None)

        last_exc = None
        for attempt in range(self._max_retries + 1):
            try:
                resp = self._http.request(
                    method,
                    url,
                    json=json,
                    data=data,
                    files=files,
                    params=params,
                    headers=headers,
                )
                if resp.status_code == 204:
                    return None
                body = resp.json() if resp.content else {}
                if not resp.is_success:
                    raise_for_status(resp.status_code, body if isinstance(body, dict) else {})
                return body
            except (httpx.ConnectError, httpx.TimeoutException) as exc:
                last_exc = exc
                if attempt == self._max_retries:
                    raise ConnectionError(
                        f"Could not connect to PHANTOM at {self._base_url}: {exc}"
                    ) from exc
        raise last_exc  # type: ignore[misc]

    def get(self, path: str, **kwargs) -> dict | list | None:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs) -> dict | list | None:
        return self.request("POST", path, **kwargs)

    def patch(self, path: str, **kwargs) -> dict | list | None:
        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs) -> dict | list | None:
        return self.request("DELETE", path, **kwargs)

    def health(self) -> dict:
        """Check PHANTOM API health."""
        return self.get("/health")

    def close(self) -> None:
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
