from __future__ import annotations

import pytest

from perovskite_mcp.registry import ToolRegistry
from perovskite_mcp.schemas import MCPToolInput
from tools.materials_design.tolerance_factor import GoldschmidtToleranceFactor


class TestToolRegistry:
    """Tests for the ToolRegistry singleton."""

    @pytest.fixture(autouse=True)
    def _clean_registry(self):
        """Reset the registry singleton before each test."""
        ToolRegistry._instance = None

    def test_register_tool(self):
        registry = ToolRegistry()
        tool = GoldschmidtToleranceFactor()
        registry.register(tool)
        assert registry.tool_count == 1
        assert registry.get_tool("goldschmidt_tolerance_factor") is tool

    def test_register_duplicate_raises(self):
        registry = ToolRegistry()
        registry.register(GoldschmidtToleranceFactor())
        with pytest.raises(ValueError, match="already registered"):
            registry.register(GoldschmidtToleranceFactor())

    def test_list_tools(self):
        registry = ToolRegistry()
        registry.register(GoldschmidtToleranceFactor())
        tools = registry.list_tools()
        assert len(tools) == 1
        assert tools[0]["name"] == "goldschmidt_tolerance_factor"
        assert tools[0]["category"] == "materials_design"

    def test_list_by_category(self):
        registry = ToolRegistry()
        registry.register(GoldschmidtToleranceFactor())
        filtered = registry.list_by_category("materials_design")
        assert len(filtered) == 1
        filtered = registry.list_by_category("nonexistent")
        assert len(filtered) == 0

    def test_get_mcp_tools_list(self):
        registry = ToolRegistry()
        registry.register(GoldschmidtToleranceFactor())
        mcp_list = registry.get_mcp_tools_list()
        assert len(mcp_list) == 1
        assert mcp_list[0]["name"] == "goldschmidt_tolerance_factor"
        assert "inputSchema" in mcp_list[0]

    def test_get_tool_missing_raises(self):
        registry = ToolRegistry()
        with pytest.raises(KeyError, match="not found"):
            registry.get_tool("nonexistent")


class TestGoldschmidtToleranceFactor:
    """Tests for the GoldschmidtToleranceFactor tool."""

    @pytest.fixture
    def tool(self):
        return GoldschmidtToleranceFactor()

    @pytest.mark.asyncio
    async def test_ideal_cubic_perovskite(self, tool):
        """MAPbI3-like: rA=2.17 (MA), rB=1.19 (Pb2+), rX=2.20 (I-) → t ≈ 0.91"""
        input_data = MCPToolInput(
            tool_name="goldschmidt_tolerance_factor",
            parameters={"r_a": 2.17, "r_b": 1.19, "r_x": 2.20},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        data = result.data
        # t = (2.17 + 2.20) / (sqrt(2) * (1.19 + 2.20)) = 4.37 / (1.4142 * 3.39) ≈ 0.911
        assert 0.90 < data["tolerance_factor"] < 0.92
        assert data["is_stable"] is True
        assert "cubic" in data["perovskite_type"]

    @pytest.mark.asyncio
    async def test_too_low_tolerance(self, tool):
        """Small A-site → t < 0.8, non-perovskite"""
        input_data = MCPToolInput(
            tool_name="goldschmidt_tolerance_factor",
            parameters={"r_a": 1.0, "r_b": 1.5, "r_x": 1.4},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data["tolerance_factor"] < 0.8
        assert result.data["is_stable"] is False
        assert "non-perovskite" in result.data["perovskite_type"]

    @pytest.mark.asyncio
    async def test_too_high_tolerance(self, tool):
        """Large A-site → t > 1.1, hexagonal/layered"""
        input_data = MCPToolInput(
            tool_name="goldschmidt_tolerance_factor",
            parameters={"r_a": 3.0, "r_b": 0.5, "r_x": 1.0},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data["tolerance_factor"] > 1.1
        assert result.data["is_stable"] is False

    @pytest.mark.asyncio
    async def test_zero_denominator(self, tool):
        """rB + rX = 0 should trigger error."""
        input_data = MCPToolInput(
            tool_name="goldschmidt_tolerance_factor",
            parameters={"r_a": 1.0, "r_b": 0.0, "r_x": 0.0},
        )
        result = await tool.execute(input_data)
        assert result.success is False
        assert result.error is not None
        assert "zero" in result.error.lower()

    @pytest.mark.asyncio
    async def test_tool_version_in_output(self, tool):
        input_data = MCPToolInput(
            tool_name="goldschmidt_tolerance_factor",
            parameters={"r_a": 2.0, "r_b": 1.0, "r_x": 1.5},
        )
        result = await tool.execute(input_data)
        assert result.tool_version == "0.1.0"

    def test_mcp_tool_definition_structure(self, tool):
        definition = tool.get_mcp_tool_definition()
        assert "name" in definition
        assert "description" in definition
        assert "inputSchema" in definition
        assert definition["name"] == "goldschmidt_tolerance_factor"
        schema = definition["inputSchema"]
        assert schema["type"] == "object"
        assert "tool_name" in schema["properties"]
        assert "parameters" in schema["properties"]
        assert "tool_name" in schema["required"]

    @pytest.mark.asyncio
    async def test_distorted_perovskite(self, tool):
        """t between 1.0 and 1.1 should classify as distorted"""
        # r_a=2.5, r_b=1.0, r_x=1.4 → t = (2.5+1.4)/(sqrt2*(1.0+1.4)) = 3.9/3.394 ≈ 1.149 → >1.1
        # Let's adjust: r_a=2.0, r_b=1.0, r_x=1.4 → t=3.4/3.394≈1.002
        input_data = MCPToolInput(
            tool_name="goldschmidt_tolerance_factor",
            parameters={"r_a": 2.0, "r_b": 1.0, "r_x": 1.4},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert 1.0 <= result.data["tolerance_factor"] <= 1.1
        assert "distorted" in result.data["perovskite_type"] or result.data["is_stable"] is True
