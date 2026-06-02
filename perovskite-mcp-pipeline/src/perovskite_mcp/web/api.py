"""FastAPI application for the Perovskite MCP Tool Testing Console.

Provides REST endpoints for tool discovery and execution, plus serves
the single-page frontend console.

Usage:
    perovskite-console              # CLI entry point
    python -m perovskite_mcp.web.api  # module invocation
    uvicorn perovskite_mcp.web.api:create_app --factory --reload
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from perovskite_mcp.web.unified_adapter import UnifiedResult, UnifiedToolRegistry

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Pydantic API models
# ---------------------------------------------------------------------------


class ToolParameterResponse(BaseModel):
    name: str
    type: str
    required: bool = False
    default: Any = None
    description: str = ""
    items_type: Optional[str] = None


class ToolSchemaResponse(BaseModel):
    name: str
    description: str
    category: str
    version: str
    architecture: str
    parameters: list[ToolParameterResponse]
    returns: str = "dict"


class ToolExecuteRequest(BaseModel):
    tool_name: str = Field(..., description="Tool name to invoke")
    parameters: dict[str, Any] = Field(default_factory=dict)


class ToolExecuteResponse(BaseModel):
    success: bool
    tool_name: str
    data: Any = None
    error: Optional[str] = None
    execution_time_ms: float = 0.0
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)


class ToolListResponse(BaseModel):
    total: int
    tools: list[ToolSchemaResponse]
    categories: list[str]


class HealthResponse(BaseModel):
    status: str
    tool_count: int
    categories: list[str]


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------

_registry: Optional[UnifiedToolRegistry] = None


def _get_registry() -> UnifiedToolRegistry:
    global _registry
    if _registry is None:
        _registry = UnifiedToolRegistry()
        _registry.discover_all()
    return _registry


def _unified_result_to_response(result: UnifiedResult) -> dict[str, Any]:
    return {
        "success": result.success,
        "tool_name": result.tool_name,
        "data": result.data,
        "error": result.error,
        "execution_time_ms": result.execution_time_ms,
        "warnings": result.warnings,
        "next_actions": result.next_actions,
    }


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="Perovskite MCP Tool Console",
        description="Interactive testing console for perovskite research MCP tools",
        version="0.1.0",
    )

    registry = _get_registry()
    static_dir = Path(__file__).resolve().parent / "static"

    # ---- Static frontend ----

    @app.get("/")
    async def serve_console():
        return FileResponse(static_dir / "console.html")

    # ---- API routes ----

    @app.get("/api/health")
    async def health_check() -> HealthResponse:
        return HealthResponse(
            status="healthy",
            tool_count=registry.tool_count,
            categories=registry.categories,
        )

    @app.get("/api/categories")
    async def list_categories():
        cats = registry.categories
        return {
            "total": len(cats),
            "categories": [
                {
                    "name": c,
                    "tool_count": len(registry.list_by_category(c)),
                }
                for c in cats
            ],
        }

    @app.get("/api/tools")
    async def list_tools(category: Optional[str] = None) -> ToolListResponse:
        if category:
            tools = registry.list_by_category(category)
        else:
            tools = registry.list_all()

        schemas = []
        for t in tools:
            d = t.to_schema_dict()
            schemas.append(ToolSchemaResponse(**d))

        return ToolListResponse(
            total=len(schemas),
            tools=schemas,
            categories=registry.categories,
        )

    @app.get("/api/tools/{tool_name}")
    async def get_tool(tool_name: str):
        tool = registry.get(tool_name)
        if tool is None:
            return JSONResponse(
                status_code=404,
                content={"error": f"Tool '{tool_name}' not found"},
            )
        return ToolSchemaResponse(**tool.to_schema_dict())

    @app.post("/api/tools/{tool_name}/execute")
    async def execute_tool(tool_name: str, body: ToolExecuteRequest):
        tool = registry.get(tool_name)
        if tool is None:
            return JSONResponse(
                status_code=404,
                content={
                    "success": False,
                    "tool_name": tool_name,
                    "error": f"Tool '{tool_name}' not found",
                },
            )
        result = await tool.execute(body.parameters)
        return _unified_result_to_response(result)

    return app


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def main():
    """Entry point for `perovskite-console` script."""
    import uvicorn

    uvicorn.run(
        "perovskite_mcp.web.api:create_app",
        host="0.0.0.0",
        port=8080,
        reload=True,
        factory=True,
    )


if __name__ == "__main__":
    main()
