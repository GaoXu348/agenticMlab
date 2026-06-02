"""Conversation tracker: per-group state for turn priority.

Tracks last speaker, last addressed agent, and newcomers across ticks so
the runner can compute a natural turn order within each proximity group.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from app.engine.communication.proximity import ProximityGroup


@dataclass
class GroupConversationState:
    last_speaker: str | None = None
    last_addressed: str | None = None
    previous_members: frozenset[str] = field(default_factory=frozenset)
    newcomers: set[str] = field(default_factory=set)


class ConversationTracker:
    def __init__(self) -> None:
        self._states: dict[frozenset[str], GroupConversationState] = {}

    def update_groups(
        self,
        current_groups: list[ProximityGroup],
        previous_groups: list[ProximityGroup],
    ) -> None:
        prev_membership: dict[str, frozenset[str]] = {}
        for g in previous_groups:
            key = frozenset(g.agent_ids)
            for aid in g.agent_ids:
                prev_membership[aid] = key

        new_states: dict[frozenset[str], GroupConversationState] = {}
        for group in current_groups:
            key = frozenset(group.agent_ids)
            old_state = self._states.get(key)
            if old_state:
                newcomers = key - old_state.previous_members
                state = GroupConversationState(
                    last_speaker=old_state.last_speaker if old_state.last_speaker in key else None,
                    last_addressed=old_state.last_addressed if old_state.last_addressed in key else None,
                    previous_members=key,
                    newcomers=newcomers,
                )
            else:
                all_prev_keys = {prev_membership.get(aid) for aid in group.agent_ids}
                merged_state = None
                for pk in all_prev_keys:
                    if pk and pk in self._states:
                        merged_state = self._states[pk]
                        break
                newcomers: set[str] = set()
                if merged_state:
                    newcomers = key - merged_state.previous_members
                state = GroupConversationState(
                    last_speaker=merged_state.last_speaker if merged_state and merged_state.last_speaker in key else None,
                    last_addressed=merged_state.last_addressed if merged_state and merged_state.last_addressed in key else None,
                    previous_members=key,
                    newcomers=newcomers,
                )
            new_states[key] = state

        self._states = new_states

    def record_speech(
        self, speaker: str, target: str | None, group_key: frozenset[str],
    ) -> None:
        state = self._states.get(group_key)
        if state:
            state.last_speaker = speaker
            state.last_addressed = target if target and target != "*" else None

    def get_turn_order(self, group: ProximityGroup) -> list[str]:
        key = frozenset(group.agent_ids)
        state = self._states.get(key)
        if not state or len(group.agent_ids) <= 1:
            return list(group.agent_ids)

        priority: list[str] = []
        remaining = set(group.agent_ids)

        if state.last_addressed and state.last_addressed in remaining:
            priority.append(state.last_addressed)
            remaining.discard(state.last_addressed)

        for aid in sorted(state.newcomers):
            if aid in remaining:
                priority.append(aid)
                remaining.discard(aid)

        last_speaker = state.last_speaker
        if last_speaker:
            remaining.discard(last_speaker)

        middle = list(remaining)
        random.shuffle(middle)
        priority.extend(middle)

        if last_speaker and last_speaker in set(group.agent_ids) - set(priority):
            priority.append(last_speaker)

        return priority
