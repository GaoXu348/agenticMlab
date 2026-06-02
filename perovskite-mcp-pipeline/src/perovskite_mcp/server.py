from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

from mcp.server import FastMCP

from .registry import ToolRegistry
from .schemas import MCPToolInput

_server: FastMCP | None = None


def create_mcp_server(name: str = "perovskite-mcp-server") -> FastMCP:
    """Create and configure the MCP server with all registered tools.

    This function:
    1. Creates a FastMCP server instance
    2. Loads all tools from the ToolRegistry
    3. Registers each tool as an MCP tool handler
    4. Adds built-in utility tools (health check, tool listing)

    Args:
        name: Server name displayed to MCP clients.

    Returns:
        Configured FastMCP server ready to run.
    """
    global _server
    _server = FastMCP(name)
    registry = ToolRegistry()

    # Register each tool from the registry as an MCP handler
    for tool_info in registry.list_tools():
        tool_name = tool_info["name"]
        tool = registry.get_tool(tool_name)

        # Create a closure to capture the specific tool instance
        def make_handler(t: type(tool) = tool):
            async def handler(input_data: dict) -> dict:
                model_input = MCPToolInput(**input_data)
                result = await t.run(model_input)
                return result.model_dump()

            return handler

        handler = make_handler()
        handler.__name__ = tool_name

        tool_def = tool.get_mcp_tool_definition()
        _server.tool(
            name=tool_def["name"],
            description=tool_def["description"],
        )(handler)

        logger.info("Registered MCP handler for tool: %s", tool_name)

    # Built-in health check tool
    @_server.tool(name="health_check", description="Return server health status")
    async def health_check() -> dict:
        return {
            "status": "healthy",
            "server": name,
            "registered_tools": registry.tool_count,
            "categories": list(
                {t["category"] for t in registry.list_tools()}
            ),
        }

    # Built-in tool discovery tool
    @_server.tool(
        name="list_available_tools",
        description="List all available perovskite MCP tools with metadata",
    )
    async def list_available_tools(category: str | None = None) -> dict:
        if category:
            tools = registry.list_by_category(category)
        else:
            tools = registry.list_tools()
        return {"total": len(tools), "tools": tools}

    return _server


def get_server() -> FastMCP | None:
    """Get the current MCP server instance, if created."""
    return _server
