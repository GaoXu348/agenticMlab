"""
Materials Design MCP Tools
==========================
面向钙钛矿材料逆向设计和高通量筛选，封装五大工作流：
  1. LCMGM 类 lattice-constrained 生成 → SMACT 过滤 → pymatgen CIF → DFT 验证
  2. ABX3 / A2BB'X6 / 2D RP / 2D DJ 钙钛矿候选生成
  3. hybrid halide perovskite monolayer 自动设计
  4. Materials Project / OPTIMADE / OQMD / NOMAD 数据库交叉验证
  5. tolerance factor、octahedral factor、formation energy、hull distance、bandgap ranking

第一阶段: mock 或轻量真实计算，不加载真实外部软件/API。
"""

from __future__ import annotations

import math
import re
import uuid
from typing import Any

# =============================================================================
# Reference data tables
# =============================================================================

_SHANNON_RADII: dict[str, float] = {
    # A-site (12-coordinate)
    "Cs+": 1.88, "MA+": 2.17, "FA+": 2.53, "Rb+": 1.72, "K+": 1.64,
    "EA+": 2.74, "GA+": 2.44, "DMA+": 2.80,
    # B-site (6-coordinate)
    "Pb2+": 1.19, "Sn2+": 1.18, "Ge2+": 0.73, "Mg2+": 0.72,
    "Ca2+": 1.00, "Sr2+": 1.18, "Ba2+": 1.35, "Mn2+": 0.83,
    "Fe2+": 0.78, "Co2+": 0.745, "Ni2+": 0.69, "Cu2+": 0.73,
    "Zn2+": 0.74, "Cd2+": 0.95, "Eu2+": 1.17,
    "Bi3+": 1.03, "Sb3+": 0.76, "In3+": 0.80, "Tl3+": 0.885,
    # B'-site (6-coordinate, for double perovskites)
    "Ag+": 1.15, "Na+": 1.02, "Li+": 0.76, "Cu+": 0.77, "Au+": 1.37,
    # X-site (6-coordinate, though typically given for different coord)
    "F-": 1.33, "Cl-": 1.81, "Br-": 1.96, "I-": 2.20, "O2-": 1.40,
}

_PAULING_ELECTRONEGATIVITY: dict[str, float] = {
    "Cs": 0.79, "Rb": 0.82, "K": 0.82, "Na": 0.93, "Li": 0.98,
    "Ba": 0.89, "Sr": 0.95, "Ca": 1.00, "Mg": 1.31,
    "Mn": 1.55, "Fe": 1.83, "Co": 1.88, "Ni": 1.91, "Cu": 1.90,
    "Zn": 1.65, "Cd": 1.69, "Ag": 1.93, "Au": 2.54,
    "Pb": 2.33, "Sn": 1.96, "Ge": 2.01, "Sb": 2.05, "Bi": 2.02,
    "Tl": 1.62, "In": 1.78,
    "C": 2.55, "N": 3.04, "O": 3.44, "F": 3.98,
    "Cl": 3.16, "Br": 2.96, "I": 2.66, "S": 2.58, "Se": 2.55,
}

_OXIDATION_STATES: dict[str, int] = {
    "Cs": 1, "Rb": 1, "K": 1, "Na": 1, "Li": 1,
    "MA": 1, "FA": 1, "EA": 1, "GA": 1, "DMA": 1, "PEA": 1, "BA": 2,
    "Pb": 2, "Sn": 2, "Ge": 2, "Mg": 2, "Ca": 2, "Sr": 2, "Ba": 2,
    "Mn": 2, "Fe": 2, "Co": 2, "Ni": 2, "Cu": 2, "Zn": 2, "Cd": 2, "Eu": 2,
    "Bi": 3, "Sb": 3, "In": 3, "Tl": 3,
    "Ag": 1, "Au": 1,
    "F": -1, "Cl": -1, "Br": -1, "I": -1, "O": -2, "S": -2, "Se": -2,
}

_ELEMENT_PATTERN = re.compile(r"([A-Z][a-z]?)(\d*)")

# Mock lattice templates for CIF generation
_MOCK_LATTICE_TEMPLATES: dict[str, dict[str, Any]] = {
    "cubic_perovskite": {
        "space_group": "Pm-3m", "a": 6.29, "b": 6.29, "c": 6.29,
        "alpha": 90, "beta": 90, "gamma": 90,
    },
    "tetragonal_perovskite": {
        "space_group": "I4/mcm", "a": 8.85, "b": 8.85, "c": 12.64,
        "alpha": 90, "beta": 90, "gamma": 90,
    },
    "orthorhombic_perovskite": {
        "space_group": "Pnma", "a": 5.67, "b": 7.89, "c": 5.59,
        "alpha": 90, "beta": 90, "gamma": 90,
    },
    "double_perovskite": {
        "space_group": "Fm-3m", "a": 8.05, "b": 8.05, "c": 8.05,
        "alpha": 90, "beta": 90, "gamma": 90,
    },
    "2D_RP": {
        "space_group": "P2_1/a", "a": 8.95, "b": 6.30, "c": 32.5,
        "alpha": 90, "beta": 95.0, "gamma": 90,
    },
    "2D_DJ": {
        "space_group": "C2/c", "a": 39.8, "b": 5.98, "c": 5.98,
        "alpha": 90, "beta": 92.5, "gamma": 90,
    },
}

# Mock LCMGM latent space results
_MOCK_LCMGM_RESULTS: dict[str, dict[str, Any]] = {
    "ABX3": {
        "candidates": [
            {"formula": "CsPbI3", "tolerance_factor": 0.85, "octahedral_factor": 0.54,
             "bandgap_ev": 1.73, "formation_energy_ev": -2.45},
            {"formula": "MAPbI3", "tolerance_factor": 0.91, "octahedral_factor": 0.54,
             "bandgap_ev": 1.60, "formation_energy_ev": -2.30},
            {"formula": "FAPbI3", "tolerance_factor": 0.98, "octahedral_factor": 0.54,
             "bandgap_ev": 1.48, "formation_energy_ev": -2.20},
            {"formula": "MASnI3", "tolerance_factor": 0.93, "octahedral_factor": 0.60,
             "bandgap_ev": 1.30, "formation_energy_ev": -1.95},
            {"formula": "CsSnI3", "tolerance_factor": 0.88, "octahedral_factor": 0.60,
             "bandgap_ev": 1.27, "formation_energy_ev": -2.05},
        ],
        "latent_constraints_summary": {
            "lattice_type": "cubic", "tolerance_range": [0.8, 1.0],
            "octahedral_range": [0.44, 0.90], "n_candidates_generated": 5,
        },
    },
    "A2BBX6": {
        "candidates": [
            {"formula": "Cs2AgBiBr6", "tolerance_factor": 0.92, "octahedral_factor": 0.59,
             "bandgap_ev": 2.19, "formation_energy_ev": -3.10},
            {"formula": "Cs2AgInCl6", "tolerance_factor": 0.93, "octahedral_factor": 0.49,
             "bandgap_ev": 2.85, "formation_energy_ev": -3.25},
            {"formula": "MA2AgBiI6", "tolerance_factor": 0.88, "octahedral_factor": 0.52,
             "bandgap_ev": 1.90, "formation_energy_ev": -2.80},
        ],
        "latent_constraints_summary": {
            "lattice_type": "cubic_double", "tolerance_range": [0.8, 1.0],
            "octahedral_range": [0.44, 0.90], "n_candidates_generated": 3,
        },
    },
    "2D": {
        "candidates": [
            {"formula": "PEA2PbI4", "n_layers": 1, "phase": "RP",
             "bandgap_ev": 2.35, "formation_energy_ev": -3.80},
            {"formula": "BA2MAPb2I7", "n_layers": 2, "phase": "RP",
             "bandgap_ev": 1.90, "formation_energy_ev": -5.60},
            {"formula": "PEA2FAPb2I7", "n_layers": 2, "phase": "RP",
             "bandgap_ev": 1.85, "formation_energy_ev": -5.45},
        ],
        "latent_constraints_summary": {
            "dimensionality": "2D", "n_range": [1, 3],
            "spacer_chemistry": "aromatic_ammonium", "n_candidates_generated": 3,
        },
    },
    "hybrid": {
        "candidates": [
            {"formula": "(PEA)2PbI4_monolayer", "layer_thickness": 1,
             "bandgap_ev": 2.40, "exciton_binding_meV": 320},
            {"formula": "(BA)2PbBr4_monolayer", "layer_thickness": 1,
             "bandgap_ev": 2.95, "exciton_binding_meV": 380},
        ],
        "latent_constraints_summary": {
            "dimensionality": "monolayer", "substrate": "SiO2",
            "organic_cation": "variable", "n_candidates_generated": 2,
        },
    },
}

