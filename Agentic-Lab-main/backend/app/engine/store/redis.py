"""Redis facade: world projection cache, frame pub/sub, control channel, heartbeat.

Uses redis.asyncio so it composes with the asyncio LabRuntime loop.
"""
from __future__ import annotations

import json
from typing import Any, AsyncIterator

import redis.asyncio as aioredis


def world_key(branch_id: str) -> str:
    return f"lab:world:current:{branch_id}"


def frames_channel(branch_id: str) -> str:
    return f"lab:frames:{branch_id}"


def control_channel(branch_id: str) -> str:
    return f"lab:control:{branch_id}"


HEARTBEAT_KEY = "lab:runtime:heartbeat"


class RedisCache:
    def __init__(self, url: str) -> None:
        self._client = aioredis.from_url(url, decode_responses=True)

    @property
    def client(self) -> aioredis.Redis:
        return self._client

    # ── World projection ──────────────────────────────────────────────────

    async def set_world(self, branch_id: str, world: dict[str, Any]) -> None:
        await self._client.set(world_key(branch_id), json.dumps(world))

    async def get_world(self, branch_id: str) -> dict[str, Any] | None:
        raw = await self._client.get(world_key(branch_id))
        if raw is None:
            return None
        return json.loads(raw)

    async def delete_world(self, branch_id: str) -> None:
        await self._client.delete(world_key(branch_id))

    async def scan_delete(self, pattern: str) -> int:
        """Delete every key matching ``pattern``. Returns count."""
        deleted = 0
        async for key in self._client.scan_iter(match=pattern):
            await self._client.delete(key)
            deleted += 1
        return deleted

    # ── Frames pub/sub ────────────────────────────────────────────────────

    async def publish_frame(self, branch_id: str, frame: dict[str, Any]) -> None:
        await self._client.publish(frames_channel(branch_id), json.dumps(frame))

    async def subscribe_frames(self, branch_id: str) -> AsyncIterator[dict[str, Any]]:
        pubsub = self._client.pubsub()
        await pubsub.subscribe(frames_channel(branch_id))
        try:
            async for msg in pubsub.listen():
                if msg.get("type") != "message":
                    continue
                yield json.loads(msg["data"])
        finally:
            await pubsub.unsubscribe(frames_channel(branch_id))
            await pubsub.close()

    # ── Control channel (play/pause/speed/seed) ───────────────────────────

    async def publish_control(self, branch_id: str, message: dict[str, Any]) -> None:
        await self._client.publish(control_channel(branch_id), json.dumps(message))

    async def subscribe_control(self, branch_id: str) -> AsyncIterator[dict[str, Any]]:
        pubsub = self._client.pubsub()
        await pubsub.subscribe(control_channel(branch_id))
        try:
            async for msg in pubsub.listen():
                if msg.get("type") != "message":
                    continue
                yield json.loads(msg["data"])
        finally:
            await pubsub.unsubscribe(control_channel(branch_id))
            await pubsub.close()

    # ── Heartbeat ─────────────────────────────────────────────────────────

    async def heartbeat(self, ttl_seconds: int = 10) -> None:
        await self._client.set(HEARTBEAT_KEY, "1", ex=ttl_seconds)

    async def is_alive(self) -> bool:
        return bool(await self._client.exists(HEARTBEAT_KEY))

    async def close(self) -> None:
        await self._client.close()
