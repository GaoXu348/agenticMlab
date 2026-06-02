"""Common memory interfaces."""
from __future__ import annotations

from typing import Protocol


class PromptMemory(Protocol):
    def build_prompt_sections(self) -> str: ...

    def maybe_compress_background(self) -> None: ...
