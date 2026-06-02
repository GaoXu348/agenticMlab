"""Pydantic request/response schemas for the API layer."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CreateRunRequest(BaseModel):
    scenarioId: str
    label: str | None = None
    initialTask: str | None = None


class PatchRunRequest(BaseModel):
    label: str | None = None


class SpeedRequest(BaseModel):
    tick_interval_ms: int = 400


class SeedTaskRequest(BaseModel):
    content: str


class ErrorResponse(BaseModel):
    error: str


class OkResponse(BaseModel):
    ok: bool = True
