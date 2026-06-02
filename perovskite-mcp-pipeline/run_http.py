"""HTTP transport entry point for perovskite MCP server.

Usage::

    cd perovskite-mcp-pipeline
    python run_http.py

Environment variables:
    MCP_HOST  — bind address (default 0.0.0.0)
    MCP_PORT  — bind port (default 7861)
"""
import os

from perovskite_mcp.config import Config
from perovskite_mcp.server import create_mcp_server

# Load tools from config/tools.yaml into the singleton registry *before*
# creating the MCP server, otherwise only built-in tools (health_check,
# list_available_tools) will be advertised.
Config().load_tools_into_registry()

mcp = create_mcp_server()

# Programmatically configure settings — mcp.server.FastMCP.run() does not
# accept host/port kwargs; it reads from self.settings.
mcp.settings.host = os.getenv("MCP_HOST", "0.0.0.0")
mcp.settings.port = int(os.getenv("MCP_PORT", "7861"))
mcp.settings.stateless_http = True

mcp.run(transport="streamable-http")
