"""mcp_lab scenario: single-agent MCP-enabled research assistant."""
from __future__ import annotations

from app.engine.agents.profile import AgentProfile
from app.scenarios.base import ScenarioManifest


ASSISTANT_PROFILE: dict[str, AgentProfile] = {
    "assistant": AgentProfile(
        name="MCP Assistant",
        role="研究助手",
        goal="利用文献检索和钙钛矿计算工具完成材料科学研究任务",
        personality="专业的材料科学研究助手，善于使用工具解决问题。",
        interests=["钙钛矿材料", "文献检索", "计算材料学"],
        sociability=0.5,
        curiosity=0.9,
        talkativeness=0.7,
        sprite_key="Alex",
    ),
}


def _world_factory():
    from app.engine.core.state import Agent, Position, TileCoord
    from app.world.demo_lab import initial_world
    from app.world.demo_lab.environment import TILE_SIZE
    world = initial_world()
    world.agents["assistant"] = Agent(
        id="assistant", name="MCP Assistant", role="worker",
        status="idle", current_room_id="home",
        position=Position.from_tile(TileCoord(4, 4), TILE_SIZE),
    )
    world.rooms["home"].agent_ids.append("assistant")
    return world


def _runner_factory(sink):
    from app.scenarios.mcp_lab.factory import build_runner
    return build_runner(sink, agent_profiles=ASSISTANT_PROFILE)


manifest = ScenarioManifest(
    id="mcp_lab",
    label="MCP Lab (文献检索 + 钙钛矿计算)",
    world_factory=_world_factory,
    runner_factory=_runner_factory,
    agent_profiles=ASSISTANT_PROFILE,
    map_kind="programmatic",
    default_task="搜索 2 篇关于 perovskite solar cell stability 的文献，使用 retrieve_and_extract 工具，不要下载 PDF。",
)
