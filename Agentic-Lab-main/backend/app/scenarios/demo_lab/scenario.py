"""demo_lab scenario: Alice, Bob, and Charlie collaboratively produce goods."""
from __future__ import annotations

from app.engine.agents.profile import AgentProfile
from app.scenarios.base import ScenarioManifest


AGENT_PROFILES: dict[str, AgentProfile] = {
    "alice": AgentProfile(
        name="Alice",
        role="协调者",
        goal="协调团队高效完成生产任务",
        personality="善于沟通和协调，总是关注全局进度。做事有条理，喜欢先制定计划再行动。",
        interests=["项目管理", "团队协作", "流程优化"],
        sociability=0.9,
        curiosity=0.5,
        talkativeness=0.8,
        sprite_key="Alex",
    ),
    "bob": AgentProfile(
        name="Bob",
        role="执行者",
        goal="快速高效地执行分配的任务",
        personality="行动力强，话不多但执行力一流。喜欢接到任务就立刻干活，不喜欢磨蹭。",
        interests=["动手操作", "效率优化"],
        sociability=0.4,
        curiosity=0.3,
        talkativeness=0.3,
        sprite_key="Rob",
    ),
    "charlie": AgentProfile(
        name="Charlie",
        role="适应者",
        goal="灵活补位，哪里需要去哪里",
        personality="灵活变通，善于观察局势并主动补位。性格随和，容易合作。",
        interests=["随机应变", "团队协作"],
        sociability=0.7,
        curiosity=0.6,
        talkativeness=0.5,
        sprite_key="Lucy",
    ),
}


def _world_factory():
    from app.world.demo_lab import initial_world
    return initial_world()


def _runner_factory(sink):
    from app.scenarios.demo_lab.factory import build_runner
    return build_runner(sink, agent_profiles=AGENT_PROFILES)


def _intent_handlers():
    from app.world.demo_lab.projection import intent_handlers
    return intent_handlers()


manifest = ScenarioManifest(
    id="demo_lab",
    label="Demo Lab (Alice + Bob + Charlie 协作生产)",
    world_factory=_world_factory,
    runner_factory=_runner_factory,
    agent_profiles=AGENT_PROFILES,
    map_kind="programmatic",
    intent_handlers=_intent_handlers(),
    default_task="工坊需要5个产品。流程：井取水/矿场采矿→送仓库→在仓库打包零件→送加工处→生产产品。请你们三人商量分工，高效完成任务。",
    carrying_colors={"water": "#4ea7ff", "ore": "#d4915e", "part": "#b07ab0"},
)
