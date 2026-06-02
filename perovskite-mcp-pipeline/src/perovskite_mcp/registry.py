from __future__ import annotations

import logging
from typing import Any, Optional

from .base_tool import MCPBaseTool

logger = logging.getLogger(__name__)


class ToolRegistry:
    """Singleton registry for managing MCP tool instances.

    All tools must be registered before they can be discovered by the MCP server.
    """

    _instance: Optional["ToolRegistry"] = None

    def __new__(cls) -> "ToolRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._tools: dict[str, MCPBaseTool] = {}
        return cls._instance

    def register(self, tool: MCPBaseTool) -> None:
        """Register a tool instance.

        Args:
            tool: An instance of a class inheriting from MCPBaseTool.

        Raises:
            ValueError: If a tool with the same name is already registered.
        """
        if tool.tool_name in self._tools:
            raise ValueError(
                f"Tool '{tool.tool_name}' is already registered. "
                f"Use unregister() first or check for duplicate names."
            )
        self._tools[tool.tool_name] = tool
        logger.info("Registered tool: %s (category=%s)", tool.tool_name, tool.category)

    def unregister(self, name: str) -> None:
        """Remove a tool from the registry."""
        if name in self._tools:
            del self._tools[name]
            logger.info("Unregistered tool: %s", name)

    def get_tool(self, name: str) -> MCPBaseTool:
        """Retrieve a tool by name.

        Raises:
            KeyError: If no tool with the given name is registered.
        """
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' not found in registry")
        return self._tools[name]

    def list_tools(self) -> list[dict[str, Any]]:
        """Return metadata for all registered tools."""
        return [
            {
                "name": t.tool_name,
                "description": t.description,
                "version": t.version,
                "category": t.category,
            }
            for t in self._tools.values()
        ]

    def get_mcp_tools_list(self) -> list[dict[str, Any]]:
        """Return the MCP tool definition list for all registered tools.

        This is the payload used during MCP server initialization to advertise tools.
        """
        return [tool.get_mcp_tool_definition() for tool in self._tools.values()]

    def list_by_category(self, category: str) -> list[dict[str, Any]]:
        """List tools filtered by category.

        Args:
            category: Category name to filter by.

        Returns:
            List of tool metadata dicts matching the category.
        """
        return [
            info for info in self.list_tools() if info["category"] == category
        ]

    @property
    def tool_count(self) -> int:
        return len(self._tools)
