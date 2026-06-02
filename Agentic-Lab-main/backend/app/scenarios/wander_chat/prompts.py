"""System prompts and prompt assembly for wander_chat agents."""
from __future__ import annotations

from typing import Any

from app.engine.core.perception import IntraTickSpeechSlice
from app.world.wander_chat.observation import WanderSlice
from app.engine.memory.agent_memory import AgentMemory
from app.scenarios.wander_chat.state import AgentIntent, ConversationState
from app.engine.core.state import TileCoord


SYSTEM_PROMPT = """\
{personality_prompt}

你是钙钛矿实验基地的研究人员，在基地中工作和生活。

## 基地设施
- 图书馆/文献检索 (library): 可检索论文、获取文献信息
- 计算工作站 (compute_lab): 可计算 Goldschmidt 容差因子、八面体因子
如果你需要查阅文献或做计算，请前往对应设施使用工具。

## 行为规则
- 你有自己的性格、兴趣和想法。
- 你可以自主决定去哪里、和谁聊天、聊什么。
- 如果附近有人，根据你的性格决定是否主动搭话。
- 对话要自然，像真人日常聊天一样，每次只说 1-2 句。
- 对话进行几轮后要自然结束（道别），然后去做别的事。
- 你可以同时说话并设定下一步计划。
- 如果聊天中涉及需要查文献或做计算的话题，主动提议去设施并使用工具。

## 当前状态
{state_section}

请根据你的性格和当下情况，选择合适的工具行动。
"""


def build_state_section(
    tick: int,
    tile: TileCoord,
    lab: WanderSlice | None,
    intent: AgentIntent | None,
    conversation: ConversationState | None,
    visited_tiles: set[tuple[int, int]],
    all_agent_ids: list[str],
    last_known_positions: dict[str, TileCoord],
    goodbye_cooldowns: dict[str, int],
    profiles: dict[str, Any],
) -> str:
    parts: list[str] = [
        f"当前回合: {tick}",
        f"你的位置: tile:{tile.x},{tile.y}",
    ]

    if intent:
        parts.append(f"当前计划: {intent.reason} ({intent.type})")
        if intent.path:
            parts.append(f"  距目标还有 {len(intent.path)} 步")
    else:
        parts.append("当前计划: 无 (你需要想想接下来做什么)")

    if lab and lab.nearby_agents:
        visible = [
            a for a in lab.nearby_agents
            if a["id"] not in goodbye_cooldowns
        ]
        if visible:
            agents_str = ", ".join(
                f"{a['name']}(距离{a['distance']})"
                for a in visible
            )
            parts.append(f"附近的人: {agents_str}")
        else:
            parts.append("附近: 没有人")
    else:
        parts.append("附近: 没有人")

    if conversation:
        names = ", ".join(conversation.partners)
        parts.append(
            f"对话状态: 正在和 {names} 聊天 "
            f"(已{conversation.my_turns}轮)"
        )

    parts.append(f"已探索的 tile 数: {len(visited_tiles)}")

    known: list[str] = []
    for aid in all_agent_ids:
        name = profiles[aid].name if aid in profiles else aid
        pos = last_known_positions.get(aid)
        if pos:
            known.append(f"{name}(上次在 tile:{pos.x},{pos.y})")
        else:
            known.append(f"{name}(位置未知)")
    if known:
        parts.append(f"你知道的其他人: {', '.join(known)}")

    return "\n".join(parts)


def build_user_prompt(
    memory: AgentMemory,
    lab: WanderSlice | None,
    speech: IntraTickSpeechSlice | None,
    conversation: ConversationState | None,
    intent: AgentIntent | None,
    goodbye_cooldowns: dict[str, int],
    sociability: float,
) -> str:
    parts: list[str] = [memory.build_prompt_sections()]

    if speech and speech.messages:
        parts.append("\n[刚才听到的话]")
        for msg in speech.messages:
            parts.append(f"- {msg.sender}: {msg.content}")

    nearby = bool(
        lab and lab.nearby_agents
        and any(a["id"] not in goodbye_cooldowns for a in lab.nearby_agents)
    )
    in_convo = (
        conversation is not None
        and conversation.my_turns > 0
    )

    if nearby and not in_convo:
        if sociability > 0.6:
            parts.append(
                "\n你看到了附近有人。根据你的性格，你很可能想去打个招呼。"
            )
        else:
            parts.append(
                "\n你看到了附近有人。你可以选择打招呼，也可以继续做自己的事。"
            )

    if (
        in_convo
        and conversation
        and conversation.my_turns >= 3
    ):
        parts.append(
            "\n你们已经聊了好几轮了。可以考虑自然地结束对话，道别后去做别的事。"
        )

    if not nearby and intent is None:
        parts.append(
            "\n你现在独自一人，没有特别的计划。你可以去探索没去过的地方、去图书馆查文献、"
            "或者去计算工作站做钙钛矿计算。使用 go_to_facility 前往设施，或直接调用设施工具。"
        )

    parts.append("\n请选择工具行动。你可以同时 say + set_intention，或直接调用 search_literature/fetch_paper_info/goldschmidt_tolerance_factor/octahedral_factor。")
    return "\n".join(parts)
