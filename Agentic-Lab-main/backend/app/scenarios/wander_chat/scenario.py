"""wander_chat scenario: five researchers roaming and chatting in Scitown."""
from __future__ import annotations

from app.engine.agents.profile import AgentProfile
from app.scenarios.base import ScenarioManifest


AGENT_PROFILES: dict[str, AgentProfile] = {
    "alice": AgentProfile(
        name="Alice",
        role="溶液化学研究员",
        goal="探索基地，与同事交流钙钛矿溶液化学的研究心得",
        personality="热情开朗，喜欢主动和人聊天，对新认识的人特别友好。说话简洁直接。",
        background="专攻钙钛矿前驱体溶液配制和薄膜结晶动力学",
        interests=["溶液工程", "结晶动力学", "添加剂筛选", "咖啡"],
        sociability=0.9,
        curiosity=0.7,
        talkativeness=0.8,
        sprite_key="Alex",
    ),
    "bob": AgentProfile(
        name="Bob",
        role="薄膜工艺研究员",
        goal="找到有趣的地方探索，偶尔和同事讨论工艺问题",
        personality="内向安静，更喜欢独处和思考。不会主动搭话，但被问到专业问题时会很健谈。",
        background="负责旋涂、蒸镀等薄膜沉积工艺优化",
        interests=["旋涂工艺", "薄膜形貌", "手套箱操作", "安静的角落"],
        sociability=0.3,
        curiosity=0.8,
        talkativeness=0.3,
        sprite_key="Rob",
    ),
    "charlie": AgentProfile(
        name="Charlie",
        role="表征分析研究员",
        goal="到处走走看看，了解基地各区域的情况",
        personality="好奇心旺盛，什么都想看看。喜欢问问题，对细节特别敏感。",
        background="负责 XRD、SEM、PL 等材料表征和数据分析",
        interests=["XRD分析", "SEM成像", "光谱数据", "到处探索"],
        sociability=0.6,
        curiosity=0.95,
        talkativeness=0.6,
        sprite_key="Lucy",
    ),
    "diana": AgentProfile(
        name="Diana",
        role="器件物理研究员",
        goal="寻找特定的同事讨论器件性能数据",
        personality="目标导向，做事有明确计划。善于倾听，给出有建设性的反馈。",
        background="专攻钙钛矿太阳能电池器件制备和性能优化",
        interests=["器件效率", "IV曲线分析", "界面工程", "稳定性测试"],
        sociability=0.7,
        curiosity=0.5,
        talkativeness=0.5,
        sprite_key="Dan",
    ),
    "eve": AgentProfile(
        name="Eve",
        role="稳定性研究员",
        goal="在基地里随意走动，关注环境对材料的影响",
        personality="细心观察，说话温和。对环境因素特别敏感，经常提醒大家注意实验条件。",
        background="研究钙钛矿材料在不同环境条件下的降解机制",
        interests=["老化测试", "封装技术", "环境监测", "材料稳定性"],
        sociability=0.5,
        curiosity=0.6,
        talkativeness=0.4,
        sprite_key="kid_Abby",
    ),
}


def _world_factory():
    from app.world.wander_chat import initial_world
    from app.engine.core.state import Room, RoomAnchor, RoomBounds
    from app.world.wander_chat.environment import WANDER_TILE_SIZE
    from app.scenarios.wander_chat.facility_tool_registry import FACILITIES

    world = initial_world()

    for fac in FACILITIES:
        px = fac.tile.x * WANDER_TILE_SIZE
        py = fac.tile.y * WANDER_TILE_SIZE
        tool_names = [t.tool_name for t in fac.tools]
        world.rooms[fac.facility_id] = Room(
            id=fac.facility_id,
            name=fac.display_name,
            type="facility",
            status="active",
            agent_ids=[],
            bounds=RoomBounds(
                x=px - WANDER_TILE_SIZE * fac.proximity_radius,
                y=py - WANDER_TILE_SIZE * fac.proximity_radius,
                width=WANDER_TILE_SIZE * fac.proximity_radius * 2,
                height=WANDER_TILE_SIZE * fac.proximity_radius * 2,
            ),
            anchor=RoomAnchor(x=float(px), y=float(py)),
            payload={"tools": tool_names},
        )

    return world


def _runner_factory(sink):
    from app.scenarios.wander_chat.factory import build_runner
    return build_runner(sink, agent_profiles=AGENT_PROFILES)


manifest = ScenarioManifest(
    id="wander_chat",
    label="钙钛矿实验基地（自由漫游 & 学术交流）",
    world_factory=_world_factory,
    runner_factory=_runner_factory,
    agent_profiles=AGENT_PROFILES,
    map_kind="scitown",
)
