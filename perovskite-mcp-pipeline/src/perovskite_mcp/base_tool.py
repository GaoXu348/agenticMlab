from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import Any

from .schemas import MCPToolInput, MCPToolOutput

logger = logging.getLogger(__name__)


class MCPBaseTool(ABC):
    """Abstract base class for all MCP tools in the pipeline.

    Subclasses must define: tool_name, description, version, category
    and implement: execute()
    """

    # Subclasses must override these
    tool_name: str
    description: str
    version: str = "0.1.0"
    category: str = "general"

    def get_input_schema(self) -> type[MCPToolInput]:
        """Return the standard MCP tool input schema."""
        return MCPToolInput

    def get_output_schema(self) -> type[MCPToolOutput]:
        """Return the standard MCP tool output schema."""
        return MCPToolOutput

    @abstractmethod
    async def execute(self, input_data: MCPToolInput) -> MCPToolOutput:
        """Execute the tool with given input and return output.

        Args:
            input_data: Standardized MCP tool input.

        Returns:
            MCPToolOutput with success status and data or error.
        """
        ...

    def get_mcp_tool_definition(self) -> dict[str, Any]:
        """Return the MCP protocol tool definition dictionary.

        This is the schema that MCP clients use to discover and invoke the tool.
        """
        return {
            "name": self.tool_name,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": {
                    "tool_name": {
                        "type": "string",
                        "description": "Name of the tool to execute",
                    },
                    "parameters": {
                        "type": "object",
                        "description": "Tool-specific parameters",
                    },
                    "context": {
                        "type": "object",
                        "description": "Optional execution context",
                    },
                },
                "required": ["tool_name", "parameters"],
            },
        }

    def _build_output(
        self,
        success: bool,
        data: Any = None,
        error: str | None = None,
        elapsed_ms: float = 0.0,
    ) -> MCPToolOutput:
        """Helper to build a standardized MCPToolOutput."""
        return MCPToolOutput(
            success=success,
            data=data,
            error=error,
            execution_time_ms=elapsed_ms,
            tool_version=self.version,
        )

    async def run(self, input_data: MCPToolInput) -> MCPToolOutput:
        """Wrapper that times execution and handles top-level exceptions."""
        start = time.perf_counter()
        try:
            logger.info("Executing tool '%s' (v%s)", self.tool_name, self.version)
            result = await self.execute(input_data)
            elapsed = (time.perf_counter() - start) * 1000
            result.execution_time_ms = round(elapsed, 3)
            if result.success:
                logger.info(
                    "Tool '%s' completed in %.2f ms", self.tool_name, result.execution_time_ms
                )
            else:
                logger.error("Tool '%s' failed: %s", self.tool_name, result.error)
            return result
        except Exception as exc:
            elapsed = (time.perf_counter() - start) * 1000
            logger.exception("Tool '%s' raised unhandled exception", self.tool_name)
            return self._build_output(
                success=False,
                error=str(exc),
                elapsed_ms=round(elapsed, 3),
            )
