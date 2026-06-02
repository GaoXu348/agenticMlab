"""Proximity grouping: cluster agents by hearing distance.

Each tick the grouper builds connected components from agent positions.
Two agents are in the same group if their Euclidean tile distance is within
hearing_range. Transitivity applies: if A hears B and B hears C, all three
form one group.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from easyagent.core.types import ChatMessage

from app.engine.core.state import WorldState


@dataclass
class ProximityGroup:
    agent_ids: list[str]
    intra_tick_speech: list[ChatMessage] = field(default_factory=list)


class ProximityGrouper:
    def __init__(self, hearing_range: float = 5.0) -> None:
        self._hearing_range = hearing_range

    def form_groups(self, world: WorldState) -> list[ProximityGroup]:
        agents = list(world.agents.values())
        n = len(agents)
        if n == 0:
            return []

        parent = list(range(n))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

        for i in range(n):
            for j in range(i + 1, n):
                ai, aj = agents[i], agents[j]
                dx = ai.position.tile.x - aj.position.tile.x
                dy = ai.position.tile.y - aj.position.tile.y
                dist = (dx * dx + dy * dy) ** 0.5
                if dist <= self._hearing_range:
                    union(i, j)

        components: dict[int, list[str]] = {}
        for i in range(n):
            root = find(i)
            components.setdefault(root, []).append(agents[i].id)

        return [ProximityGroup(agent_ids=ids) for ids in components.values()]