# Mock database records
_MOCK_DATABASE_RECORDS: dict[str, list[dict[str, Any]]] = {
    "materials_project": [
        {"material_id": "mp-540839", "formula": "CsPbI3",
         "formation_energy_per_atom": -0.49, "band_gap": 1.73,
         "energy_above_hull": 0.0, "space_group": "Pm-3m"},
        {"material_id": "mp-123456", "formula": "MAPbI3",
         "formation_energy_per_atom": -0.46, "band_gap": 1.60,
         "energy_above_hull": 0.02, "space_group": "I4/mcm"},
        {"material_id": "mp-567890", "formula": "Cs2AgBiBr6",
         "formation_energy_per_atom": -0.52, "band_gap": 2.19,
         "energy_above_hull": 0.0, "space_group": "Fm-3m"},
    ],
    "oqmd": [
        {"oqmd_id": "oqmd-12345", "formula": "CsPbI3",
         "formation_energy": -2.45, "band_gap": 1.72, "stability": "stable"},
        {"oqmd_id": "oqmd-67890", "formula": "FAPbI3",
         "formation_energy": -2.20, "band_gap": 1.48, "stability": "stable"},
    ],
    "nomad": [
        {"nomad_id": "nomad-abc123", "formula": "CsPbI3",
         "calculation_type": "GGA", "functional": "PBE",
         "total_energy": -45.3, "band_gap": 1.70},
    ],
    "optimade": [
        {"optimade_id": "opt-001", "formula": "CsPbI3",
         "source": "Materials Cloud", "band_gap": 1.73, "nelements": 3},
        {"optimade_id": "opt-002", "formula": "CsSnI3",
         "source": "NOMAD", "band_gap": 1.27, "nelements": 3},
    ],
}

# Mock convex hull data
_MOCK_HULL_DATA: dict[str, dict[str, Any]] = {
    "CsPbI3": {"hull_distance_eV_per_atom": 0.0, "stable": True,
               "decomposition_products": []},
    "MAPbI3": {"hull_distance_eV_per_atom": 0.02, "stable": False,
               "decomposition_products": ["PbI2 + MAI"]},
    "FAPbI3": {"hull_distance_eV_per_atom": 0.015, "stable": False,
               "decomposition_products": ["PbI2 + FAI"]},
    "MASnI3": {"hull_distance_eV_per_atom": 0.08, "stable": False,
               "decomposition_products": ["SnI2 + MAI"]},
    "Cs2AgBiBr6": {"hull_distance_eV_per_atom": 0.0, "stable": True,
                   "decomposition_products": []},
}

# Mock QE input template
_MOCK_QE_INPUT: dict[str, str] = {
    "CONTROL": "  calculation = 'relax'\n  pseudo_dir = './pseudo/'\n  outdir = './tmp/'\n  prefix = 'perovskite'\n  tstress = .true.\n  tprnfor = .true.\n",
    "SYSTEM": "  ibrav = 0\n  nat = 5\n  ntyp = 3\n  ecutwfc = 60\n  ecutrho = 480\n  occupations = 'smearing'\n  smearing = 'gaussian'\n  degauss = 0.01\n  nspin = 2\n",
    "ELECTRONS": "  conv_thr = 1.0d-8\n  mixing_beta = 0.3\n",
    "IONS": "  ion_dynamics = 'bfgs'\n",
    "CELL": "  cell_dynamics = 'bfgs'\n  press = 0.0\n",
}

# Mock VASP INCAR tags per workflow type
_MOCK_VASP_INCAR: dict[str, dict[str, Any]] = {
    "relax": {
        "ENCUT": 520, "ISIF": 3, "IBRION": 2, "NSW": 100, "EDIFF": 1e-6,
        "EDIFFG": -0.01, "ISMEAR": 0, "SIGMA": 0.05, "PREC": "Accurate",
        "LWAVE": False, "LCHARG": False, "NCORE": 4,
    },
    "static": {
        "ENCUT": 520, "ISIF": 0, "IBRION": -1, "NSW": 0, "EDIFF": 1e-6,
        "ISMEAR": -5, "SIGMA": 0.05, "PREC": "Accurate",
        "LWAVE": False, "LCHARG": True, "LORBIT": 11, "NCORE": 4,
    },
    "band_structure": {
        "ENCUT": 520, "ISIF": 0, "IBRION": -1, "NSW": 0, "EDIFF": 1e-6,
        "ISMEAR": 0, "SIGMA": 0.05, "PREC": "Accurate",
        "LWAVE": False, "LCHARG": False, "LORBIT": 11, "ICHARG": 11, "NCORE": 4,
    },
    "dos": {
        "ENCUT": 520, "ISIF": 0, "IBRION": -1, "NSW": 0, "EDIFF": 1e-6,
        "ISMEAR": -5, "SIGMA": 0.05, "PREC": "Accurate",
        "LWAVE": False, "LCHARG": True, "LORBIT": 11, "NEDOS": 2000, "NCORE": 4,
    },
}

# Toxicity and cost scoring data
_TOXICITY_SCORES: dict[str, float] = {
    "Pb": 1.0, "Cd": 1.0, "Hg": 1.0, "Tl": 0.9, "As": 0.9,
    "Sn": 0.1, "Bi": 0.1, "Sb": 0.2, "Cu": 0.1, "Zn": 0.05,
    "Ag": 0.2, "Ge": 0.1, "Mn": 0.05, "Fe": 0.05, "Co": 0.1, "Ni": 0.1,
    "Cs": 0.1, "Rb": 0.1, "K": 0.0, "Na": 0.0, "Li": 0.05,
    "Mg": 0.0, "Ca": 0.0, "Sr": 0.05, "Ba": 0.1,
    "I": 0.05, "Br": 0.05, "Cl": 0.05, "F": 0.1, "O": 0.0,
}

_ELEMENT_COST_FACTOR: dict[str, float] = {
    "Pb": 0.2, "Sn": 0.5, "Ge": 0.7, "Bi": 0.4, "Sb": 0.5,
    "Ag": 0.7, "Au": 1.0, "Pt": 1.0, "Pd": 0.9,
    "Cs": 0.5, "Rb": 0.8, "K": 0.0, "Na": 0.0, "Li": 0.2,
    "Mg": 0.0, "Ca": 0.0, "Sr": 0.1, "Ba": 0.2,
    "I": 0.1, "Br": 0.2, "Cl": 0.0, "F": 0.2, "O": 0.0,
    "In": 0.7, "Tl": 0.9, "Cd": 0.5, "Eu": 0.8,
}

# =============================================================================
# Unified output helpers
# =============================================================================


def _ok(tool: str, data: dict[str, Any],
        warnings: list[str] | None = None,
        next_actions: list[str] | None = None) -> dict[str, Any]:
    return {
        "success": True, "tool": tool, "data": data,
        "warnings": warnings or [], "next_actions": next_actions or [],
    }


def _err(tool: str, error: str, warnings: list[str] | None = None) -> dict[str, Any]:
    return {
        "success": False, "tool": tool, "data": {},
        "error": error, "warnings": warnings or [], "next_actions": [],
    }


# =============================================================================
# Helpers
# =============================================================================

def _parse_formula(formula: str) -> dict[str, int]:
    """Parse a chemical formula string into {element: count} dict."""
    counts: dict[str, int] = {}
    for match in _ELEMENT_PATTERN.finditer(formula):
        elem = match.group(1)
        num = int(match.group(2)) if match.group(2) else 1
        counts[elem] = counts.get(elem, 0) + num
    return counts


def _get_element_from_ion(ion: str) -> str:
    """Extract element symbol from ion name like 'Pb2+', 'I-', 'MA+', 'Cs+'."""
    # Remove charge suffix
    charge_match = re.search(r"[\d]*[+-]$", ion)
    if charge_match:
        return ion[:charge_match.start()]
    return ion


