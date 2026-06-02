"""Common tool interfaces."""
from __future__ import annotations

from typing import Any, Protocol


class ToolSchemaProvider(Protocol):
    def get_schema(self) -> list[dict[str, Any]]: ...
