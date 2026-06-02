"""TickLoop: group-sequential tick loop extending easyagent's Runtime pattern.

Uses easyagent's Entity/World/Schedule protocols with AgentLab extensions:
proximity grouping, conversation tracking, intra-tick speech,
pause/resume/stop/speed control, and event sink commit.

Each tick:
  1. Schedule.next() → active entity IDs (or None to stop)
  2. ProximityGrouper forms groups from agent positions
  3. ConversationTracker detects newcomers, computes turn orders
  4. Within each group, entities act sequentially (later agents hear earlier speech)
     Different groups process in parallel
  5. World.commit_tick() → persist events, publish frames
  6. Background memory compression
  7. Clear intra-tick buffers, advance tick
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from easyagent.core.types import Composite, LoopState, Speak
from easyagent.events.bus import EventBus
from easyagent.events.types import (
    MessageEvent,
    RuntimeFinishedEvent,
    RuntimeStartedEvent,
)

from app.engine.communication.conversation import ConversationTracker
from app.engine.communication.proximity import ProximityGroup, ProximityGrouper
from app.engine.world import SimWorld

log = logging.getLogger(__name__)


@dataclass
class RunnerState:
    tick: int = 0


class TickLoop:
    """Group-sequential tick loop with pause/resume/stop/speed control.

    Satisfies the interface RunManager expects:
      .bus, .state.tick, .run(), .pause(), .resume(),
      .request_stop(), .set_tick_interval_ms()
    """

    def __init__(
        self,
        world: SimWorld,
        entities: dict[str, Any],
        schedule: Any,
        *,
        bus: EventBus | None = None,
        tick_interval_ms: int = 400,
        hearing_range: float = 5.0,
    ) -> None:
        self._world = world
        self._entities = entities
        self._schedule = schedule
        self.bus = bus or EventBus()
        self._tick_interval_ms = tick_interval_ms
        self._grouper = ProximityGrouper(hearing_range)
        self._prev_groups: list[ProximityGroup] = []

        self._paused = False
        self._resume_event = asyncio.Event()
        self._resume_event.set()
        self._stop_requested = False

        self.state = RunnerState()
        self._loop_state = LoopState()

    # ── control interface (called by RunManager) ────────────────────────

    def pause(self) -> None:
        self._paused = True
        self._resume_event.clear()

    def resume(self) -> None:
        self._paused = False
        self._resume_event.set()

    def request_stop(self) -> None:
        self._stop_requested = True
        if self._paused:
            self.resume()

    def set_tick_interval_ms(self, ms: int) -> None:
        self._tick_interval_ms = max(50, ms)

    # ── group processing ────────────────────────────────────────────────

    async def _process_group(self, group: ProximityGroup) -> None:
        tracker = self._world.conversation_tracker
        turn_order = tracker.get_turn_order(group)

        for eid in turn_order:
            if eid in self._world.ended_agents:
                continue

            entity = self._entities.get(eid)
            if entity is None:
                continue

            perception = self._world.observe(eid)
            action = await entity.act(perception)

            if action is None:
                continue

            self._world.apply(eid, action)

            if isinstance(action, Composite):
                for sub in action.actions:
                    self._loop_state.action_log.append((eid, sub))
            else:
                self._loop_state.action_log.append((eid, action))

    # ── main loop ───────────────────────────────────────────────────────

    async def run(self, seed_events: list[Any] | None = None) -> None:
        await self.bus.publish(RuntimeStartedEvent(
            agent_ids=list(self._entities.keys())
        ))

        if seed_events:
            for ev in seed_events:
                if isinstance(ev, MessageEvent):
                    self._world.seed(ev.content, sender=ev.sender)

        reason = "max_ticks_reached"
        try:
            while True:
                if self._stop_requested:
                    reason = "stop_requested"
                    break

                await self._resume_event.wait()
                await asyncio.sleep(self._tick_interval_ms / 1000.0)

                self._loop_state.tick += 1
                tick = self._loop_state.tick
                self.state.tick = tick
                self._world.set_tick(tick)

                batch = self._schedule.next(self._loop_state)
                if batch is None:
                    reason = "schedule_ended"
                    break

                active = [eid for eid in batch if eid not in self._world.ended_agents]
                if not active:
                    reason = "all_agents_ended"
                    break

                # 1. Form proximity groups
                groups = self._grouper.form_groups(self._world.world_state)

                # 2. Update conversation tracker, set groups on world
                self._world.conversation_tracker.update_groups(
                    groups, self._prev_groups,
                )
                self._world.set_groups(groups)
                self._prev_groups = groups

                # 3. Process groups in parallel; agents sequential within group
                await asyncio.gather(*[
                    self._process_group(g) for g in groups
                ])

                # 4. Commit tick: persist events, publish frames
                await self._world.commit_tick(tick)
                self._loop_state.tick_boundaries.append(len(self._loop_state.action_log))

                # 5. Background memory compression
                for entity in self._entities.values():
                    if hasattr(entity, 'memory') and hasattr(entity.memory, 'maybe_compress_background'):
                        entity.memory.maybe_compress_background()

                # 6. Clear intra-tick buffers, advance tick
                self._world.clear_intra_tick_buffers()
                self._world.advance_tick()

        except asyncio.CancelledError:
            reason = "cancelled"
        except Exception:
            log.exception("TickLoop error")
            reason = "error"

        await self.bus.publish(RuntimeFinishedEvent(reason=reason))
