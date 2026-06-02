"""MCP configuration loading, result parsing, and tool registration.

Config path: backend/config/mcp_config.json (resolved relative to this file).
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from easyagent.tool.manager import ToolManager

logger = logging.getLogger(__name__)

# app/scenarios/mcp_lab/tools.py  →  app/scenarios  →  app  →  backend
_CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "mcp_config.json"


# ------------------------------------------------------------------
# config loading
# ------------------------------------------------------------------

def load_mcp_config() -> dict[str, Any]:
    """Load ``backend/config/mcp_config.json``, resolving ``${ENV_VAR}`` placeholders."""
    with open(_CONFIG_PATH) as f:
        raw = json.load(f)
    for _name, server in raw.get("mcpServers", {}).items():
        auth = server.get("auth")
        if isinstance(auth, str) and auth.startswith("${") and auth.endswith("}"):
            env_var = auth[2:-1]
            resolved = os.getenv(env_var, "")
            server["auth"] = resolved if resolved else None
    return raw


# ------------------------------------------------------------------
# MCP result parsing (compatible with fastmcp 2.x / 3.x)
# ------------------------------------------------------------------

def parse_mcp_result(result: Any) -> dict[str, Any]:
    """Extract a dict from a ``fastmcp.CallToolResult``.

    Priority:
      1. ``result.data`` (dict)
      2. ``result.structuredContent`` (fastmcp 3.x)
      3. ``result.structured_content`` (fastmcp 2.x)
      4. ``result.content[*].text`` → json.loads
      5. ``{"_raw": str(result)}`` fallback
    """
    # 1. result.data
    data = getattr(result, "data", None)
    if isinstance(data, dict):
        return data
    # 2. structuredContent (fastmcp 3.x)
    sc = getattr(result, "structuredContent", None)
    if isinstance(sc, dict):
        return sc
    # 3. structured_content (fastmcp 2.x / older)
    sc = getattr(result, "structured_content", None)
    if isinstance(sc, dict):
        return sc
    # 4. text content fallback
    content = getattr(result, "content", None)
    if isinstance(content, list):
        for block in content:
            text = getattr(block, "text", None)
            if text:
                try:
                    return json.loads(text)
                except (json.JSONDecodeError, TypeError):
                    return {"_raw": text}
    # 5. raw string fallback
    return {"_raw": str(result)}


# ------------------------------------------------------------------
# MCP tool registration (skeleton — populated in Step 2)
# ------------------------------------------------------------------

async def populate_mcp_tools(tm: ToolManager) -> list[str]:
    """Register MCP tools from all configured servers into *tm*.

    Returns the list of server names that were successfully connected.
    """
    from easyagent.mcp import register_mcp_tools, MCPConnectionError

    config = load_mcp_config()
    ok_servers: list[str] = []

    for server_name in ["literature", "perovskite"]:
        try:
            names = await register_mcp_tools(tm, config, servers=[server_name])
            logger.info("MCP '%s': %d tools registered %s", server_name, len(names), names)
            ok_servers.append(server_name)
        except MCPConnectionError:
            logger.warning("MCP '%s' unreachable, skipped", server_name)
        except Exception:
            logger.exception("MCP '%s' unexpected error", server_name)

    return ok_servers
