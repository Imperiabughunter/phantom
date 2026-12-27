"""Shared Pydantic schemas used across modules."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int
    pages: int


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = {}
    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class MessageResponse(BaseModel):
    message: str


class JobResponse(BaseModel):
    job_id: str
    status: str
    message: str


def paginate(total: int, page: int, page_size: int) -> dict:
    pages = max(1, -(-total // page_size))  # ceiling division
    return {"total": total, "page": page, "page_size": page_size, "pages": pages}