def _get_oxidation_state(ion: str) -> int:
    """Parse oxidation state from ion string, e.g. 'Pb2+' -> 2, 'I-' -> -1."""
    charge_match = re.search(r"(\d*)([+-])$", ion)
    if not charge_match:
        return _OXIDATION_STATES.get(ion, 0)
    num_str = charge_match.group(1)
    num = int(num_str) if num_str else 1
    sign = 1 if charge_match.group(2) == "+" else -1
    return sign * num


def _get_radius(ion: str) -> float | None:
    """Look up Shannon radius for an ion."""
    return _SHANNON_RADII.get(ion)


def _estimate_bandgap(formula: str) -> float:
    """Heuristic bandgap estimate based on halide composition."""
    if "I" in formula and "Br" not in formula and "Cl" not in formula:
        base = 1.50
    elif "Br" in formula and "I" not in formula and "Cl" not in formula:
        base = 2.30
    elif "Cl" in formula and "I" not in formula and "Br" not in formula:
        base = 3.10
    elif "F" in formula:
        base = 4.0
    elif "Sn" in formula:
        base = 1.30
    else:
        base = 1.70
    return round(base + (hash(formula) % 100) / 1000, 2)


# =============================================================================
# Workflow 1: LCMGM → Enumeration
# =============================================================================


async def generate_lcmgm_candidates_mock(
    target_family: str = "ABX3",
    constraints: dict[str, Any] | None = None,
    max_candidates: int = 20,
) -> dict[str, Any]:
    """Mock LCMGM lattice-constrained perovskite candidate generation.

    Args:
        target_family: "ABX3", "A2BBX6", "2D", or "hybrid".
        constraints: Optional dict with bandgap_range, tolerance_range, etc.
        max_candidates: Maximum number of candidates to return.

    Returns:
        Unified dict with candidates, latent_constraints_summary, status.
    """
    tool_name = "generate_lcmgm_candidates_mock"
    valid_families = {"ABX3", "A2BBX6", "2D", "hybrid"}
    if target_family not in valid_families:
        return _err(tool_name, f"Invalid target_family '{target_family}'. Must be one of {sorted(valid_families)}")
    if max_candidates < 1:
        return _err(tool_name, "max_candidates must be >= 1")

    mock = _MOCK_LCMGM_RESULTS.get(target_family, _MOCK_LCMGM_RESULTS["ABX3"])
    candidates = list(mock["candidates"])
    summary = dict(mock["latent_constraints_summary"])

    if constraints:
        summary["applied_constraints"] = constraints

    warnings: list[str] = [
        "LCMGM generation is MOCKED — not from real latent space model.",
        "Use LCMGMAdapter in adapters/materials_design_adapters.py for real generation.",
    ]

    if len(candidates) > max_candidates:
        candidates = candidates[:max_candidates]
        warnings.append(f"Truncated output from {len(mock['candidates'])} to {max_candidates} candidates")

    return _ok(tool_name, {
        "candidates": candidates,
        "latent_constraints_summary": summary,
        "n_candidates": len(candidates),
        "status": "mock_only",
    }, warnings=warnings, next_actions=[
        "smact_filter_candidates(candidates=...)",
        "enumerate_abx3_candidates() for additional systematic enumeration",
    ])


async def enumerate_abx3_candidates(
    A_site_options: list[str],
    B_site_options: list[str],
    X_site_options: list[str],
    max_candidates: int = 100,
) -> dict[str, Any]:
    """Enumerate ABX3 perovskite candidates from A/B/X site option lists.

    Real calculation — Cartesian product with charge neutrality assessment.

    Args:
        A_site_options: A-site cation names with charge, e.g. ["Cs+", "MA+", "FA+"].
        B_site_options: B-site cation names with charge, e.g. ["Pb2+", "Sn2+"].
        X_site_options: X-site anion names with charge, e.g. ["I-", "Br-", "Cl-"].
        max_candidates: Maximum candidates to return. Truncates with warning if exceeded.

    Returns:
        Unified dict with candidates list, each containing formula, oxidation_states,
        total_charge, tolerance_factor, and octahedral_factor.
    """
    tool_name = "enumerate_abx3_candidates"
    if not A_site_options or not B_site_options or not X_site_options:
        return _err(tool_name, "A_site_options, B_site_options, and X_site_options must not be empty")
    if max_candidates < 1:
        return _err(tool_name, "max_candidates must be >= 1")

    warnings: list[str] = []
    candidates: list[dict[str, Any]] = []
    total = len(A_site_options) * len(B_site_options) * len(X_site_options)

    for a in A_site_options:
        for b in B_site_options:
            for x in X_site_options:
                ox_a = _get_oxidation_state(a)
                ox_b = _get_oxidation_state(b)
                ox_x = _get_oxidation_state(x)
                total_charge = ox_a + ox_b + 3 * ox_x
                formula = f"{_get_element_from_ion(a)}{_get_element_from_ion(b)}{_get_element_from_ion(x)}3"

                r_a = _get_radius(a)
                r_b = _get_radius(b)
                r_x = _get_radius(x)
                tf = None
                if r_a and r_b and r_x and r_x > 0:
                    tf = round((r_a + r_x) / (math.sqrt(2) * (r_b + r_x)), 4)
                mu = None
                if r_b and r_x and r_x > 0:
                    mu = round(r_b / r_x, 4)

                candidates.append({
                    "formula": formula,
                    "a_site": a, "b_site": b, "x_site": x,
                    "oxidation_states": {"A": ox_a, "B": ox_b, "X": ox_x},
                    "total_charge": total_charge,
                    "charge_neutral": total_charge == 0,
                    "tolerance_factor": tf,
                    "octahedral_factor": mu,
                })

    # Sort: neutral first, then by closeness of tolerance factor to 1.0
    def _sort_key(c: dict) -> tuple[int, float]:
        tf_dist = abs(c["tolerance_factor"] - 1.0) if c["tolerance_factor"] is not None else 999
        return (-int(c["charge_neutral"]), tf_dist)

    candidates.sort(key=_sort_key)

    if total > max_candidates:
        candidates = candidates[:max_candidates]
        warnings.append(f"Truncated output from {total} to {max_candidates} candidates")

    return _ok(tool_name, {
        "candidates": candidates,
        "n_candidates": len(candidates),
        "n_total_possible": total,
        "n_charge_neutral": sum(1 for c in candidates if c["charge_neutral"]),
    }, warnings=warnings if warnings else [], next_actions=[
        "smact_filter_candidates(candidates=...)",
        "compute_goldschmidt_tolerance_factor() for individual assessment",
    ])


async def enumerate_double_perovskites(
    A_site_options: list[str],
    B_site_options: list[str],
    B_prime_options: list[str],
    X_site_options: list[str],
    max_candidates: int = 100,
) -> dict[str, Any]:
    """Enumerate A2BB'X6 double perovskite candidates. B != B' enforced.

    Real calculation.

    Args:
        A_site_options: A-site cation names with charge.
        B_site_options: B-site cation names with charge.
        B_prime_options: B'-site cation names with charge.
        X_site_options: X-site anion names with charge.
        max_candidates: Maximum candidates to return.

    Returns:
        Unified dict with candidates list.
    """
    tool_name = "enumerate_double_perovskites"
    if not A_site_options or not B_site_options or not B_prime_options or not X_site_options:
        return _err(tool_name, "All four site option lists must not be empty")
    if max_candidates < 1:
        return _err(tool_name, "max_candidates must be >= 1")

    warnings: list[str] = []
    candidates: list[dict[str, Any]] = []
    total = 0

    for a in A_site_options:
        for b in B_site_options:
            for bp in B_prime_options:
                if b == bp:
                    continue  # B != B' enforced
                for x in X_site_options:
                    total += 1
                    ox_a = _get_oxidation_state(a)
                    ox_b = _get_oxidation_state(b)
                    ox_bp = _get_oxidation_state(bp)
                    ox_x = _get_oxidation_state(x)
                    total_charge = 2 * ox_a + ox_b + ox_bp + 6 * ox_x

                    a_elem = _get_element_from_ion(a)
                    b_elem = _get_element_from_ion(b)
                    bp_elem = _get_element_from_ion(bp)
                    x_elem = _get_element_from_ion(x)
                    formula = f"{a_elem}2{b_elem}{bp_elem}{x_elem}6"

                    r_a = _get_radius(a)
                    r_b_avg = None
                    rb = _get_radius(b)
                    rbp = _get_radius(bp)
                    if rb and rbp:
                        r_b_avg = round((rb + rbp) / 2, 4)
                    r_x = _get_radius(x)

                    tf = None
                    if r_a and r_b_avg and r_x and (r_b_avg + r_x) > 0:
                        tf = round((r_a + r_x) / (math.sqrt(2) * (r_b_avg + r_x)), 4)

                    candidates.append({
                        "formula": formula,
                        "a_site": a, "b_site": b, "b_prime_site": bp, "x_site": x,
                        "oxidation_states": {"A": ox_a, "B": ox_b, "B'": ox_bp, "X": ox_x},
                        "total_charge": total_charge,
                        "charge_neutral": total_charge == 0,
                        "tolerance_factor": tf,
                    })

    def _sort_key(c: dict) -> tuple[int, float]:
        tf_dist = abs(c["tolerance_factor"] - 1.0) if c["tolerance_factor"] is not None else 999
        return (-int(c["charge_neutral"]), tf_dist)

    candidates.sort(key=_sort_key)

    if total > max_candidates:
        candidates = candidates[:max_candidates]
        warnings.append(f"Truncated output from {total} to {max_candidates} candidates")

    return _ok(tool_name, {
        "candidates": candidates,
        "n_candidates": len(candidates),
        "n_total_possible": total,
        "n_charge_neutral": sum(1 for c in candidates if c["charge_neutral"]),
    }, warnings=warnings if warnings else [], next_actions=[
        "smact_filter_candidates(candidates=...)",
        "compute_goldschmidt_tolerance_factor() for individual assessment",
    ])


