"""Scene-specific actions for demo_lab (extend easyagent Action)."""
from __future__ import annotations

from dataclasses import dataclass

from easyagent.core.types import Action


@dataclass(frozen=True)
class Pickup(Action):
    item_type: str = ""


@dataclass(frozen=True)
class Deliver(Action):
    pass


@dataclass(frozen=True)
class Pack(Action):
    pass


@dataclass(frozen=True)
class Produce(Action):
    pass
