"""Base resource class."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from phantom_sdk.client import PhantomClient


class BaseResource:
    def __init__(self, client: "PhantomClient"):
        self._client = client