async def enumerate_2d_perovskites(
    spacer_options: list[str],
    inorganic_layer_options: list[str],
    n_values: list[int],
    phase_type: str = "RP",
    max_candidates: int = 100,
) -> dict[str, Any]:
    """Enumerate 2D RP/DJ perovskite candidates.

    RP (Ruddlesden-Popper): 2 spacer cations per formula unit.
    DJ (Dion-Jacobson): 1 spacer dication per formula unit.

    Args:
        spacer_options: Spacer cation names, e.g. ["PEA+", "BA+"].
        inorganic_layer_options: Inorganic layer formula strings, e.g. ["PbI4", "SnI4"].
        n_values: Number of inorganic layers per structure.
        phase_type: "RP" or "DJ".
        max_candidates: Maximum candidates to return.

    Returns:
        Unified dict with candidates list.
    """
    tool_name = "enumerate_2d_perovskites"
    if not spacer_options or not inorganic_layer_options or not n_values:
        return _err(tool_name, "spacer_options, inorganic_layer_options, and n_values must not be empty")
    if phase_type not in ("RP", "DJ"):
        return _err(tool_name, "phase_type must be 'RP' or 'DJ'")
    if max_candidates < 1:
        return _err(tool_name, "max_candidates must be >= 1")

    warnings: list[str] = []
    candidates: list[dict[str, Any]] = []
    total = len(spacer_options) * len(inorganic_layer_options) * len(n_values)

    for spacer in spacer_options:
        for layer in inorganic_layer_options:
            for n in n_values:
                if n < 1:
                    continue
                if phase_type == "RP":
                    formula = f"{_get_element_from_ion(spacer)}2{layer}_{n}L_RP"
                    n_spacers = 2
                else:
                    formula = f"{_get_element_from_ion(spacer)}{layer}_{n}L_DJ"
                    n_spacers = 1

                candidates.append({
                    "formula": formula,
                    "spacer": spacer,
                    "inorganic_layer": layer,
                    "n_layers": n,
                    "n_spacers_per_unit": n_spacers,
                    "phase_type": phase_type,
                    "dimensionality": "2D",
                })

    if total > max_candidates:
        candidates = candidates[:max_candidates]
        warnings.append(f"Truncated output from {total} to {max_candidates} candidates")

    return _ok(tool_name, {
        "candidates": candidates,
        "n_candidates": len(candidates),
        "n_total_possible": total,
    }, warnings=warnings if warnings else [], next_actions=[
        "build_initial_structure_mock(formula=..., structure_type='2D_RP' or '2D_DJ')",
    ])


# =============================================================================
# Workflow 2: SMACT Filtering
# =============================================================================


async def smact_filter_candidates(
    candidates: list[dict[str, Any]],
    rule_set: str = "both",
) -> dict[str, Any]:
    """Filter candidates using SMACT-style rules (mock implementation).

    Uses heuristic charge neutrality and electronegativity balance checks.

    Args:
        candidates: List of candidate dicts from enumeration tools.
        rule_set: "charge_neutrality", "electronegativity", or "both".

    Returns:
        Unified dict with passed_candidates, rejected_candidates, filter_summary.
    """
    tool_name = "smact_filter_candidates"
    if not candidates:
        return _err(tool_name, "candidates must not be empty")
    valid_rules = {"charge_neutrality", "electronegativity", "both"}
    if rule_set not in valid_rules:
        return _err(tool_name, f"Invalid rule_set '{rule_set}'. Must be one of {sorted(valid_rules)}")

    passed: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    reject_reasons: dict[str, int] = {}

    for c in candidates:
        reasons: list[str] = []

        if rule_set in ("charge_neutrality", "both"):
            if not c.get("charge_neutral", False):
                reasons.append("charge_neutrality_violation")

        if rule_set in ("electronegativity", "both"):
            formula = c.get("formula", "")
            elements = _parse_formula(formula)
            if len(elements) >= 2:
                en_values = [_PAULING_ELECTRONEGATIVITY.get(e, 2.0) for e in elements]
                if en_values:
                    en_range = max(en_values) - min(en_values)
                    # Perovskites typically have EN difference between A–X and B–X
                    if en_range > 2.8:
                        reasons.append("electronegativity_mismatch")
                    # Check if B-site has reasonable EN for octahedral coordination
                    b_elems = [e for e in elements if e not in ("C", "H", "N") and _OXIDATION_STATES.get(e, 0) >= 2]
                    if b_elems:
                        b_en = _PAULING_ELECTRONEGATIVITY.get(b_elems[0], 2.0)
                        if b_en > 2.5:
                            reasons.append("b_site_too_electronegative")

        if reasons:
            rejected.append({**c, "rejection_reasons": reasons})
            for r in reasons:
                reject_reasons[r] = reject_reasons.get(r, 0) + 1
        else:
            passed.append(c)

    return _ok(tool_name, {
        "passed_candidates": passed,
        "rejected_candidates": rejected,
        "filter_summary": {
            "rule_set": rule_set,
            "n_input": len(candidates),
            "n_passed": len(passed),
            "n_rejected": len(rejected),
            "rejection_breakdown": reject_reasons,
        },
        "status": "mock_only",
    }, warnings=[
        "SMACT filtering is MOCKED — using heuristic rules, not real SMACT.",
        "Use SMACTAdapter in adapters/materials_design_adapters.py for real SMACT filtering.",
    ], next_actions=[
        "compute_goldschmidt_tolerance_factor() for passed candidates",
        "build_initial_structure_mock() for stable candidates",
    ])


