"""Common world assembly interfaces."""
from __future__ import annotations

from typing import Callable, Protocol

from easyagent.core.types import Action, PerceptionSlice

class WorldFactory(Protocol):
    def __call__(self) -> "WorldState": ...


class ObserveHook(Protocol):
    def __call__(self, world: object, entity_id: str) -> tuple[PerceptionSlice, ...]: ...


ActionHandler = Callable[[str, Action, object], None]
