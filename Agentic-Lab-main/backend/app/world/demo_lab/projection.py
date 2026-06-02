"""demo_lab intent handlers."""
from __future__ import annotations

from typing import Any

from app.engine.core.projection import ApplyResult, IntentHandler, IntentRejected
from app.engine.core.state import LogEntry, WorldState


def apply_pickup_water(
    world: WorldState,
    actor: str,
    payload: dict[str, Any],
    *,
    timestamp: str,
    event_id: str,
) -> ApplyResult:
    agent = world.agents.get(actor)
    if agent is None:
        raise IntentRejected(f"unknown agent {actor}")
    if agent.carrying is not None:
        raise IntentRejected(f"{actor} already carrying {agent.carrying}")
    if agent.current_room_id != "well":
        raise IntentRejected("must be at the well to pick up water")

    agent.carrying = "water"
    agent.status = "working"

    log = LogEntry(
        id=f"log_{event_id}",
        time=timestamp,
        type="agent.pickup",
        source_id=actor,
        message=f"{agent.name} 在井旁打了一桶水",
    )
    return ApplyResult(
        patch={"agents": [{"id": actor, "status": "working", "carrying": "water"}]},
        log=log,
    )


def apply_pickup_ore(
    world: WorldState,
    actor: str,
    payload: dict[str, Any],
    *,
    timestamp: str,
    event_id: str,
) -> ApplyResult:
    agent = world.agents.get(actor)
    if agent is None:
        raise IntentRejected(f"unknown agent {actor}")
    if agent.carrying is not None:
        raise IntentRejected(f"{actor} already carrying {agent.carrying}")
    if agent.current_room_id != "mine":
        raise IntentRejected("must be at the mine to pick up ore")

    agent.carrying = "ore"
    agent.status = "working"

    log = LogEntry(
        id=f"log_{event_id}",
        time=timestamp,
        type="agent.pickup",
        source_id=actor,
        message=f"{agent.name} 在矿场采了一块矿石",
    )
    return ApplyResult(
        patch={"agents": [{"id": actor, "status": "working", "carrying": "ore"}]},
        log=log,
    )


def apply_deliver(
    world: WorldState,
    actor: str,
    payload: dict[str, Any],
    *,
    timestamp: str,
    event_id: str,
) -> ApplyResult:
    agent = world.agents.get(actor)
    if agent is None:
        raise IntentRejected(f"unknown agent {actor}")
    if agent.carrying is None:
        raise IntentRejected(f"{actor} is not carrying anything")

    room_id = agent.current_room_id
    room = world.rooms.get(room_id)
    if room is None:
        raise IntentRejected(f"unknown room {room_id!r}")

    if room_id == "storage":
        item = agent.carrying
        if item == "water":
            room.payload["water_stored"] = int(room.payload.get("water_stored", 0)) + 1
        elif item == "ore":
            room.payload["ore_stored"] = int(room.payload.get("ore_stored", 0)) + 1
        else:
            raise IntentRejected(f"cannot store {item} in storage")
        agent.carrying = None
        agent.status = "idle"
        item_name = "水" if item == "water" else "矿石"
        log = LogEntry(
            id=f"log_{event_id}", time=timestamp, type="agent.deliver",
            source_id=actor,
            message=f"{agent.name} 向仓库存入了{item_name} (水:{room.payload['water_stored']} 矿:{room.payload['ore_stored']})",
        )
    elif room_id == "factory":
        if agent.carrying != "part":
            raise IntentRejected("only parts can be delivered to factory")
        room.payload["parts_stored"] = int(room.payload.get("parts_stored", 0)) + 1
        agent.carrying = None
        agent.status = "idle"
        log = LogEntry(
            id=f"log_{event_id}", time=timestamp, type="agent.deliver",
            source_id=actor,
            message=f"{agent.name} 向加工处交付了零件 (零件:{room.payload['parts_stored']})",
        )
    else:
        raise IntentRejected(f"cannot deliver at {room_id}")

    return ApplyResult(
        patch={
            "agents": [{"id": actor, "status": "idle", "carrying": None}],
            "rooms": [{"id": room_id, "payload": dict(room.payload)}],
        },
        log=log,
    )


def apply_pack(
    world: WorldState,
    actor: str,
    payload: dict[str, Any],
    *,
    timestamp: str,
    event_id: str,
) -> ApplyResult:
    agent = world.agents.get(actor)
    if agent is None:
        raise IntentRejected(f"unknown agent {actor}")
    if agent.carrying is not None:
        raise IntentRejected(f"{actor} already carrying {agent.carrying}")
    if agent.current_room_id != "storage":
        raise IntentRejected("must be at storage to pack")

    storage = world.rooms.get("storage")
    if storage is None:
        raise IntentRejected("storage room missing")
    water = int(storage.payload.get("water_stored", 0))
    ore = int(storage.payload.get("ore_stored", 0))
    if water < 1 or ore < 1:
        raise IntentRejected(f"仓库材料不足 (水:{water} 矿:{ore})，需要各1份")

    storage.payload["water_stored"] = water - 1
    storage.payload["ore_stored"] = ore - 1
    agent.carrying = "part"
    agent.status = "working"

    log = LogEntry(
        id=f"log_{event_id}", time=timestamp, type="agent.pack",
        source_id=actor,
        message=f"{agent.name} 在仓库打包了一个零件 (剩余 水:{water-1} 矿:{ore-1})",
    )
    return ApplyResult(
        patch={
            "agents": [{"id": actor, "status": "working", "carrying": "part"}],
            "rooms": [{"id": "storage", "payload": dict(storage.payload)}],
        },
        log=log,
    )


def apply_produce(
    world: WorldState,
    actor: str,
    payload: dict[str, Any],
    *,
    timestamp: str,
    event_id: str,
) -> ApplyResult:
    agent = world.agents.get(actor)
    if agent is None:
        raise IntentRejected(f"unknown agent {actor}")
    if agent.current_room_id != "factory":
        raise IntentRejected("must be at factory to produce")

    factory = world.rooms.get("factory")
    if factory is None:
        raise IntentRejected("factory room missing")
    parts = int(factory.payload.get("parts_stored", 0))
    if parts < 1:
        raise IntentRejected(f"加工处没有零件 (零件:{parts})")

    factory.payload["parts_stored"] = parts - 1
    factory.payload["products"] = int(factory.payload.get("products", 0)) + 1

    products = int(factory.payload["products"])
    capacity = int(factory.payload.get("capacity", 5))
    completed = products >= capacity

    log = LogEntry(
        id=f"log_{event_id}", time=timestamp, type="agent.produce",
        source_id=actor,
        message=(
            f"{agent.name} 在加工处生产了一个产品 (产品:{products}/{capacity})"
            + ("，目标达成！" if completed else "")
        ),
    )
    return ApplyResult(
        patch={
            "agents": [{"id": actor, "status": "idle"}],
            "rooms": [{"id": "factory", "payload": dict(factory.payload)}],
        },
        log=log,
    )


def intent_handlers() -> dict[str, IntentHandler]:
    return {
        "pickup_water": apply_pickup_water,
        "pickup_ore": apply_pickup_ore,
        "deliver": apply_deliver,
        "pack": apply_pack,
        "produce": apply_produce,
    }
