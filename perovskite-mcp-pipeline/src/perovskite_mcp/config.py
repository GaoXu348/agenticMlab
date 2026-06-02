from __future__ import annotations

import importlib
import logging
import os
from pathlib import Path
from typing import Any, Optional

import yaml

from .base_tool import MCPBaseTool
from .registry import ToolRegistry

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent.parent / "config" / "tools.yaml"


class Config:
    """Configuration manager for the perovskite MCP pipeline.

    Loads tool registry configuration from YAML and supports
    environment variable overrides with the prefix ``PEROVSKITE_MCP_``.
    """

    def __init__(self, config_path: str | Path | None = None):
        self._config_path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
        self._data: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        if not self._config_path.exists():
            logger.warning("Config file not found at %s, using defaults", self._config_path)
            self._data = {}
            return

        with open(self._config_path) as f:
            self._data = yaml.safe_load(f) or {}
        logger.info("Loaded config from %s", self._config_path)

        # Apply environment variable overrides
        self._apply_env_overrides()

    def _apply_env_overrides(self) -> None:
        """Override config values with PEROVSKITE_MCP_* environment variables."""
        prefix = "PEROVSKITE_MCP_"
        for key, value in os.environ.items():
            if key.startswith(prefix):
                config_key = key[len(prefix):].lower()
                # Try to parse as the appropriate type
                if value.lower() in ("true", "false"):
                    value = value.lower() == "true"  # type: ignore[assignment]
                elif value.isdigit():
                    value = int(value)  # type: ignore[assignment]
                self._data[config_key] = value
                logger.debug("Env override: %s = %s", config_key, value)

    def get(self, key: str, default: Any = None) -> Any:
        """Get a configuration value by dotted key path."""
        keys = key.split(".")
        node = self._data
        for k in keys:
            if isinstance(node, dict) and k in node:
                node = node[k]
            else:
                return default
        return node

    def get_server_config(self) -> dict[str, Any]:
        """Return server-specific configuration."""
        return self._data.get("server", {})

    def get_agent_config(self) -> dict[str, Any]:
        """Return Agent Lab OS integration configuration."""
        return self._data.get("agent_config", {})

    def get_enabled_tools(self) -> list[dict[str, Any]]:
        """Return list of enabled tool configurations from the config file."""
        tools = self._data.get("tools", [])
        return [t for t in tools if t.get("enabled", True)]

    def load_tools_into_registry(self) -> ToolRegistry:
        """Import and register all enabled tools from config into the ToolRegistry.

        Returns:
            The populated ToolRegistry singleton.
        """
        registry = ToolRegistry()
        for tool_cfg in self.get_enabled_tools():
            module_path = tool_cfg.get("module_path")
            class_name = tool_cfg.get("class_name")
            if not module_path or not class_name:
                logger.warning("Skipping tool entry with missing module_path/class_name: %s", tool_cfg)
                continue

            try:
                module = importlib.import_module(module_path)
                tool_cls = getattr(module, class_name)
                tool_instance: MCPBaseTool = tool_cls()
                registry.register(tool_instance)
            except (ImportError, AttributeError, TypeError) as exc:
                logger.error(
                    "Failed to load tool '%s' from %s.%s: %s",
                    tool_cfg.get("name", "unknown"),
                    module_path,
                    class_name,
                    exc,
                )

        return registry
