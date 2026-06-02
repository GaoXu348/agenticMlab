"""Facility-tool registry: maps MCP-style tools to physical facilities on the Scitown map.

Each facility has a tile position, display name, proximity radius (Manhattan distance),
and a list of allowed tool names. Agents must be within the radius to call a tool.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.engine.core.state import TileCoord

# Scitown map: 2560x1600 px, tile_size=16 → 160x100 tiles
# Agent spawns: alice(46,36), bob(117,36), charlie(52,86), diana(119,84), eve(88,42)


@dataclass(frozen=True)
class FacilityTool:
    """A single tool hosted at a facility."""

    tool_name: str
    description: str
    parameters: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Facility:
    facility_id: str
    display_name: str
    tile: TileCoord
    proximity_radius: int = 3  # Manhattan distance
    tools: list[FacilityTool] = field(default_factory=list)

    def is_agent_in_range(self, agent_tile: TileCoord) -> bool:
        dist = abs(agent_tile.x - self.tile.x) + abs(agent_tile.y - self.tile.y)
        return dist <= self.proximity_radius

    def find_tool(self, tool_name: str) -> FacilityTool | None:
        for t in self.tools:
            if t.tool_name == tool_name:
                return t
        return None


# ── Facility definitions ─────────────────────────────────────────────

FACILITIES: list[Facility] = [
    Facility(
        facility_id="library",
        display_name="图书馆/文献检索",
        tile=TileCoord(38, 22),
        proximity_radius=3,
        tools=[
            FacilityTool(
                tool_name="search_literature",
                description="在文献数据库中检索论文，输入英文 topic 关键词",
                parameters={
                    "type": "object",
                    "properties": {
                        "topic": {"type": "string", "description": "英文检索关键词"},
                        "top_k": {"type": "integer", "description": "返回篇数，默认5"},
                    },
                    "required": ["topic"],
                },
            ),
            FacilityTool(
                tool_name="fetch_paper_info",
                description="按 DOI 获取单篇论文元数据",
                parameters={
                    "type": "object",
                    "properties": {
                        "doi": {"type": "string", "description": "论文 DOI"},
                    },
                    "required": ["doi"],
                },
            ),
        ],
    ),
    Facility(
        facility_id="compute_lab",
        display_name="计算工作站",
        tile=TileCoord(124, 48),
        proximity_radius=3,
        tools=[
            FacilityTool(
                tool_name="goldschmidt_tolerance_factor",
                description="从 A, B, X 离子半径计算 Goldschmidt 容差因子，返回容差值、稳定性预测",
                parameters={
                    "type": "object",
                    "properties": {
                        "r_a": {"type": "number", "description": "A 位阳离子半径 (Å), 如 Cs+≈1.67"},
                        "r_b": {"type": "number", "description": "B 位阳离子半径 (Å), 如 Pb2+≈1.19"},
                        "r_x": {"type": "number", "description": "X 位阴离子半径 (Å), 如 I-≈2.2"},
                    },
                    "required": ["r_a", "r_b", "r_x"],
                },
            ),
            FacilityTool(
                tool_name="octahedral_factor",
                description="计算八面体因子 r_b/r_x，评估八面体稳定性",
                parameters={
                    "type": "object",
                    "properties": {
                        "r_b": {"type": "number", "description": "B 位阳离子半径 (Å)"},
                        "r_x": {"type": "number", "description": "X 位阴离子半径 (Å)"},
                    },
                    "required": ["r_b", "r_x"],
                },
            ),
        ],
    ),
]


def find_facility_for_tool(tool_name: str) -> Facility | None:
    """Return the Facility that hosts *tool_name*, or None."""
    for f in FACILITIES:
        if f.find_tool(tool_name):
            return f
    return None


def find_tool_by_name(tool_name: str) -> FacilityTool | None:
    """Return the FacilityTool definition, or None."""
    for f in FACILITIES:
        t = f.find_tool(tool_name)
        if t:
            return t
    return None


def all_facility_tool_schemas() -> list[dict[str, Any]]:
    """Build OpenAI-style tool schemas for all facility tools."""
    schemas: list[dict[str, Any]] = []
    for f in FACILITIES:
        for t in f.tools:
            schemas.append({
                "type": "function",
                "function": {
                    "name": t.tool_name,
                    "description": f"[需在「{f.display_name}」使用] {t.description}",
                    "parameters": t.parameters,
                },
            })
    return schemas
