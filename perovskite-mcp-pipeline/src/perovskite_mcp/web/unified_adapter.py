"""Unified tool adapter — normalizes class-based and async-function tools.

The UnifiedToolRegistry discovers tools from both architectures and wraps them
in a common UnifiedTool interface with a uniform .execute(parameters) method.
"""

from __future__ import annotations

import importlib
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from perovskite_mcp.base_tool import MCPBaseTool
from perovskite_mcp.schemas import MCPToolInput
from perovskite_mcp.web.parameter_schema import (
    ParameterDef,
    infer_parameters_from_class_tool,
    infer_parameters_from_function,
)


@dataclass
class UnifiedResult:
    """Normalized execution result, regardless of tool architecture."""
    success: bool
    tool_name: str
    data: Any = None
    error: Optional[str] = None
    execution_time_ms: float = 0.0
    warnings: list[str] = field(default_factory=list)
    next_actions: list[str] = field(default_factory=list)


@dataclass
class UnifiedTool:
    """Normalized tool wrapping either a MCPBaseTool or an async function."""
    name: str
    description: str
    category: str
    version: str
    architecture: str  # "class_based" or "async_function"
    parameters: list[ParameterDef] = field(default_factory=list)

    _callable: Optional[Callable[..., Any]] = field(default=None, repr=False)
    _class_instance: Optional[MCPBaseTool] = field(default=None, repr=False)

    async def execute(self, parameters: dict[str, Any]) -> UnifiedResult:
        """Execute the tool with the given parameters dict.

        For class-based tools: wraps in MCPToolInput, calls tool.run().
        For async functions: calls func(**parameters) directly.
        """
        start = time.perf_counter()
        try:
            if self.architecture == "class_based" and self._class_instance is not None:
                input_data = MCPToolInput(tool_name=self.name, parameters=parameters)
                output = await self._class_instance.run(input_data)
                elapsed = (time.perf_counter() - start) * 1000
                return UnifiedResult(
                    success=output.success,
                    tool_name=self.name,
                    data=output.data,
                    error=output.error,
                    execution_time_ms=round(elapsed, 3),
                )
            elif self._callable is not None:
                result = await self._callable(**parameters)
                elapsed = (time.perf_counter() - start) * 1000
                return UnifiedResult(
                    success=result.get("success", False),
                    tool_name=self.name,
                    data=result.get("data"),
                    error=result.get("error"),
                    execution_time_ms=round(elapsed, 3),
                    warnings=result.get("warnings", []),
                    next_actions=result.get("next_actions", []),
                )
            else:
                raise RuntimeError(f"Tool '{self.name}' has no callable set")
        except Exception as exc:
            elapsed = (time.perf_counter() - start) * 1000
            return UnifiedResult(
                success=False,
                tool_name=self.name,
                error=str(exc),
                execution_time_ms=round(elapsed, 3),
            )

    def to_schema_dict(self) -> dict[str, Any]:
        """Serialize to the dict format the frontend expects."""
        return {
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "version": self.version,
            "architecture": self.architecture,
            "parameters": [
                {
                    "name": p.name,
                    "type": p.type,
                    "required": p.required,
                    "default": p.default,
                    "description": p.description,
                    "items_type": p.items_type,
                    "properties": p.properties,
                }
                for p in self.parameters
            ],
            "returns": "dict",
        }


class UnifiedToolRegistry:
    """Registry that discovers ALL tools from both architectures.

    Discovery sources:
      1. ToolRegistry singleton → class-based tools (MCPBaseTool subclasses)
      2. config/tools.yaml → mechanism tools (async functions)

    Usage:
        registry = UnifiedToolRegistry()
        registry.discover_all()
        tool = registry.get("octahedral_factor")
        result = await tool.execute({"b_ion": "Pb2+", "x_ion": "I-"})
    """

    def __init__(self) -> None:
        self._tools: dict[str, UnifiedTool] = {}

    def discover_all(self) -> None:
        """Discover and register all tools from all sources."""
        self._discover_class_based()
        self._discover_mechanism()

    def _discover_class_based(self) -> None:
        """Register class-based tools from the ToolRegistry."""
        try:
            from perovskite_mcp.config import Config
            from perovskite_mcp.registry import ToolRegistry
        except ImportError:
            return

        # Suppress Config warnings for mechanism tools (handled separately)
        import logging
        cfg_logger = logging.getLogger("perovskite_mcp.config")
        prev_level = cfg_logger.level
        cfg_logger.setLevel(logging.CRITICAL)
        try:
            config = Config()
            config.load_tools_into_registry()
        except Exception:
            pass
        finally:
            cfg_logger.setLevel(prev_level)

        registry = ToolRegistry()
        for tool_name in registry._tools:
            tool_instance = registry.get_tool(tool_name)
            params = infer_parameters_from_class_tool(tool_instance)
            self._tools[tool_name] = UnifiedTool(
                name=tool_instance.tool_name,
                description=tool_instance.description,
                category=tool_instance.category,
                version=tool_instance.version,
                architecture="class_based",
                parameters=params,
                _callable=tool_instance.execute,
                _class_instance=tool_instance,
            )

    def _discover_mechanism(self) -> None:
        """Register async-function tools from config/tools.yaml."""
        try:
            from perovskite_mcp.config import Config
        except ImportError:
            return

        config = Config()
        raw_data = getattr(config, "_data", None)
        if raw_data is None:
            config._data = config._load()
            raw_data = config._data

        for entry in raw_data.get("tools", []):
            if not entry.get("enabled", True):
                continue
            if entry.get("category") not in ("mechanism", "characterization_prediction", "materials_design"):
                continue

            module_path = entry.get("module_path", "")
            class_name = entry.get("class_name", "")
            if not module_path or not class_name:
                continue

            try:
                # Resolve module path: "tools.mechanism" → "perovskite_mcp.tools.mechanism"
                resolved = module_path.replace("tools.", "perovskite_mcp.tools.")
                module = importlib.import_module(resolved)
                func = getattr(module, class_name, None)
            except (ImportError, AttributeError):
                continue

            if func is None or not callable(func):
                continue

            params = infer_parameters_from_function(func)
            meta = entry.get("metadata", {})

            self._tools[entry["name"]] = UnifiedTool(
                name=entry["name"],
                description=meta.get("description", (func.__doc__ or "").strip().split("\n")[0]),
                category=entry.get("category", "mechanism"),
                version="0.1.0",
                architecture="async_function",
                parameters=params,
                _callable=func,
            )

    def get(self, name: str) -> Optional[UnifiedTool]:
        return self._tools.get(name)

    def list_all(self) -> list[UnifiedTool]:
        return sorted(self._tools.values(), key=lambda t: (t.category, t.name))

    def list_by_category(self, category: str) -> list[UnifiedTool]:
        return [t for t in self._tools.values() if t.category == category]

    @property
    def tool_count(self) -> int:
        return len(self._tools)

    @property
    def categories(self) -> list[str]:
        return sorted({t.category for t in self._tools.values()})
