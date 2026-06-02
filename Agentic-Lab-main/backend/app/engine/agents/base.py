"""Common agent interfaces."""
from __future__ import annotations

from typing import Protocol

from easyagent.core.types import Action, Perception


class AgentEntity(Protocol):
    @property
    def id(self) -> str: ...

    async def act(self, perception: Perception) -> Action | None: ...
