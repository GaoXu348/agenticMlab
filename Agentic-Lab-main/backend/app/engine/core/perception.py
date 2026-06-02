"""Generic perception slices shared across scenarios."""
from __future__ import annotations

from dataclasses import dataclass

from easyagent.core.types import ChatMessage, PerceptionSlice


@dataclass(frozen=True)
class IntraTickSpeechSlice(PerceptionSlice):
    """Speech from agents who already acted this tick in the same proximity
    group. This is what makes sequential processing meaningful."""
    messages: tuple[ChatMessage, ...] = ()
