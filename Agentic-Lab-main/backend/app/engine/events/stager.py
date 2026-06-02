"""Stager: buffers intents and logs during a tick.

The only mutable part of the event sink — accumulates StagedIntents and StagedLogs
between tick boundaries, then yields them to the Committer at commit time.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class StagedIntent:
    intent: str
    actor: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class StagedLog:
    intent: str
    actor: str | None
    payload: dict[str, Any]
    message: str
    log_type: str
    hearable_by: list[str] | None = None


class Stager:
    """Accumulates intents and logs within a single tick."""

    def __init__(self) -> None:
        self._intents: list[StagedIntent] = []
        self._logs: list[StagedLog] = []

    def submit(self, *, intent: str, actor: str, payload: dict[str, Any] | None = None) -> None:
        self._intents.append(StagedIntent(intent=intent, actor=actor, payload=payload or {}))

    def submit_log(
        self,
        *,
        intent: str,
        actor: str | None,
        message: str,
        payload: dict[str, Any] | None = None,
        log_type: str | None = None,
        hearable_by: list[str] | None = None,
    ) -> None:
        self._logs.append(StagedLog(
            intent=intent,
            actor=actor,
            payload=payload or {},
            message=message,
            log_type=log_type or f"agent.{intent}",
            hearable_by=hearable_by,
        ))

    def drain(self) -> tuple[list[StagedIntent], list[StagedLog]]:
        """Return and clear all staged items."""
        intents, logs = self._intents, self._logs
        self._intents = []
        self._logs = []
        return intents, logs

    def drain_logs(self) -> list[StagedLog]:
        """Return and clear only logs (for fire-and-forget flush)."""
        logs = self._logs
        self._logs = []
        return logs

    @property
    def has_pending(self) -> bool:
        return bool(self._intents or self._logs)
