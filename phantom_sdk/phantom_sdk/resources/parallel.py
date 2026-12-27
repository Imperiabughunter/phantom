"""PARALLEL resource."""
from __future__ import annotations
import io
from phantom_sdk.resources.base import BaseResource


class ParallelResource(BaseResource):
    def submit_file(self, file_content: bytes, filename: str,
                    investigation_id: str | None = None) -> dict:
        files = {"file": (filename, io.BytesIO(file_content), "application/octet-stream")}
        params = {}
        if investigation_id: params["investigation_id"] = investigation_id
        return self._client.post("/parallel/files", files=files, params=params or None)

    def get_file(self, file_id: str) -> dict:
        return self._client.get(f"/parallel/files/{file_id}")

    def create_job(self, data: dict) -> dict:
        return self._client.post("/parallel/jobs", json=data)

    def list_jobs(self, page: int = 1) -> dict:
        return self._client.get("/parallel/jobs", params={"page": page})

    def get_job(self, job_id: str) -> dict:
        return self._client.get(f"/parallel/jobs/{job_id}")

    def get_report(self, report_id: str) -> dict:
        return self._client.get(f"/parallel/reports/{report_id}")
