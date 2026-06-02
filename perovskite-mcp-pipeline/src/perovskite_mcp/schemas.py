from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class MCPToolInput(BaseModel):
    """Standard input schema for all MCP tools."""

    tool_name: str = Field(..., description="Name of the tool to execute")
    parameters: dict = Field(default_factory=dict, description="Tool-specific parameters")
    context: Optional[dict] = Field(default=None, description="Optional execution context")


class MCPToolOutput(BaseModel):
    """Standard output schema for all MCP tools."""

    success: bool = Field(..., description="Whether the tool executed successfully")
    data: Any = Field(default=None, description="Output data from the tool")
    error: Optional[str] = Field(default=None, description="Error message if execution failed")
    execution_time_ms: float = Field(default=0.0, description="Execution time in milliseconds")
    tool_version: str = Field(default="0.1.0", description="Version of the tool")


class PerovskiteFormula(BaseModel):
    """Pydantic model for a perovskite chemical formula."""

    formula: str = Field(..., description="Full chemical formula, e.g., CH3NH3PbI3")
    a_site: str = Field(..., description="A-site cation, e.g., CH3NH3+")
    b_site: str = Field(..., description="B-site cation, e.g., Pb2+")
    x_site: str = Field(..., description="X-site anion, e.g., I-")
    is_double_perovskite: bool = Field(
        default=False, description="Whether this is a double perovskite"
    )


class MaterialStructure(BaseModel):
    """Pydantic model for a perovskite material structure."""

    formula: str = Field(..., description="Chemical formula")
    lattice_parameters: dict = Field(
        default_factory=dict, description="Lattice parameters (a, b, c, alpha, beta, gamma)"
    )
    atomic_positions: list = Field(
        default_factory=list, description="List of atomic positions with species and coordinates"
    )
    space_group: Optional[str] = Field(default=None, description="Space group symbol")
