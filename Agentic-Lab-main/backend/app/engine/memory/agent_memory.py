"""Agent memory system: short-term verbatim + long-term compressed.

Each agent maintains its own subjective memory. Short-term entries are raw
events (speech heard, actions taken). When short-term exceeds a threshold,
the oldest batch is compressed via LLM into a summary stored as long-term
memory. The prompt is built from: long-term summaries + short-term entries +
current perception.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Literal

from easyagent.model.base import BaseLLM

log = logging.getLogger(__name__)

MemoryType = Literal[
    "speech_heard",
    "speech_said",
    "action_taken",
    "action_observed",
    "arrival",
    "departure",
]


@dataclass
class MemoryEntry:
    tick: int
    content: str
    entry_type: MemoryType
    source: str | None = None
    target: str | None = None
    location: str = ""


@dataclass
class CompressedMemory:
    summary: str
    tick_range: tuple[int, int]
    location: str = ""
    participants: list[str] = field(default_factory=list)


COMPRESS_PROMPT = """\
你是 {agent_name} 的记忆压缩系统。以下是最近的经历记录。
请将这些经历压缩成简洁的第一人称叙述，保留：
1. 关键对话内容和谁说了什么
2. 重要的行动和决策
3. 与目标相关的进展
4. 与同事的协作约定

经历记录：
{entries}

请用1-3句话概括这段经历。只输出概括内容，不要加任何前缀。"""


class AgentMemory:
    def __init__(
        self,
        agent_id: str,
        agent_name: str,
        model: BaseLLM,
        memory_capacity: int = 50,
        compression_threshold: int = 40,
        compress_batch_size: int = 20,
    ) -> None:
        self._agent_id = agent_id
        self._agent_name = agent_name
        self._model = model
        self._short_term: list[MemoryEntry] = []
        self._long_term: list[CompressedMemory] = []
        self._memory_capacity = memory_capacity
        self._compression_threshold = compression_threshold
        self._compress_batch_size = compress_batch_size
        self._compressing = False

    def add(self, entry: MemoryEntry) -> None:
        self._short_term.append(entry)

    def record_speech_heard(
        self, tick: int, speaker: str, content: str, location: str = "",
    ) -> None:
        self.add(MemoryEntry(
            tick=tick,
            content=f"{speaker} 说: {content}",
            entry_type="speech_heard",
            source=speaker,
            location=location,
        ))

    def record_speech_said(
        self, tick: int, content: str, target: str = "*", location: str = "",
    ) -> None:
        target_str = "所有人" if target == "*" else target
        self.add(MemoryEntry(
            tick=tick,
            content=f"我对{target_str}说: {content}",
            entry_type="speech_said",
            target=target,
            location=location,
        ))

    def record_action(
        self, tick: int, description: str, location: str = "",
    ) -> None:
        self.add(MemoryEntry(
            tick=tick,
            content=description,
            entry_type="action_taken",
            location=location,
        ))

    def record_observation(
        self, tick: int, description: str, source: str | None = None,
        location: str = "",
    ) -> None:
        self.add(MemoryEntry(
            tick=tick,
            content=description,
            entry_type="action_observed",
            source=source,
            location=location,
        ))

    # ── prompt building ────────────────────────────────────────────────

    def build_prompt_sections(self) -> str:
        parts: list[str] = []

        if self._long_term:
            parts.append("[长期记忆]")
            for cm in self._long_term:
                parts.append(f"  [Tick {cm.tick_range[0]}-{cm.tick_range[1]}] {cm.summary}")

        if self._short_term:
            parts.append("[近期经历]")
            for entry in self._short_term:
                parts.append(f"  [Tick {entry.tick}] {entry.content}")

        if not parts:
            return "[记忆] 无"
        return "\n".join(parts)

    # ── compression ────────────────────────────────────────────────────

    def needs_compression(self) -> bool:
        return len(self._short_term) >= self._compression_threshold

    async def compress(self) -> None:
        if self._compressing or not self.needs_compression():
            return
        self._compressing = True
        try:
            batch = self._short_term[:self._compress_batch_size]
            remaining = self._short_term[self._compress_batch_size:]

            entries_text = "\n".join(
                f"[Tick {e.tick}] {e.content}" for e in batch
            )
            prompt = COMPRESS_PROMPT.format(
                agent_name=self._agent_name,
                entries=entries_text,
            )

            try:
                response = await self._model.call(prompt)
                summary = (response.content or "").strip()
            except Exception:
                log.exception("Memory compression failed for %s", self._agent_id)
                summary = entries_text[:200] + "..."

            tick_range = (batch[0].tick, batch[-1].tick)
            participants = list({
                e.source for e in batch
                if e.source and e.source != self._agent_id
            })
            location = batch[-1].location

            self._long_term.append(CompressedMemory(
                summary=summary,
                tick_range=tick_range,
                location=location,
                participants=participants,
            ))
            self._short_term = remaining

            if len(self._long_term) > self._memory_capacity:
                self._long_term = self._long_term[-self._memory_capacity:]

        finally:
            self._compressing = False

    def maybe_compress_background(self) -> None:
        if self.needs_compression() and not self._compressing:
            asyncio.ensure_future(self.compress())