async def check_charge_neutrality(
    formula: str,
    oxidation_states: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Check whether a chemical formula satisfies charge neutrality.

    Real calculation — parses formula and assigns oxidation states.

    Args:
        formula: Chemical formula string, e.g. "CsPbI3", "Cs2AgBiBr6".
        oxidation_states: Optional dict of {element: oxidation_state} overrides.

    Returns:
        Unified dict with is_neutral, total_charge, explanation.
    """
    tool_name = "check_charge_neutrality"
    if not formula or not formula.strip():
        return _err(tool_name, "formula must not be empty")

    elements = _parse_formula(formula)
    if not elements:
        return _err(tool_name, f"Could not parse formula: {formula}")

    # Resolve oxidation states
    ox_states = dict(oxidation_states) if oxidation_states else {}
    for elem in elements:
        if elem not in ox_states:
            if elem in _OXIDATION_STATES:
                ox_states[elem] = _OXIDATION_STATES[elem]
            else:
                # For organic cations, try common names
                # Already parsed as elements, so this is for complex cases
                ox_states[elem] = 0

    total_charge = 0
    detail_parts: list[str] = []
    for elem, count in elements.items():
        ox = ox_states.get(elem, 0)
        contribution = count * ox
        total_charge += contribution
        sign = "+" if ox >= 0 else ""
        detail_parts.append(f"{elem}{count} × {sign}{ox} = {sign}{contribution}")

    is_neutral = total_charge == 0
    explanation = f"Total charge = {' + '.join(detail_parts)} = {total_charge}. "
    if is_neutral:
        explanation += "Formula is charge-neutral."
    else:
        explanation += f"Formula has net charge of {total_charge:+d}."

    return _ok(tool_name, {
        "is_neutral": is_neutral,
        "total_charge": total_charge,
        "composition": elements,
        "oxidation_states_used": ox_states,
        "explanation": explanation,
    }, next_actions=[
        "If neutral: enumerate_abx3_candidates() to explore related compositions.",
        "If not neutral: adjust oxidation states or consider defect compensation.",
    ])


# =============================================================================
# Workflow 3: Stability Screening
# =============================================================================


async def compute_goldschmidt_tolerance_factor(
    r_A: float,
    r_B: float,
    r_X: float,
) -> dict[str, Any]:
    """Calculate Goldschmidt tolerance factor t = (rA + rX) / (√2 * (rB + rX)).

    Real calculation.

    Args:
        r_A: A-site cation ionic radius (Angstrom, 12-coordinate).
        r_B: B-site cation ionic radius (Angstrom, 6-coordinate).
        r_X: X-site anion ionic radius (Angstrom).

    Returns:
        Unified dict with tolerance_factor, likely_perovskite boolean, interpretation.
    """
    tool_name = "compute_goldschmidt_tolerance_factor"
    if r_A <= 0 or r_B <= 0 or r_X <= 0:
        return _err(tool_name, "All radii must be positive")

    denom = math.sqrt(2) * (r_B + r_X)
    if denom <= 0:
        return _err(tool_name, "Denominator (√2 * (r_B + r_X)) must be positive")

    t = round((r_A + r_X) / denom, 4)

    if 0.9 <= t <= 1.0:
        likely = True
        interp = "Ideal cubic perovskite geometry — excellent stability expected"
    elif 0.8 <= t < 0.9:
        likely = True
        interp = "Slightly distorted perovskite — commonly observed, stable"
    elif 0.71 <= t < 0.8:
        likely = False
        interp = "Borderline — may form orthorhombic or non-perovskite phases"
    elif 1.0 < t <= 1.1:
        likely = False
        interp = "Borderline — A-cation too large, may form hexagonal polymorphs"
    else:
        likely = False
        interp = "Outside perovskite stability range — unlikely to form 3D perovskite"

    return _ok(tool_name, {
        "tolerance_factor": t,
        "likely_perovskite": likely,
        "interpretation": interp,
    }, next_actions=[
        "compute_octahedral_factor(r_B=r_B, r_X=r_X)",
        "build_initial_structure_mock() if likely_perovskite",
    ])


async def compute_octahedral_factor(
    r_B: float,
    r_X: float,
) -> dict[str, Any]:
    """Calculate octahedral factor μ = rB / rX.

    Real calculation.

    Args:
        r_B: B-site cation ionic radius (Angstrom, 6-coordinate).
        r_X: X-site anion ionic radius (Angstrom).

    Returns:
        Unified dict with octahedral_factor, likely_stable boolean, interpretation.
    """
    tool_name = "compute_octahedral_factor"
    if r_B <= 0 or r_X <= 0:
        return _err(tool_name, "Both r_B and r_X must be positive")

    mu = round(r_B / r_X, 4)

    if 0.44 <= mu <= 0.90:
        likely = True
        interp = "BX6 octahedron geometrically stable — within ideal range"
    elif 0.414 <= mu < 0.44:
        likely = False
        interp = "Borderline — octahedron near lower stability limit, may distort"
    elif mu < 0.414:
        likely = False
        interp = "B-cation too small for octahedral coordination — unstable"
    elif 0.90 < mu <= 1.0:
        likely = False
        interp = "B-cation too large — octahedron strained, may prefer higher coordination"
    else:
        likely = False
        interp = "Outside octahedral stability range — incompatible with perovskite structure"

    return _ok(tool_name, {
        "octahedral_factor": mu,
        "likely_stable": likely,
        "interpretation": interp,
    }, next_actions=[
        "compute_goldschmidt_tolerance_factor() for combined stability assessment",
    ])


async def build_initial_structure_mock(
    formula: str,
    structure_type: str = "ABX3",
    lattice_constant: float | None = None,
) -> dict[str, Any]:
    """Build a mock initial structure (CIF) for a candidate material.

    Mock — no real pymatgen or CIF generation.

    Args:
        formula: Chemical formula, e.g. "CsPbI3".
        structure_type: "ABX3", "A2BBX6", "2D_RP", "2D_DJ", or "hybrid".
        lattice_constant: Optional override for cubic lattice constant in Angstrom.

    Returns:
        Unified dict with structure_id, cif_string, warnings, status.
    """
    tool_name = "build_initial_structure_mock"
    if not formula or not formula.strip():
        return _err(tool_name, "formula must not be empty")
    valid_types = {"ABX3", "A2BBX6", "2D_RP", "2D_DJ", "hybrid"}
    if structure_type not in valid_types:
        return _err(tool_name, f"Invalid structure_type '{structure_type}'. Must be one of {sorted(valid_types)}")

    structure_id = f"struct-{uuid.uuid4().hex[:8]}"

    # Select lattice template
    template_key = {
        "ABX3": "cubic_perovskite",
        "A2BBX6": "double_perovskite",
        "2D_RP": "2D_RP",
        "2D_DJ": "2D_DJ",
        "hybrid": "2D_RP",
    }.get(structure_type, "cubic_perovskite")

    lattice = dict(_MOCK_LATTICE_TEMPLATES[template_key])
    if lattice_constant is not None and lattice_constant > 0:
        for key in ("a", "b", "c"):
            if key in lattice:
                lattice[key] = lattice_constant

    # Build mock CIF string
    cif_lines = [
        f"data_{structure_id}",
        f"_chemical_formula_sum '{formula}'",
        f"_space_group_name_H-M '{lattice['space_group']}'",
        f"_cell_length_a {lattice['a']:.4f}",
        f"_cell_length_b {lattice['b']:.4f}",
        f"_cell_length_c {lattice['c']:.4f}",
        f"_cell_angle_alpha {lattice['alpha']}",
        f"_cell_angle_beta {lattice['beta']}",
        f"_cell_angle_gamma {lattice['gamma']}",
        "# ============================================================",
        "# MOCK CIF — not generated by pymatgen or DFT relaxation",
        "# Use PymatgenAdapter for real structure building.",
        "# ============================================================",
    ]
    cif_string = "\n".join(cif_lines)

    return _ok(tool_name, {
        "structure_id": structure_id,
        "cif_string": cif_string,
        "formula": formula,
        "structure_type": structure_type,
        "lattice_parameters": {k: lattice[k] for k in ("a", "b", "c", "alpha", "beta", "gamma")},
        "space_group": lattice["space_group"],
        "status": "mock_only",
    }, warnings=[
        "Structure is MOCKED — CIF is a placeholder, not a real crystal structure.",
        "Use PymatgenAdapter or DFT relaxation for real structures.",
    ], next_actions=[
        "write_cif_with_pymatgen_mock(structure_record=...)",
        "prepare_qe_relax_input(structure_id=structure_id)",
        "prepare_mp_like_vasp_input(structure_id=structure_id)",
    ])


async def write_cif_with_pymatgen_mock(
    structure_record: dict[str, Any],
) -> dict[str, Any]:
    """Mock pymatgen CIF writer — placeholder for real pymatgen integration.

    Args:
        structure_record: Output dict from build_initial_structure_mock.

    Returns:
        Unified dict with mock CIF output and status.
    """
    tool_name = "write_cif_with_pymatgen_mock"
    if not structure_record:
        return _err(tool_name, "structure_record must not be empty")

    cif = structure_record.get("cif_string", "")
    formula = structure_record.get("formula", "unknown")

    return _ok(tool_name, {
        "cif_string": cif,
        "formula": formula,
        "status": "mock_only",
        "future_backend": "pymatgen",
    }, warnings=[
        "CIF writing is MOCKED — no real pymatgen call.",
        "Use PymatgenAdapter in adapters/materials_design_adapters.py for real CIF I/O.",
    ], next_actions=[
        "prepare_qe_relax_input(structure_id=...)",
        "prepare_mp_like_vasp_input(structure_id=...)",
    ])


# =============================================================================
# Workflow 4: DFT Preparation
# =============================================================================


async def prepare_qe_relax_input(
    structure_id: str,
    functional: str = "PBE",
    spin_polarized: bool = True,
) -> dict[str, Any]:
    """Generate Quantum ESPRESSO pwscf relaxation input files (mock).

    Args:
        structure_id: Structure identifier from build_initial_structure_mock.
        functional: XC functional. Currently only "PBE" supported in mock.
        spin_polarized: Whether to include spin polarization.

    Returns:
        Unified dict with input_files dict (control, system, electrons, ions, cell,
        atomic_species, atomic_positions, k_points), calculation_plan, status.
    """
    tool_name = "prepare_qe_relax_input"
    if not structure_id or not structure_id.strip():
        return _err(tool_name, "structure_id must not be empty")
    if functional not in ("PBE", "PBEsol", "SCAN", "HSE06"):
        return _err(tool_name, f"Unsupported functional '{functional}'. Currently only PBE-family supported in mock")

    nspin = 2 if spin_polarized else 1
    input_files = {
        "CONTROL": _MOCK_QE_INPUT["CONTROL"],
        "SYSTEM": _MOCK_QE_INPUT["SYSTEM"].replace("nspin = 2", f"nspin = {nspin}"),
        "ELECTRONS": _MOCK_QE_INPUT["ELECTRONS"],
        "IONS": _MOCK_QE_INPUT["IONS"],
        "CELL": _MOCK_QE_INPUT["CELL"],
        "ATOMIC_SPECIES": "# MOCK — replace with actual pseudopotential paths\n"
                         "Cs  132.905  Cs.pbe-spnl-kjpaw_psl.1.0.0.UPF\n"
                         "Pb  207.200  Pb.pbe-dn-kjpaw_psl.1.0.0.UPF\n"
                         "I   126.904  I.pbe-n-kjpaw_psl.1.0.0.UPF\n",
        "ATOMIC_POSITIONS": "ATOMIC_POSITIONS crystal\n"
                           "# MOCK — replace with actual relaxed coordinates\n"
                           "Cs  0.0  0.0  0.0\n"
                           "Pb  0.5  0.5  0.5\n"
                           "I   0.5  0.5  0.0\n"
                           "I   0.5  0.0  0.5\n"
                           "I   0.0  0.5  0.5\n",
        "K_POINTS": "K_POINTS automatic\n  4 4 4  0 0 0\n",
    }

    calculation_plan = {
        "step_1": "scf",
        "step_2": "relax",
        "functional": functional,
        "pseudopotential_library": "PseudoDojo v0.4 (PBE, stringent)",
        "estimated_walltime_h": 24,
        "recommended_cores": 64,
        "recommended_queue": "standard",
    }

    return _ok(tool_name, {
        "structure_id": structure_id,
        "input_files": input_files,
        "calculation_plan": calculation_plan,
        "functional": functional,
        "spin_polarized": spin_polarized,
        "status": "mock_only",
    }, warnings=[
        "QE input is MOCKED — atomic positions and pseudopotentials are placeholders.",
        "Use QuantumEspressoAdapter in adapters/materials_design_adapters.py for real input generation.",
    ], next_actions=[
        "Submit to HPC via AiiDAAdapter or manually.",
    ])


async def prepare_mp_like_vasp_input(
    structure_id: str,
    workflow_type: str = "relax",
) -> dict[str, Any]:
    """Generate Materials Project / atomate style VASP input plan (mock).

    Args:
        structure_id: Structure identifier from build_initial_structure_mock.
        workflow_type: "relax", "static", "band_structure", or "dos".

    Returns:
        Unified dict with INCAR tags, KPOINTS plan, POTCAR suggestions, workflow_plan.
    """
    tool_name = "prepare_mp_like_vasp_input"
    if not structure_id or not structure_id.strip():
        return _err(tool_name, "structure_id must not be empty")
    valid_types = {"relax", "static", "band_structure", "dos"}
    if workflow_type not in valid_types:
        return _err(tool_name, f"Invalid workflow_type '{workflow_type}'. Must be one of {sorted(valid_types)}")

    incar_tags = _MOCK_VASP_INCAR.get(workflow_type, _MOCK_VASP_INCAR["relax"])

    kpoints_plan = {
        "relax": "Gamma-centered 6x6x6 for ~6 Å cell",
        "static": "Gamma-centered 8x8x8 for accurate charge density",
        "band_structure": "Line-mode along high-symmetry path Γ–X–M–Γ–R",
        "dos": "Gamma-centered 12x12x12 for smooth DOS",
    }

    potcar_suggestions = {
        "Cs": "Cs_sv", "Pb": "Pb_d", "Sn": "Sn_d", "I": "I",
        "Br": "Br", "Cl": "Cl", "MA": "C_H_N (molecule)",
        "Ag": "Ag", "Bi": "Bi_d", "In": "In_d", "Sb": "Sb",
    }

    workflow_plan = {
        "workflow_type": workflow_type,
        "stages": ["structure_optimization", workflow_type] if workflow_type != "relax" else ["structure_optimization"],
        "functional": "PBE",
        "pseudopotentials": "PBE.54 (VASP recommended)",
        "estimated_runtime_core_hours": {"relax": 48, "static": 12, "band_structure": 24, "dos": 16}.get(workflow_type, 24),
    }

    return _ok(tool_name, {
        "structure_id": structure_id,
        "incar_tags": incar_tags,
        "kpoints_plan": kpoints_plan[workflow_type],
        "potcar_suggestions": potcar_suggestions,
        "workflow_plan": workflow_plan,
        "status": "mock_only",
    }, warnings=[
        "VASP input is MOCKED — not a real calculation-ready input set.",
        "Use VASPAdapter or Atomate2Adapter for real VASP input generation.",
    ], next_actions=[
        f"Run structure optimization, then follow with 'static' for charge density.",
    ])


# =============================================================================
# Workflow 5: Database & Ranking
# =============================================================================


async def query_materials_database_mock(
    formula: str,
    database: str = "materials_project",
) -> dict[str, Any]:
    """Mock query against major computational materials databases.

    Args:
        formula: Chemical formula to query, e.g. "CsPbI3".
        database: "materials_project", "oqmd", "nomad", or "optimade".

    Returns:
        Unified dict with database-specific records and status.
    """
    tool_name = "query_materials_database_mock"
    if not formula or not formula.strip():
        return _err(tool_name, "formula must not be empty")
    valid_dbs = {"materials_project", "oqmd", "nomad", "optimade"}
    if database not in valid_dbs:
        return _err(tool_name, f"Invalid database '{database}'. Must be one of {sorted(valid_dbs)}")

    all_records = _MOCK_DATABASE_RECORDS.get(database, [])
    # Filter by formula match
    records = [r for r in all_records if r.get("formula", "").lower() == formula.lower()]

    warnings: list[str] = [
        f"Database query is MOCKED — not a real {database} API call.",
        "Use corresponding adapter in adapters/materials_design_adapters.py for real queries.",
    ]

    if not records:
        warnings.append(f"No records found for {formula} in mock {database} data")

    return _ok(tool_name, {
        "formula": formula,
        "database": database,
        "records": records,
        "n_records": len(records),
        "status": "mock_only",
    }, warnings=warnings, next_actions=[
        "deduplicate_known_materials(candidates=..., database_records=records)",
        "rank_material_targets(candidates=...)",
    ])


async def deduplicate_known_materials(
    candidates: list[dict[str, Any]],
    database_records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Identify novel vs. known materials by comparing against database records.

    Real logic — formula-based matching.

    Args:
        candidates: Candidate material dicts (from enumeration/generation).
        database_records: Database records (from query_materials_database_mock).

    Returns:
        Unified dict with novel_candidates, duplicate_candidates, novelty_summary.
    """
    tool_name = "deduplicate_known_materials"
    if not candidates:
        return _err(tool_name, "candidates must not be empty")

    # Build set of known formulas
    known_formulas: set[str] = set()
    for rec in database_records:
        formula = rec.get("formula", "").strip().lower()
        if formula:
            known_formulas.add(formula)

    novel: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    for c in candidates:
        cand_formula = c.get("formula", "").strip().lower()
        if cand_formula in known_formulas:
            duplicates.append(c)
        else:
            novel.append(c)

    return _ok(tool_name, {
        "novel_candidates": novel,
        "duplicate_candidates": duplicates,
        "novelty_summary": {
            "n_input": len(candidates),
            "n_novel": len(novel),
            "n_duplicate": len(duplicates),
            "novelty_fraction": round(len(novel) / len(candidates), 3) if candidates else 0,
            "known_formulas_in_db": sorted(known_formulas),
        },
    }, next_actions=[
        "rank_material_targets(candidates=novel_candidates)",
        "build_initial_structure_mock() for novel candidates",
    ])


async def compute_formation_energy(
    total_energy_eV: float,
    reference_energies: dict[str, float],
    composition: dict[str, int],
) -> dict[str, Any]:
    """Calculate formation energy ΔH_f = E_total - Σ(n_i * μ_i).

    Real calculation.

    Args:
        total_energy_eV: DFT total energy of the compound in eV.
        reference_energies: Dict of {element: reference_energy_eV} for each element.
        composition: Dict of {element: count} specifying the formula unit.

    Returns:
        Unified dict with formation_energy_eV_per_atom and explanation.
    """
    tool_name = "compute_formation_energy"
    if not reference_energies:
        return _err(tool_name, "reference_energies must not be empty")
    if not composition:
        return _err(tool_name, "composition must not be empty")

    total_atoms = sum(composition.values())
    if total_atoms <= 0:
        return _err(tool_name, "composition must have positive atom counts")

    sum_ref_energies = 0.0
    missing: list[str] = []
    detail_parts: list[str] = []
    for elem, count in composition.items():
        if elem not in reference_energies:
            missing.append(elem)
            continue
        mu = reference_energies[elem]
        sum_ref_energies += count * mu
        detail_parts.append(f"{count} × μ_{elem}({mu:.3f}) = {count * mu:.3f}")

    if missing:
        return _err(tool_name, f"Missing reference energies for: {missing}")

    formation_energy = total_energy_eV - sum_ref_energies
    form_per_atom = round(formation_energy / total_atoms, 6)

    explanation = (
        f"ΔH_f = E_total({total_energy_eV:.3f}) - Σ({'+'.join(detail_parts)}) = "
        f"{formation_energy:.3f} eV. "
    )
    if form_per_atom < -0.5:
        explanation += "Strongly stable — likely synthesizable."
    elif form_per_atom < 0:
        explanation += "Marginally stable — may be synthesizable under controlled conditions."
    elif form_per_atom < 0.2:
        explanation += "Metastable — possibly accessible as thin film or at low T."
    else:
        explanation += "Unstable — unlikely to form without special conditions."

    return _ok(tool_name, {
        "formation_energy_eV": round(formation_energy, 6),
        "formation_energy_eV_per_atom": form_per_atom,
        "total_atoms": total_atoms,
        "explanation": explanation,
        "calculation_details": {
            "total_energy_eV": total_energy_eV,
            "sum_reference_energies_eV": round(sum_ref_energies, 6),
            "reference_energies_used": dict(reference_energies),
        },
    }, next_actions=[
        "compute_hull_distance_mock(formula=..., formation_energy_eV_per_atom=...)",
        "rank_material_targets(candidates=...)",
    ])


async def compute_hull_distance_mock(
    formula: str,
    formation_energy_eV_per_atom: float,
    competing_phases: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Mock convex hull distance computation.

    Args:
        formula: Chemical formula.
        formation_energy_eV_per_atom: Formation energy per atom from compute_formation_energy.
        competing_phases: Optional list of competing phase dicts.

    Returns:
        Unified dict with hull_distance_eV_per_atom, stable_flag, decomposition_products.
    """
    tool_name = "compute_hull_distance_mock"
    if not formula or not formula.strip():
        return _err(tool_name, "formula must not be empty")

    hull_data = _MOCK_HULL_DATA.get(formula, {
        "hull_distance_eV_per_atom": 0.05,
        "stable": False,
        "decomposition_products": [f"Unknown decomposition for {formula}"],
    })

    return _ok(tool_name, {
        "formula": formula,
        "hull_distance_eV_per_atom": hull_data["hull_distance_eV_per_atom"],
        "stable_flag": hull_data["stable"],
        "decomposition_products": hull_data["decomposition_products"],
        "formation_energy_eV_per_atom": formation_energy_eV_per_atom,
        "status": "mock_only",
    }, warnings=[
        "Hull distance is MOCKED — not from real convex hull construction.",
        "Use pymatgen.analysis.phase_diagram for real convex hull in Phase 2.",
    ], next_actions=[
        "rank_material_targets(candidates=...)",
    ])


async def rank_material_targets(
    candidates: list[dict[str, Any]],
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Multi-objective ranking of material candidates. Real calculation.

    Normalizes each metric to [0, 1] using min-max scaling, computes weighted sum.

    Args:
        candidates: List of candidate dicts. Each should have numeric fields:
            bandgap_ev, hull_distance_eV_per_atom, and formula.
        weights: Dict of {metric: weight}. Default: bandgap=0.3, hull_distance=0.3,
            toxicity=0.2, cost=0.1, novelty=0.1.

    Returns:
        Unified dict with ranked_candidates and scoring_explanation.
    """
    tool_name = "rank_material_targets"
    if not candidates:
        return _err(tool_name, "candidates must not be empty")

    default_weights = {
        "bandgap": 0.30, "hull_distance": 0.30,
        "toxicity": 0.20, "cost": 0.10, "novelty": 0.10,
    }
    w = dict(weights) if weights else default_weights
    # Fill missing weight keys
    for k, v in default_weights.items():
        w.setdefault(k, v)

    # Normalize total to 1.0
    total_w = sum(w.values())
    if total_w > 0:
        w = {k: v / total_w for k, v in w.items()}

    # Extract metrics for each candidate
    def _get_metrics(c: dict) -> dict[str, float]:
        formula = c.get("formula", "")
        elements = _parse_formula(formula)
        # Toxicity: max toxicity score of constituent elements
        tox = max((_TOXICITY_SCORES.get(e, 0.0) for e in elements), default=0.0)
        # Cost: max cost factor of constituent elements
        cost = max((_ELEMENT_COST_FACTOR.get(e, 0.0) for e in elements), default=0.0)
        # Bandgap: prefer 1.0–2.0 eV range (ideal for single-junction)
        bg = c.get("bandgap_ev") or _estimate_bandgap(formula)
        bg_score = 1.0 - abs(bg - 1.5) / 2.0  # max at 1.5 eV, decays
        bg_score = max(0, min(1, bg_score))
        # Hull distance: lower is better
        hd = c.get("hull_distance_eV_per_atom", 0.05)
        hd_score = max(0, 1 - hd / 0.2)  # 0 at 0.2 eV/atom
        # Novelty: penalize common compositions (heuristic)
        novelty = 0.5  # default
        if "Pb" in formula and "I" in formula:
            novelty = 0.2  # very common
        elif "Sn" in formula:
            novelty = 0.6
        elif "Bi" in formula or "Sb" in formula:
            novelty = 0.7

        return {"bandgap": bg_score, "hull_distance": hd_score,
                "toxicity": 1 - tox, "cost": 1 - cost, "novelty": novelty}

    # Min-max normalization across candidates
    all_metrics = [_get_metrics(c) for c in candidates]
    metric_keys = ["bandgap", "hull_distance", "toxicity", "cost", "novelty"]
    normalized: list[dict[str, float]] = []
    for m in all_metrics:
        norm = {}
        for key in metric_keys:
            vals = [m2[key] for m2 in all_metrics]
            vmin, vmax = min(vals), max(vals)
            if vmax - vmin > 1e-9:
                norm[key] = (m[key] - vmin) / (vmax - vmin)
            else:
                norm[key] = 0.5
        normalized.append(norm)

    # Compute weighted scores
    for i, c in enumerate(candidates):
        score = sum(w[k] * normalized[i].get(k, 0) for k in metric_keys)
        c["_rank_score"] = round(score, 4)
        c["_metric_scores"] = {k: round(v, 3) for k, v in all_metrics[i].items()}
        c["_normalized_scores"] = {k: round(v, 3) for k, v in normalized[i].items()}

    ranked = sorted(candidates, key=lambda c: c.get("_rank_score", 0), reverse=True)

    return _ok(tool_name, {
        "ranked_candidates": ranked,
        "n_candidates": len(ranked),
        "weights_used": w,
        "metric_keys": metric_keys,
        "scoring_explanation": (
            "Candidates ranked by weighted sum of normalized metrics: "
            + ", ".join(f"{k}={w[k]:.2f}" for k in metric_keys) + ". "
            "Metrics normalized via min-max scaling. Higher score = better candidate."
        ),
    }, next_actions=[
        "build_initial_structure_mock() for top-ranked candidates",
        "compute_formation_energy() for top-ranked candidates",
    ])


# =============================================================================
# Workflow: HHPM (Hybrid Halide Perovskite Monolayer)
# =============================================================================


async def build_hhpm_candidate(
    organic_cation: str,
    metal: str,
    halide: str,
    layer_thickness: int = 1,
) -> dict[str, Any]:
    """Build a hybrid halide perovskite monolayer (HHPM) candidate configuration.

    Real composition builder.

    Args:
        organic_cation: Organic spacer cation, e.g. "PEA", "BA", "PMA".
        metal: B-site metal, e.g. "Pb", "Sn", "Ge".
        halide: X-site halide, e.g. "I", "Br", "Cl".
        layer_thickness: Number of inorganic octahedral layers (1 = monolayer).

    Returns:
        Unified dict with candidate and reduced_configuration_summary.
    """
    tool_name = "build_hhpm_candidate"
    if not organic_cation or not organic_cation.strip():
        return _err(tool_name, "organic_cation must not be empty")
    if not metal or not metal.strip():
        return _err(tool_name, "metal must not be empty")
    if not halide or not halide.strip():
        return _err(tool_name, "halide must not be empty")
    if layer_thickness < 1:
        return _err(tool_name, "layer_thickness must be >= 1")

    # Determine formula
    metal_ion = f"{metal}2+"
    hal_ion = f"{halide}-"
    inorganic_layer = f"{metal}{halide}4"
    spacer = f"{organic_cation}+"

    if layer_thickness == 1:
        formula = f"({organic_cation})2{metal}{halide}4_monolayer"
    else:
        formula = f"({organic_cation})2({metal}{halide}3)_{layer_thickness-1}{metal}{halide}4"

    # Estimate properties
    bg = _estimate_bandgap(formula)
    r_b = _get_radius(metal_ion)
    r_x = _get_radius(hal_ion)
    mu = round(r_b / r_x, 4) if r_b and r_x and r_x > 0 else None

    candidate = {
        "formula": formula,
        "organic_cation": organic_cation,
        "metal": metal,
        "halide": halide,
        "layer_thickness": layer_thickness,
        "estimated_bandgap_ev": bg,
        "octahedral_factor": mu,
        "dimensionality": f"{layer_thickness}L-monolayer",
        "configuration_type": "HHPM",
    }

    reduced_summary = {
        "n_organic_cations": 2,
        "n_metal_atoms": layer_thickness,
        "n_halide_atoms": 3 * layer_thickness + 1,
        "total_atoms_per_formula_unit": 2 + layer_thickness + (3 * layer_thickness + 1),
        "likely_exciton_binding_meV": round(300 + 100 * (1 - 1 / layer_thickness) if layer_thickness > 0 else 300),
    }

    return _ok(tool_name, {
        "candidate": candidate,
        "reduced_configuration_summary": reduced_summary,
    }, next_actions=[
        "reduce_cation_orientation_space_mock(candidate=...)",
        "prepare_aiida_hhpm_workflow_mock(candidate=...)",
    ])


async def reduce_cation_orientation_space_mock(
    candidate: dict[str, Any],
    symmetry_constraints: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Mock symmetry reduction of organic cation orientation degrees of freedom.

    Args:
        candidate: Candidate dict from build_hhpm_candidate.
        symmetry_constraints: Optional dict with symmetry group info.

    Returns:
        Unified dict with representative_configurations and reduction_ratio.
    """
    tool_name = "reduce_cation_orientation_space_mock"
    if not candidate:
        return _err(tool_name, "candidate must not be empty")

    organic = candidate.get("organic_cation", "PEA")
    n_cations = 2  # from HHPM structure

    # Mock: organic cations have free rotation → large config space
    raw_configs = {"PEA": 36, "BA": 24, "PMA": 12, "GUA": 48}.get(organic, 24)
    symmetry_group = (symmetry_constraints or {}).get("space_group", "P2_1/a")

    # Symmetry reduction factors
    reduction_factors = {"P2_1/a": 0.125, "C2/c": 0.167, "P-1": 0.25, "Pm-3m": 0.04}
    factor = reduction_factors.get(symmetry_group, 0.2)

    reduced_per_cation = max(1, int(raw_configs * factor))
    total_reduced = reduced_per_cation ** n_cations

    representative = [
        {"orientation_id": f"orient-{i:03d}",
         "tilt_angle_deg": round(15 + i * 7, 1),
         "rotation_angle_deg": round(i * 30, 1),
         "symmetry_equivalent": i > 3}
        for i in range(min(total_reduced, 12))
    ]

    return _ok(tool_name, {
        "representative_configurations": representative,
        "reduction_ratio": round(factor ** n_cations, 4),
        "n_raw_configurations": raw_configs ** n_cations,
        "n_reduced_configurations": total_reduced,
        "symmetry_group": symmetry_group,
        "status": "mock_only",
    }, warnings=[
        "Cation orientation reduction is MOCKED — not from DFT or MD sampling.",
        "Use real symmetry analysis or MD sampling for accurate configuration space reduction.",
    ], next_actions=[
        "prepare_aiida_hhpm_workflow_mock(candidate=...)",
    ])


async def prepare_aiida_hhpm_workflow_mock(
    candidate: dict[str, Any],
    code: str = "vasp",
) -> dict[str, Any]:
    """Mock AiiDA HHPM high-throughput workflow preparation.

    Args:
        candidate: Candidate dict from build_hhpm_candidate or reduce_cation_orientation_space_mock.
        code: DFT code to use: "vasp", "siesta", "nwchem", or "qe".

    Returns:
        Unified dict with workflow_id, workflow_steps, provenance_plan, status.
    """
    tool_name = "prepare_aiida_hhpm_workflow_mock"
    if not candidate:
        return _err(tool_name, "candidate must not be empty")
    valid_codes = {"vasp", "siesta", "nwchem", "qe"}
    if code not in valid_codes:
        return _err(tool_name, f"Invalid code '{code}'. Must be one of {sorted(valid_codes)}")

    workflow_id = f"hhpm-wf-{uuid.uuid4().hex[:8]}"
    formula = candidate.get("formula", "unknown")

    workflow_steps = [
        {"step": 1, "name": "structure_import", "action": f"Import {formula} structure into AiiDA database",
         "node_type": "StructureData"},
        {"step": 2, "name": f"{code}_scf", "action": f"Run {code.upper()} SCF calculation",
         "node_type": f"{code.capitalize()}Calculation", "resources": {"cores": 64, "walltime_h": 12}},
        {"step": 3, "name": f"{code}_relax", "action": f"Run {code.upper()} geometry optimization",
         "node_type": f"{code.capitalize()}Calculation", "resources": {"cores": 64, "walltime_h": 48}},
        {"step": 4, "name": f"{code}_bands", "action": f"Run {code.upper()} band structure",
         "node_type": f"{code.capitalize()}Calculation", "resources": {"cores": 32, "walltime_h": 6}},
        {"step": 5, "name": "results_collection", "action": "Collect and parse all outputs",
         "node_type": "WorkChain"},
        {"step": 6, "name": "provenance_export", "action": "Export full provenance graph to AiiDA archive",
         "node_type": "ExportData"},
    ]

    provenance_plan = {
        "tracked_entities": ["structure", "calculation_inputs", "calculation_outputs", "parsed_results"],
        "graph_visualization": True,
        "reproducibility_level": "full",
        "export_format": "aiida-archive",
    }

    return _ok(tool_name, {
        "workflow_id": workflow_id,
        "workflow_steps": workflow_steps,
        "provenance_plan": provenance_plan,
        "code": code,
        "formula": formula,
        "n_steps": len(workflow_steps),
        "status": "mock_only",
    }, warnings=[
        "AiiDA workflow is MOCKED — not submitted to any AiiDA daemon.",
        "Use AiiDAAdapter in adapters/materials_design_adapters.py for real workflow submission.",
        "Requires configured AiiDA profile, computer node, and code node.",
    ], next_actions=[
        "Submit via AiiDAAdapter.submit_workflow() when infrastructure is ready.",
        "Monitor with 'verdi process list' after real submission.",
    ])
