"""Parameter schema inference from Python function signatures and tool classes.

Auto-generates frontend-ready ParameterDef lists for dynamic form rendering.
"""

from __future__ import annotations

import inspect
import typing
from dataclasses import dataclass, field
from typing import Any, get_type_hints, get_origin, get_args

from perovskite_mcp.base_tool import MCPBaseTool


@dataclass
class ParameterDef:
    """A single parameter definition consumed by the frontend form renderer."""
    name: str
    type: str  # "string", "number", "integer", "boolean", "array", "object"
    required: bool = False
    default: Any = None
    description: str = ""
    items_type: str | None = None  # element type when type="array"
    properties: dict[str, "ParameterDef"] = field(default_factory=dict)


_PYTHON_TO_JSON_TYPE: dict[type, str] = {
    str: "string",
    float: "number",
    int: "integer",
    bool: "boolean",
    list: "array",
    dict: "object",
}


def _python_type_to_json_type(py_type: type) -> str:
    origin = get_origin(py_type)
    if origin is not None:
        if origin is list:
            return "array"
        if origin is dict:
            return "object"
        if origin is typing.Union:
            args = get_args(py_type)
            non_none = [a for a in args if a is not type(None)]
            if non_none:
                return _python_type_to_json_type(non_none[0])
    return _PYTHON_TO_JSON_TYPE.get(py_type, "string")


def _parse_google_docstring_params(docstring: str) -> dict[str, str]:
    descs: dict[str, str] = {}
    if not docstring:
        return descs
    lines = docstring.split("\n")
    in_args = False
    for line in lines:
        stripped = line.strip()
        if stripped.lower().startswith(("args:", "arguments:")):
            in_args = True
            continue
        if in_args:
            if stripped.lower().startswith(("returns:", "yields:")):
                break
            if ":" in stripped and not stripped.startswith("("):
                name, _, desc = stripped.partition(":")
                descs[name.strip()] = desc.strip()
    return descs


def infer_parameters_from_function(func) -> list[ParameterDef]:
    """Introspect an async function signature → list of ParameterDef."""
    sig = inspect.signature(func)
    hints = get_type_hints(func) if hasattr(func, "__annotations__") else {}
    docstring = inspect.getdoc(func) or ""
    param_descs = _parse_google_docstring_params(docstring)

    params: list[ParameterDef] = []
    for param_name, param_obj in sig.parameters.items():
        if param_name in ("self", "cls"):
            continue

        py_type = hints.get(param_name, str)
        json_type = _python_type_to_json_type(py_type)
        required = param_obj.default is inspect.Parameter.empty
        default = None if required else param_obj.default

        # Serialize complex defaults
        if default is not None and json_type in ("array", "object"):
            default = None  # don't pre-fill complex defaults in form

        param_def = ParameterDef(
            name=param_name,
            type=json_type,
            required=required,
            default=default,
            description=param_descs.get(param_name, ""),
        )

        if json_type == "array":
            origin = get_origin(py_type)
            if origin is list:
                args = get_args(py_type)
                if args:
                    param_def.items_type = _python_type_to_json_type(args[0])

        params.append(param_def)

    return params


def infer_parameters_from_class_tool(tool: MCPBaseTool) -> list[ParameterDef]:
    """Build parameter definitions for a class-based MCPBaseTool.

    Class-based tools accept opaque `parameters: dict`. We use a known-params
    map for the 5 materials_design tools. New tools should be added here.
    """
    return _get_class_tool_known_params(tool.tool_name)


def _get_class_tool_known_params(tool_name: str) -> list[ParameterDef]:
    """Hardcoded parameter schemas for class-based tools.

    Extend this dict when adding new class-based MCPBaseTool subclasses.
    """
    KNOWN: dict[str, list[ParameterDef]] = {
        "goldschmidt_tolerance_factor": [
            ParameterDef("r_a", "number", True, description="A-site cation ionic radius (Angstrom)"),
            ParameterDef("r_b", "number", True, description="B-site cation ionic radius (Angstrom)"),
            ParameterDef("r_x", "number", True, description="X-site anion ionic radius (Angstrom)"),
        ],
        "octahedral_factor": [
            ParameterDef("r_b", "number", False, description="B-site ionic radius (Angstrom)"),
            ParameterDef("r_x", "number", False, description="X-site ionic radius (Angstrom)"),
            ParameterDef("b_ion", "string", False, description="B-site ion name, e.g. Pb2+, Sn2+"),
            ParameterDef("x_ion", "string", False, description="X-site ion name, e.g. I-, Br-"),
            ParameterDef("formula", "string", False, description="Perovskite formula, e.g. MAPbI3"),
        ],
        "abx3_candidate_generator": [
            ParameterDef("a_site_ions", "array", False, items_type="string",
                         description="A-site ion names to include"),
            ParameterDef("b_site_ions", "array", False, items_type="string",
                         description="B-site ion names to include"),
            ParameterDef("x_site_ions", "array", False, items_type="string",
                         description="X-site ion names to include"),
            ParameterDef("charge_balanced_only", "boolean", False,
                         description="Only include charge-balanced combinations"),
            ParameterDef("filters", "object", False,
                         description='Filter: {"tolerance_factor_range":[0.8,1.0],"exclude_toxic":true}'),
        ],
        "structure_builder": [
            ParameterDef("sub_command", "string", True,
                         description="build_structure | make_supercell | substitute_sites | write_structure"),
            ParameterDef("formula", "string", False,
                         description="Perovskite formula, e.g. MAPbI3"),
            ParameterDef("lattice_parameter", "number", False,
                         description="Lattice parameter in Angstrom"),
            ParameterDef("temperature", "number", False, default=300.0,
                         description="Temperature in Kelvin"),
            ParameterDef("structure", "object", False,
                         description="Structure dict (output from build_structure)"),
            ParameterDef("scaling_matrix", "array", False, items_type="array",
                         description="3x3 supercell scaling matrix"),
            ParameterDef("substitutions", "object", False,
                         description='Species substitutions, e.g. {"Pb":"Sn"}'),
            ParameterDef("format", "string", False, default="cif",
                         description="Output format: cif, poscar, xyz, pdb"),
            ParameterDef("filename", "string", False, description="Output filename"),
        ],
        "materials_project_query": [
            ParameterDef("sub_command", "string", True,
                         description="query_materials_project | fetch_structure | fetch_formation_energy | compare_with_database"),
            ParameterDef("formula", "string", False,
                         description="Perovskite formula to query"),
            ParameterDef("material_id", "string", False,
                         description="Materials Project ID, e.g. mp-540839"),
            ParameterDef("max_results", "integer", False, default=50,
                         description="Maximum results to return"),
            ParameterDef("filters", "object", False,
                         description='Filter: {"band_gap_min":1.0,"is_stable":true}'),
        ],
    }
    return KNOWN.get(tool_name, [])
