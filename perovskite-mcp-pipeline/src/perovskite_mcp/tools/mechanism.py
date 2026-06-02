"""
Mechanism Analysis MCP Tools
=============================
面向钙钛矿材料研究中的机理分析，封装三大工作流：
  1. MLFF/MD 轨迹 → PDynA 结构动力学描述符 → 八面体倾斜/A位取向/局域晶格畸变
  2. DFT 缺陷形成能/迁移势垒 → drift-diffusion 模拟 → J-V 迟滞/内建电场畸变
  3. DFT 电子结构/相稳定/界面能级 → TRPL/EIS/J-V 证据链 → 机理推断

所有工具第一阶段均为 mock/stub，不真实调用外部计算软件。
真实外部工具接口在 adapters/mechanism_adapters.py 中预留。
"""

from __future__ import annotations

import math
import time
import uuid
from typing import Any, Optional

# =============================================================================
# Deterministic mock data — shared across all tools
# =============================================================================

_MOCK_STRUCTURE_IDS = {
    "MAPbI3": "struct-MA-Pb-I-001",
    "FAPbI3": "struct-FA-Pb-I-001",
    "CsPbI3": "struct-Cs-Pb-I-001",
    "FAPbBr3": "struct-FA-Pb-Br-001",
    "CsSnI3": "struct-Cs-Sn-I-001",
    "MA3Bi2I9": "struct-MA-Bi-I-001",
    "Cs2AgBiBr6": "struct-Cs-Ag-Bi-Br-001",
}

_MOCK_TRAJECTORY_METADATA: dict[str, dict[str, Any]] = {
    "traj-default-001": {
        "n_frames": 10001,
        "n_atoms": 384,
        "time_ps": 10.0,
        "timestep_fs": 1.0,
        "temperature_K": 300.0,
        "format": "extxyz",
        "source": "mock MACE-MP0 NVT ensemble",
        "cell": [25.48, 25.48, 25.48, 90.0, 90.0, 90.0],
        "formula": "CsPbI3",
        "machine": "mock-hpc-node-01",
    },
}

_MOCK_PDYNA_DESCRIPTORS: dict[str, dict[str, Any]] = {
    "perovskite-standard": {
        "octahedral_tilting": {
            "mean_tilt_angle_deg": 13.5,
            "max_tilt_angle_deg": 24.8,
            "distribution": "gaussian",
            "std_tilt_deg": 4.2,
            "correlation_length_ang": 8.3,
        },
        "octahedral_distortion": {
            "mean_bond_length_variance": 0.012,
            "angle_variance": 3.7,
            "bond_strain_index": 0.08,
        },
        "local_lattice_parameters": {
            "mean_a_ang": 6.28,
            "std_a_ang": 0.15,
            "mean_c_over_a": 1.003,
        },
        "a_site_orientation": {
            "mean_dipole_magnitude_D": 2.3,
            "orientational_order_S2": 0.45,
            "relaxation_time_ps": 2.7,
        },
    },
    "2D-perovskite": {
        "octahedral_tilting": {
            "mean_tilt_angle_deg": 10.2,
            "max_tilt_angle_deg": 18.5,
            "distribution": "in-plane biased",
            "std_tilt_deg": 3.1,
            "correlation_length_ang": 12.0,
        },
        "octahedral_distortion": {
            "mean_bond_length_variance": 0.008,
            "angle_variance": 2.4,
            "bond_strain_index": 0.05,
        },
        "local_lattice_parameters": {
            "mean_a_ang": 6.15,
            "std_a_ang": 0.09,
            "mean_c_over_a": 1.012,
        },
        "a_site_orientation": {
            "mean_dipole_magnitude_D": 1.8,
            "orientational_order_S2": 0.72,
            "relaxation_time_ps": 8.3,
        },
    },
}

_MOCK_DEVICE_STACKS = {
    "n-i-p-classic": {
        "layers": [
            {"name": "FTO", "thickness_nm": 300, "work_function_eV": 4.4},
            {"name": "TiO2", "thickness_nm": 30, "role": "ETL", "electron_mobility": 0.1},
            {"name": "MAPbI3", "thickness_nm": 500, "role": "absorber", "defect_density": 1e15},
            {"name": "Spiro-OMeTAD", "thickness_nm": 200, "role": "HTL", "hole_mobility": 0.001},
            {"name": "Au", "thickness_nm": 80, "work_function_eV": 5.1},
        ],
    },
    "n-i-p-SnO2": {
        "layers": [
            {"name": "ITO", "thickness_nm": 150, "work_function_eV": 4.7},
            {"name": "SnO2", "thickness_nm": 20, "role": "ETL", "electron_mobility": 0.5},
            {"name": "FAPbI3", "thickness_nm": 500, "role": "absorber", "defect_density": 5e14},
            {"name": "Spiro-OMeTAD", "thickness_nm": 180, "role": "HTL", "hole_mobility": 0.001},
            {"name": "Au", "thickness_nm": 80, "work_function_eV": 5.1},
        ],
    },
    "p-i-n": {
        "layers": [
            {"name": "ITO", "thickness_nm": 150, "work_function_eV": 4.7},
            {"name": "PTAA", "thickness_nm": 10, "role": "HTL", "hole_mobility": 0.01},
            {"name": "FAPbI3", "thickness_nm": 500, "role": "absorber", "defect_density": 5e14},
            {"name": "C60", "thickness_nm": 25, "role": "ETL", "electron_mobility": 1.0},
            {"name": "BCP", "thickness_nm": 6, "role": "buffer"},
            {"name": "Ag", "thickness_nm": 100, "work_function_eV": 4.26},
        ],
    },
}

_MOCK_IONMONGER_RESULTS = {
    "JV": {
        "voltage_V": list(round(v, 2) for v in [v / 100 for v in range(-20, 121, 2)]),
        "current_density_fwd": [],
        "current_density_rev": [],
        "pce_fwd": 21.5,
        "pce_rev": 19.8,
        "hysteresis_index": 7.9,
        "internal_potential": {"Vbi_V": 1.05, "depletion_width_nm": 120},
        "ion_profile": {"peak_position_nm": 30, "ion_density_peak": 5e18},
    },
    "hysteresis": {
        "scan_rates": [0.01, 0.05, 0.1, 0.5, 1.0],
        "hi_vs_rate": [2.1, 5.3, 7.9, 14.2, 21.8],
        "critical_rate_V_per_s": 0.08,
    },
}

_MOCK_BAND_ALIGNMENTS = {
    "MAPbI3-TiO2": {
        "perovskite_vbm": -5.43,
        "perovskite_cbm": -3.88,
        "etl_cbm": -4.0,
        "band_offset_eV": 0.12,
        "favorable": True,
    },
    "MAPbI3-Spiro": {
        "perovskite_vbm": -5.43,
        "perovskite_cbm": -3.88,
        "htl_homo": -5.2,
        "band_offset_eV": -0.23,
        "favorable": True,
    },
    "FAPbI3-SnO2": {
        "perovskite_vbm": -5.65,
        "perovskite_cbm": -4.05,
        "etl_cbm": -4.5,
        "band_offset_eV": 0.45,
        "favorable": True,
    },
}

_MOCK_EVIDENCE_TABLE: list[dict[str, Any]] = [
    {
        "claim": "Ion migration causes J-V hysteresis",
        "evidence": [
            {"source": "DFT NEB", "strength": "strong", "finding": "I- migration barrier 0.32 eV"},
            {"source": "IonMonger sim", "strength": "strong", "finding": "Hysteresis scales with ion mobility"},
            {"source": "EIS", "strength": "moderate", "finding": "Low-frequency capacitance consistent with ion motion"},
        ],
    },
    {
        "claim": "A-site cation rotation stabilizes cubic phase",
        "evidence": [
            {"source": "MLFF-MD", "strength": "strong", "finding": "FA+ reorientation time 2.7 ps at 300K"},
            {"source": "PDynA", "strength": "strong", "finding": "Orientational order S2=0.45"},
            {"source": "XRD", "strength": "moderate", "finding": "Broadened superlattice peaks"},
        ],
    },
    {
        "claim": "Interface recombination dominates at ETL/perovskite",
        "evidence": [
            {"source": "TRPL", "strength": "moderate", "finding": "τ1=12 ns on TiO2 vs τ1=85 ns on glass"},
            {"source": "EIS", "strength": "moderate", "finding": "R_rec=120 Ω at ETL interface"},
            {"source": "DFT band alignment", "strength": "strong", "finding": "CBM offset 0.12 eV at MAPbI3/TiO2"},
        ],
    },
]

# =============================================================================
# Unified output helper
# =============================================================================

def _ok(tool: str, data: dict[str, Any], warnings: list[str] | None = None,
        next_actions: list[str] | None = None) -> dict[str, Any]:
    return {
        "success": True,
        "tool": tool,
        "data": data,
        "warnings": warnings or [],
        "next_actions": next_actions or [],
    }

def _err(tool: str, error: str, warnings: list[str] | None = None) -> dict[str, Any]:
    return {
        "success": False,
        "tool": tool,
        "data": {},
        "error": error,
        "warnings": warnings or [],
        "next_actions": [],
    }

# =============================================================================
# Tool 1: run_mace_md_mock
# =============================================================================

async def run_mace_md_mock(
    structure_id: str,
    temperature_K: float = 300.0,
    time_ps: float = 10.0,
    timestep_fs: float = 1.0,
) -> dict[str, Any]:
    """Simulate running MACE/MACE-MP0 MLFF molecular dynamics on a perovskite structure.

    This is a **mock only** implementation. It does NOT run MACE, submit jobs,
    or consume real compute resources. Real MACE execution is deferred to the
    MACEAdapter in adapters/mechanism_adapters.py.

    Args:
        structure_id: Identifier for the input structure (e.g., "CsPbI3").
        temperature_K: Simulation temperature in Kelvin.
        time_ps: Total simulation time in picoseconds.
        timestep_fs: Integration timestep in femtoseconds.

    Returns:
        Unified dict with trajectory_id, frame_count, and mock status.
    """
    tool_name = "run_mace_md_mock"

    if not structure_id or not structure_id.strip():
        return _err(tool_name, "structure_id must not be empty")

    if temperature_K <= 0 or time_ps <= 0 or timestep_fs <= 0:
        return _err(tool_name, "temperature_K, time_ps, timestep_fs must all be positive")

    n_steps = int(time_ps * 1000 / timestep_fs)
    frame_interval = max(1, n_steps // 100)
    frame_count = n_steps // frame_interval + 1

    resolved_id = _MOCK_STRUCTURE_IDS.get(structure_id, f"struct-{structure_id}-mock")
    trajectory_id = f"traj-mace-{uuid.uuid4().hex[:8]}"
    _MOCK_TRAJECTORY_METADATA[trajectory_id] = {
        "n_frames": frame_count,
        "n_atoms": 384,
        "time_ps": time_ps,
        "timestep_fs": timestep_fs,
        "temperature_K": temperature_K,
        "format": "extxyz",
        "source": "mock MACE-MP0 NVT (Langevin thermostat)",
        "cell": [25.48, 25.48, 25.48, 90.0, 90.0, 90.0],
        "formula": structure_id,
    }

    return _ok(tool_name, {
        "trajectory_id": trajectory_id,
        "structure_id": resolved_id,
        "frame_count": frame_count,
        "temperature_K": temperature_K,
        "time_ps": time_ps,
        "timestep_fs": timestep_fs,
        "ensemble": "NVT (Langevin, friction=0.01 fs⁻¹)",
        "calculator": "MACE-MP0 (mock)",
        "status": "mock_only",
    }, warnings=[
        "Not running real MACE — this is a deterministic mock trajectory ID.",
        f"To run real MACE-MP0 MD, use MACEAdapter in adapters/mechanism_adapters.py "
        f"with a structure file for {structure_id}.",
    ], next_actions=[
        f"load_md_trajectory('{trajectory_id}')",
        "analyze_pdyna_descriptors_mock(trajectory_id)",
    ])


# =============================================================================
# Tool 2: load_md_trajectory
# =============================================================================

async def load_md_trajectory(
    trajectory_path: str,
    format: str = "mock",
) -> dict[str, Any]:
    """Load or mock-load an MD trajectory in various formats.

    Supported formats: XDATCAR, xyz, extxyz, ase_traj, lammps_dump, mock.
    Mock mode returns deterministic metadata without reading real files.

    Args:
        trajectory_path: Path or trajectory_id to load.
        format: File format identifier.

    Returns:
        Unified dict with trajectory metadata and available analyses.
    """
    tool_name = "load_md_trajectory"

    valid_formats = {"XDATCAR", "xyz", "extxyz", "ase_traj", "lammps_dump", "mock"}
    if format not in valid_formats:
        return _err(tool_name, f"Unsupported format '{format}'. Must be one of {sorted(valid_formats)}")

    # Try to look up from mock registry by trajectory_id
    meta = _MOCK_TRAJECTORY_METADATA.get(trajectory_path)
    if meta is None:
        traj_id = f"traj-{uuid.uuid4().hex[:8]}"
        meta = {
            "n_frames": 5001,
            "n_atoms": 384,
            "time_ps": 5.0,
            "timestep_fs": 1.0,
            "temperature_K": 300.0,
            "format": format,
            "source": "mock generic MD trajectory",
            "cell": [25.48, 25.48, 25.48, 90.0, 90.0, 90.0],
            "formula": "unknown",
        }
        _MOCK_TRAJECTORY_METADATA[traj_id] = meta
    else:
        traj_id = trajectory_path

    available = [
        "analyze_pdyna_descriptors_mock",
        "compute_octahedral_tilting",
        "compute_a_site_orientation",
        "compute_rdf",
        "compute_msd",
    ]

    return _ok(tool_name, {
        "trajectory_id": traj_id,
        "n_frames": meta["n_frames"],
        "n_atoms": meta["n_atoms"],
        "format": meta["format"],
        "time_ps": meta["time_ps"],
        "temperature_K": meta["temperature_K"],
        "formula": meta.get("formula", "unknown"),
        "cell": meta.get("cell"),
        "available_analysis": available,
    }, warnings=[
        "Mock trajectory data — no real file I/O performed."
    ] if format == "mock" else [], next_actions=[
        f"analyze_pdyna_descriptors_mock('{traj_id}')",
    ])


# =============================================================================
# Tool 3: analyze_pdyna_descriptors_mock
# =============================================================================

async def analyze_pdyna_descriptors_mock(
    trajectory_id: str,
    perovskite_type: str = "ABX3",
) -> dict[str, Any]:
    """Mock PDynA structural dynamics descriptor analysis.

    Computes octahedral tilting, distortion, local lattice parameters,
    and A-site orientation statistics from a (mock) MD trajectory.

    Args:
        trajectory_id: Trajectory identifier from run_mace_md_mock or load_md_trajectory.
        perovskite_type: Perovskite structural type (ABX3, A2BBX6, hybrid, unknown).

    Returns:
        Unified dict with PDynA descriptors.
    """
    tool_name = "analyze_pdyna_descriptors_mock"

    valid_types = {"ABX3", "A2BBX6", "hybrid", "unknown"}
    if perovskite_type not in valid_types:
        return _err(tool_name, f"Invalid perovskite_type '{perovskite_type}'. Must be one of {sorted(valid_types)}")

    traj_meta = _MOCK_TRAJECTORY_METADATA.get(trajectory_id, {})

    if perovskite_type in ("ABX3", "hybrid"):
        key = "perovskite-standard"
    elif perovskite_type == "A2BBX6":
        key = "2D-perovskite"
    else:
        key = "perovskite-standard"

    descriptors = _MOCK_PDYNA_DESCRIPTORS[key]

    octahedral_tilting = descriptors["octahedral_tilting"]
    n_frames = traj_meta.get("n_frames", 10001)
    spatial_corr = {
        "tilting_spatial_correlation_length_ang": octahedral_tilting["correlation_length_ang"],
        "orientational_correlation_length_ang": 10.5 if perovskite_type == "ABX3" else 14.2,
        "strain_correlation_length_ang": 6.1,
    }

    return _ok(tool_name, {
        "trajectory_id": trajectory_id,
        "perovskite_type": perovskite_type,
        "n_frames_analyzed": n_frames // 10,
        "octahedral_tilting": {
            "mean_tilt_angle_deg": octahedral_tilting["mean_tilt_angle_deg"],
            "max_tilt_angle_deg": octahedral_tilting["max_tilt_angle_deg"],
            "std_tilt_deg": octahedral_tilting["std_tilt_deg"],
            "distribution_type": octahedral_tilting["distribution"],
        },
        "octahedral_distortion": descriptors["octahedral_distortion"],
        "local_lattice_parameters": descriptors["local_lattice_parameters"],
        "a_site_orientation": descriptors["a_site_orientation"],
        "spatial_correlation_summary": spatial_corr,
        "status": "mock_only",
    }, warnings=[
        "PDynA analysis is mocked — no real trajectory processing performed.",
        "Use PDynAAdapter for production analysis with real MD data.",
    ], next_actions=[
        "compute_octahedral_tilting(bond_angles_deg=[...])",
        "compute_a_site_orientation(orientation_vectors=[...])",
        "infer_dynamic_instability_mechanism(pdyna_descriptors=...)",
    ])


# =============================================================================
# Tool 4: compute_octahedral_tilting
# =============================================================================

async def compute_octahedral_tilting(
    bond_angles_deg: list[float],
) -> dict[str, Any]:
    """Compute PbX₆ / BX₆ octahedral tilting metrics from bond angles.

    The tilting angle is computed as the deviation from the ideal 180° or 90°
    B–X–B bond angle. The Glazer notation classifies tilting patterns.

    Args:
        bond_angles_deg: List of B–X–B bond angles in degrees (in-plane and out-of-plane).

    Returns:
        Unified dict with mean/max tilt, distortion level, and interpretation.
    """
    tool_name = "compute_octahedral_tilting"

    if not bond_angles_deg:
        return _err(tool_name, "bond_angles_deg must not be empty")
    if any(a <= 0 or a > 360 for a in bond_angles_deg):
        return _err(tool_name, "All bond angles must be in (0, 360] degrees")

    # Tilt = |180 - angle| for axial B-X-B, |90 - angle| for equatorial
    axial_tilts = [abs(180.0 - a) for a in bond_angles_deg if a > 150]
    equatorial_tilts = [abs(90.0 - a) for a in bond_angles_deg if 60 < a < 120]

    all_tilts = axial_tilts + equatorial_tilts
    if not all_tilts:
        return _err(tool_name, "No valid B-X-B angles found in input")

    mean_tilt = round(sum(all_tilts) / len(all_tilts), 3)
    max_tilt = round(max(all_tilts), 3)

    if mean_tilt < 5:
        distortion = "negligible (nearly ideal cubic)"
        glazer_hint = "a⁰a⁰a⁰"
    elif mean_tilt < 10:
        distortion = "mild (slightly distorted)"
        glazer_hint = "a⁰a⁰c⁻ or a⁻a⁻a⁻"
    elif mean_tilt < 20:
        distortion = "moderate (clearly distorted, likely orthorhombic/tetragonal)"
        glazer_hint = "a⁻a⁻c⁺ or a⁻b⁺a⁻"
    else:
        distortion = "severe (strongly distorted, possible phase transition)"
        glazer_hint = "a⁺b⁻c⁻ or non-perovskite"

    return _ok(tool_name, {
        "mean_tilt_deg": mean_tilt,
        "max_tilt_deg": max_tilt,
        "n_angles_used": len(all_tilts),
        "axial_tilts_deg": axial_tilts,
        "equatorial_tilts_deg": equatorial_tilts,
        "distortion_level": distortion,
        "glazer_notation_hint": glazer_hint,
        "interpretation": (
            f"Mean octahedral tilt of {mean_tilt}° indicates {distortion}. "
            f"Glazer-like pattern: {glazer_hint}. "
            f"Max tilt {max_tilt}° suggests localized strain at specific octahedra."
        ),
    }, next_actions=[
        "If distortion != 'negligible': check A-site orientation and phase stability.",
        "Cross-reference with XRD superlattice peak analysis.",
    ])


# =============================================================================
# Tool 5: compute_a_site_orientation
# =============================================================================

async def compute_a_site_orientation(
    orientation_vectors: list[list[float]],
) -> dict[str, Any]:
    """Analyze A-site molecular or cation orientation dynamics.

    For hybrid perovskites (MA+, FA+, EA+, GA+), computes the orientational
    order parameter S₂ = ⟨3cos²θ−1⟩/2 and classifies rotational disorder.

    Args:
        orientation_vectors: List of [x, y, z] unit vectors for each A-site
            at a given snapshot or averaged over time. Each vector represents
            the molecular dipole direction (e.g. C–N axis for MA+).

    Returns:
        Unified dict with mean orientation, S₂ order parameter, disorder level.
    """
    tool_name = "compute_a_site_orientation"

    if not orientation_vectors:
        return _err(tool_name, "orientation_vectors must not be empty")

    n = len(orientation_vectors)
    if n < 2:
        return _err(tool_name, "At least 2 orientation vectors required for meaningful statistics")

    # Validate all vectors have 3 components
    for i, v in enumerate(orientation_vectors):
        if len(v) != 3:
            return _err(tool_name, f"Vector {i} must have exactly 3 components (x, y, z)")

    # Mean orientation vector
    mx = sum(v[0] for v in orientation_vectors) / n
    my = sum(v[1] for v in orientation_vectors) / n
    mz = sum(v[2] for v in orientation_vectors) / n

    mean_magnitude = math.sqrt(mx * mx + my * my + mz * mz)

    # Orientational order parameter S₂ = ⟨(3cos²θ − 1) / 2⟩
    # cosθ for each vector is projection onto mean direction
    if mean_magnitude > 1e-9:
        mean_ux, mean_uy, mean_uz = mx / mean_magnitude, my / mean_magnitude, mz / mean_magnitude
        s2_values = []
        for v in orientation_vectors:
            cos_theta = v[0] * mean_ux + v[1] * mean_uy + v[2] * mean_uz
            s2_values.append((3 * cos_theta * cos_theta - 1) / 2)
        s2 = round(sum(s2_values) / n, 4)
    else:
        s2 = 0.0

    if s2 > 0.7:
        disorder_level = "highly ordered (near-ferroelectric)"
    elif s2 > 0.4:
        disorder_level = "partially ordered"
    elif s2 > 0.1:
        disorder_level = "disordered (rotationally fluid)"
    else:
        disorder_level = "fully disordered (isotropic rotation)"

    return _ok(tool_name, {
        "n_sites": n,
        "mean_orientation": [round(mx, 4), round(my, 4), round(mz, 4)],
        "mean_orientation_magnitude": round(mean_magnitude, 4),
        "orientation_order_parameter_S2": s2,
        "rotational_disorder_level": disorder_level,
        "interpretation": (
            f"A-site orientational order S₂ = {s2} indicates {disorder_level}. "
            f"Mean dipole magnitude = {mean_magnitude:.4f} (normalized per site). "
            f"Higher S₂ correlates with reduced recombination and larger quasi-Fermi level splitting."
        ),
    }, next_actions=[
        "If S₂ < 0.3: check for dynamic instability via infer_dynamic_instability_mechanism.",
        "Correlate S₂ with TRPL lifetime and Urbach energy.",
    ])


# =============================================================================
# Tool 6: compute_defect_formation_energy
# =============================================================================

async def compute_defect_formation_energy(
    defect_total_energy: float,
    pristine_total_energy: float,
    chemical_potentials: dict[str, float],
    charge_state: int,
    fermi_level: float,
    correction_energy: float = 0.0,
) -> dict[str, Any]:
    """Compute defect formation energy from DFT total energies.

    Formation energy: ΔH_f(D,q) = [E(D,q) − E(pristine)] − Σ n_i·μ_i
                                  + q·(E_VBM + E_F) + E_corr

    where:
        E(D,q)    = total energy of defect supercell in charge state q
        E(pristine) = total energy of pristine supercell
        n_i       = number of atoms of species i added (n_i > 0) or removed (n_i < 0)
        μ_i       = chemical potential of species i
        q         = charge state of the defect
        E_VBM     = valence band maximum of pristine
        E_F       = Fermi level referenced to VBM
        E_corr     = finite-size electrostatic correction (Freysoldt/Lany-Zunger)

    Args:
        defect_total_energy: Total energy of defect supercell (eV).
        pristine_total_energy: Total energy of pristine supercell (eV).
        chemical_potentials: Dict of {element: μ_i (eV)} for atoms exchanged with reservoir.
        charge_state: Defect charge state q (−2, −1, 0, +1, +2, ...).
        fermi_level: Fermi level E_F relative to VBM (eV).
        correction_energy: Finite-size electrostatic correction E_corr (eV).

    Returns:
        Unified dict with formation energy, defect level type, and interpretation.
    """
    tool_name = "compute_defect_formation_energy"

    if fermi_level < 0:
        return _err(tool_name, "fermi_level must be >= 0 (referenced to VBM)")

    # E_VBM is implicitly 0 in the pristine calculation reference
    e_vbm = 0.0

    # Compute stoichiometric contribution
    # For simplicity, we assume chemical_potentials dict maps element→μ
    # and the keys encode whether atom was removed (Δn < 0) or added (Δn > 0)
    stoich_energy = sum(chemical_potentials.values())

    # Total defect formation energy
    delta_e = defect_total_energy - pristine_total_energy
    formation_energy = delta_e - stoich_energy + charge_state * (e_vbm + fermi_level) + correction_energy
    formation_energy = round(formation_energy, 4)

    # Classify defect level type
    # Deep levels are typically > 0.3 eV from band edges
    band_gap = 1.55  # assumed MAPbI3 band gap (eV) — configurable in production
    if formation_energy < 0:
        defect_level = "spontaneous formation (negative formation energy)"
    elif fermi_level < band_gap / 2:
        if formation_energy < 0.3:
            defect_level = "shallow_acceptor (near VBM)"
        else:
            defect_level = "deep_acceptor (> 0.3 eV above VBM)"
    else:
        if formation_energy < (band_gap - fermi_level + 0.3):
            defect_level = "shallow_donor (near CBM)"
        else:
            defect_level = "deep_donor (> 0.3 eV below CBM)"

    return _ok(tool_name, {
        "defect_formation_energy_eV": formation_energy,
        "delta_e_eV": round(delta_e, 4),
        "stoichiometric_contribution_eV": round(stoich_energy, 4),
        "charge_correction_eV": round(charge_state * (e_vbm + fermi_level), 4),
        "finite_size_correction_eV": round(correction_energy, 4),
        "fermi_level_eV": fermi_level,
        "charge_state": charge_state,
        "defect_level_type": defect_level,
        "explanation": (
            f"Defect formation energy ΔH_f = {formation_energy} eV at E_F = {fermi_level} eV "
            f"(charge state q = {charge_state:+d}). "
            f"Classified as: {defect_level}. "
            f"A formation energy near 0 eV indicates the defect is likely to form under "
            f"the given chemical potential conditions."
        ),
    }, next_actions=[
        "If low formation energy (< 1 eV): this defect likely dominates under operating conditions.",
        "compute_migration_barrier() to check if the defect is mobile.",
        "Cross-reference with deep-level transient spectroscopy (DLTS) or PL quenching data.",
    ])


# =============================================================================
# Tool 7: compute_migration_barrier
# =============================================================================

async def compute_migration_barrier(
    image_energies_eV: list[float],
    migrating_species: str,
) -> dict[str, Any]:
    """Compute ion migration activation energy from NEB image energies.

    The activation energy E_a = max(images) − min(images), i.e. the barrier
    height along the minimum energy path (MEP).

    Args:
        image_energies_eV: Total energies of each NEB image (eV). First = initial
            state, last = final state.
        migrating_species: Chemical identity of the migrating ion (e.g., "I⁻",
            "MA⁺", "V_Pb²⁻").

    Returns:
        Unified dict with activation energy, rate-limiting step, interpretation.
    """
    tool_name = "compute_migration_barrier"

    if not image_energies_eV:
        return _err(tool_name, "image_energies_eV must not be empty")
    if len(image_energies_eV) < 3:
        return _err(tool_name, "At least 3 NEB images required (initial, saddle, final)")

    initial_e = image_energies_eV[0]
    final_e = image_energies_eV[-1]
    max_e = max(image_energies_eV)
    min_e = min(image_energies_eV)

    activation_energy = round(max_e - min(image_energies_eV[0], image_energies_eV[-1]), 4)
    reaction_energy = round(final_e - initial_e, 4)
    saddle_idx = image_energies_eV.index(max_e)
    saddle_position = round(saddle_idx / (len(image_energies_eV) - 1), 3)

    # Interpret
    if activation_energy < 0.2:
        barrier_level = "very low — spontaneous migration at room temperature"
    elif activation_energy < 0.5:
        barrier_level = "low — mobile under mild thermal activation"
    elif activation_energy < 1.0:
        barrier_level = "moderate — thermally activated at operating temperatures (60–85°C)"
    elif activation_energy < 2.0:
        barrier_level = "high — significant migration only above ~400 K"
    else:
        barrier_level = "very high — effectively immobile under normal conditions"

    known_barriers: dict[str, float] = {
        "I-": 0.32, "MA+": 0.58, "FA+": 0.62, "Cs+": 0.75,
        "V_Pb2-": 0.85, "V_I+": 0.28, "Br-": 0.38,
    }
    reference = known_barriers.get(migrating_species)
    ref_note = (
        f" Literature reference for {migrating_species}: ~{reference} eV."
        if reference else ""
    )

    return _ok(tool_name, {
        "migrating_species": migrating_species,
        "activation_energy_eV": activation_energy,
        "reaction_energy_eV": reaction_energy,
        "saddle_point_index": saddle_idx,
        "saddle_position_fraction": saddle_position,
        "n_images": len(image_energies_eV),
        "barrier_level": barrier_level,
        "image_energies_eV": image_energies_eV,
        "rate_limiting_step": f"Saddle at image {saddle_idx}/{len(image_energies_eV) - 1}, "
                              f"E_a = {activation_energy} eV",
        "interpretation": (
            f"{migrating_species} migration barrier = {activation_energy} eV — {barrier_level}.{ref_note}"
        ),
    }, next_actions=[
        f"If E_a < 0.5 eV: {migrating_species} migration likely contributes to J-V hysteresis.",
        "build_ionmonger_input() to simulate drift-diffusion with this mobility.",
        "Compare with experimental EIS activation energy.",
    ])


# =============================================================================
# Tool 8: build_ionmonger_input
# =============================================================================

async def build_ionmonger_input(
    device_stack: list[str],
    defect_density_cm3: float,
    ion_mobility_cm2_Vs: float,
    ion_density_cm3: float,
    layer_parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a complete IonMonger-style drift-diffusion simulator input.

    Args:
        device_stack: Ordered list of layer names from substrate to electrode.
        defect_density_cm3: Bulk defect density in absorber (cm⁻³).
        ion_mobility_cm2_Vs: Ion mobility in absorber (cm²/V·s).
        ion_density_cm3: Mobile ion density in absorber (cm⁻³).
        layer_parameters: Optional per-layer overrides (thickness, doping, mobility, etc.).

    Returns:
        Unified dict with simulator_input, required_parameters, missing_parameters.
    """
    tool_name = "build_ionmonger_input"

    if not device_stack:
        return _err(tool_name, "device_stack must not be empty")

    # Recognize standard stacks
    stack_key = None
    if device_stack == ["FTO", "TiO2", "MAPbI3", "Spiro-OMeTAD", "Au"]:
        stack_key = "n-i-p-classic"
    elif device_stack == ["ITO", "SnO2", "FAPbI3", "Spiro-OMeTAD", "Au"]:
        stack_key = "n-i-p-SnO2"
    elif device_stack == ["ITO", "PTAA", "FAPbI3", "C60", "BCP", "Ag"]:
        stack_key = "p-i-n"

    default_stack = _MOCK_DEVICE_STACKS.get(stack_key) if stack_key else None

    if default_stack is None:
        return _err(
            tool_name,
            f"Unknown device stack: {'/'.join(device_stack)}. "
            f"Known stacks: n-i-p-classic, n-i-p-SnO2, p-i-n"
        )

    layers = default_stack["layers"]
    if layer_parameters:
        for i, layer in enumerate(layers):
            overrides = layer_parameters.get(layer["name"])
            if overrides:
                layer.update(overrides)

    # Build IonMonger input dict
    simulator_input = {
        "mesh": {"n_points": 200, "grading": 1.2},
        "layers": layers,
        "physics": {
            "ion_mobility_cm2_Vs": ion_mobility_cm2_Vs,
            "ion_density_cm3": ion_density_cm3,
            "defect_density_cm3": defect_density_cm3,
            "recombination": "SRH + radiative",
            "temperature_K": 300,
        },
        "scan": {
            "V_start_V": -0.2,
            "V_end_V": 1.2,
            "scan_rate_V_per_s": 0.1,
            "light_intensity_suns": 1.0,
        },
        "output": ["JV", "band_diagram", "ion_distribution", "carrier_density"],
    }

    # Identify missing params
    missing = []
    for layer in layers:
        if layer.get("role") == "absorber" and layer.get("defect_density") is None:
            missing.append(f"absorber_defect_density ({layer['name']})")
        if layer.get("role") in ("ETL", "HTL") and layer.get("electron_mobility") is None and layer.get("hole_mobility") is None:
            missing.append(f"carrier_mobility ({layer['name']})")

    return _ok(tool_name, {
        "simulator_input": simulator_input,
        "stack_name": stack_key or "custom",
        "required_parameters": [
            "ion_mobility_cm2_Vs",
            "ion_density_cm3",
            "defect_density_cm3",
            "layer_thicknesses_nm",
            "layer_doping_cm3",
        ],
        "missing_parameters": missing,
    }, warnings=[
        "IonMonger is NOT executed — this only builds the input deck."
    ] if missing else [
        "IonMonger is NOT executed — this only builds the input deck."
    ], next_actions=[
        "run_ionmonger_simulation_mock(simulator_input)",
        "Check missing_parameters and fill from DFT/experiment data.",
    ])


# =============================================================================
# Tool 9: run_ionmonger_simulation_mock
# =============================================================================

async def run_ionmonger_simulation_mock(
    simulator_input: dict[str, Any],
    mode: str = "JV",
) -> dict[str, Any]:
    """Mock run an IonMonger drift-diffusion simulation.

    Returns deterministic, physically-plausible mock results based on
    the input parameters. Does NOT run the real IonMonger solver.

    Args:
        simulator_input: IonMonger input dict from build_ionmonger_input.
        mode: Simulation mode — "JV", "hysteresis", "impedance", or "transient".

    Returns:
        Unified dict with simulated J-V curve, internal profiles, mock status.
    """
    tool_name = "run_ionmonger_simulation_mock"

    valid_modes = {"JV", "hysteresis", "impedance", "transient"}
    if mode not in valid_modes:
        return _err(tool_name, f"Invalid mode '{mode}'. Must be one of {sorted(valid_modes)}")

    if not simulator_input:
        return _err(tool_name, "simulator_input must not be empty")

    sim_id = f"ionmonger-{uuid.uuid4().hex[:8]}"

    physics = simulator_input.get("physics", {})
    ion_mobility = physics.get("ion_mobility_cm2_Vs", 1e-12)
    ion_density = physics.get("ion_density_cm3", 1e18)

    # Deterministic mock — JV curve is a simple diode equation with hysteresis
    scan = simulator_input.get("scan", {})
    v_start = scan.get("V_start_V", -0.2)
    v_end = scan.get("V_end_V", 1.2)
    scan_rate = scan.get("scan_rate_V_per_s", 0.1)
    n_points = 71
    voltage_V = [round(v_start + i * (v_end - v_start) / (n_points - 1), 3) for i in range(n_points)]

    # Mock JV: diode + ion-induced hysteresis shift
    # hysteresis magnitude scales with ion_mobility / scan_rate
    hi_factor = min(25.0, math.log10(max(ion_mobility / scan_rate, 1e-14)) + 14)
    hi_percent = round(hi_factor * 1.2, 2)

    j0 = 1e-10
    vt = 0.02585  # kT at 300K

    def diode_j(v: float, shift: float) -> float:
        j_photo = 24.5
        j_dark = j0 * (math.exp((v + shift) / vt) - 1)
        # Shunt
        j_shunt = (v + shift) / 5000
        return round(-j_photo + j_dark + j_shunt, 4)

    shift_fwd = 0.0
    shift_rev = hi_percent / 100 * vt * 3

    current_fwd = [diode_j(v, shift_fwd) for v in voltage_V]
    current_rev = [diode_j(v, shift_rev) for v in reversed(voltage_V)]

    # Extract metrics from forward scan
    jsc = abs(min(current_fwd, key=abs))
    voc_idx = next(i for i, j in enumerate(current_fwd) if j > 0)
    voc = voltage_V[voc_idx]

    # Maximum power point (approx)
    power = [current_fwd[i] * voltage_V[i] for i in range(len(voltage_V))]
    mpp_idx = power.index(min(power))
    ff = abs(power[mpp_idx]) / (jsc * voc) * 100 if jsc > 0 and voc > 0 else 0
    pce = jsc * voc * ff / 100

    result_data: dict[str, Any] = {
        "simulation_id": sim_id,
        "mode": mode,
        "voltage_V": voltage_V,
        "current_density_fwd_mA_cm2": current_fwd,
        "current_density_rev_mA_cm2": current_rev,
        "pce_fwd_percent": round(pce, 2),
        "hysteresis_index_percent": hi_percent,
        "scan_rate_V_per_s": scan_rate,
        "internal_potential_profile": {
            "Vbi_V": round(1.05 + 0.02 * math.log10(max(ion_density / 1e15, 1)), 3),
            "depletion_width_nm": round(120 - 5 * math.log10(max(ion_density / 1e15, 1)), 1),
            "field_at_etl_interface_V_per_cm": 2.5e4,
        },
        "ion_distribution_profile": {
            "peak_position_nm": 30.0,
            "ion_density_peak_cm3": ion_density * 5,
            "width_nm": 25.0,
        },
        "status": "mock_only",
    }

    if mode == "hysteresis":
        result_data["hysteresis_vs_scan_rate"] = _MOCK_IONMONGER_RESULTS["hysteresis"]

    return _ok(tool_name, result_data, warnings=[
        "IonMonger simulation is MOCKED — output is physically plausible but not from real solver.",
        "For real IonMonger runs, use IonMongerAdapter in adapters/mechanism_adapters.py.",
    ], next_actions=[
        "parse_hysteresis_curve(forward_metrics, reverse_metrics)",
        "Compare with experimental J-V data.",
    ])


# =============================================================================
# Tool 10: parse_hysteresis_curve
# =============================================================================

async def parse_hysteresis_curve(
    forward_metrics: dict[str, float],
    reverse_metrics: dict[str, float],
) -> dict[str, Any]:
    """Compare forward/reverse J-V metrics and compute hysteresis index.

    Hysteresis index HI = |PCE_rev − PCE_fwd| / max(PCE_rev, PCE_fwd) × 100%.

    Args:
        forward_metrics: Dict with pce, jsc, voc, ff for forward scan.
        reverse_metrics: Dict with pce, jsc, voc, ff for reverse scan.

    Returns:
        Unified dict with hysteresis_index, severity, possible_mechanisms.
    """
    tool_name = "parse_hysteresis_curve"

    required = {"pce", "jsc", "voc", "ff"}
    for metrics, label in [(forward_metrics, "forward"), (reverse_metrics, "reverse")]:
        missing = required - set(metrics.keys())
        if missing:
            return _err(tool_name, f"{label}_metrics missing keys: {missing}")

    pce_fwd = forward_metrics["pce"]
    pce_rev = reverse_metrics["pce"]
    max_pce = max(pce_fwd, pce_rev)

    if max_pce <= 0:
        return _err(tool_name, "Both PCE values are zero or negative")

    hi = round(abs(pce_rev - pce_fwd) / max_pce * 100, 2)

    if hi < 2:
        severity = "negligible"
        mechanisms = ["Interface quality is good", "Low ion migration", "Balanced charge extraction"]
    elif hi < 5:
        severity = "mild"
        mechanisms = ["Moderate ion migration (likely I⁻)", "Slight interfacial capacitance",
                      "Minor ETL/perovskite band misalignment"]
    elif hi < 15:
        severity = "significant"
        mechanisms = ["Substantial ion migration (I⁻/MA⁺)", "ETL/perovskite interface defects",
                      "Slow ion redistribution during scan", "Unbalanced carrier mobility"]
    else:
        severity = "severe"
        mechanisms = ["Rapid ion migration dominates", "High interfacial trap density",
                      "Strong band misalignment", "Ferroelectric-like polarization effects",
                      "Poor contact selectivity"]

    return _ok(tool_name, {
        "hysteresis_index_percent": hi,
        "severity": severity,
        "pce_fwd_percent": pce_fwd,
        "pce_rev_percent": pce_rev,
        "delta_pce_percent": round(abs(pce_rev - pce_fwd), 2),
        "jsc_ratio": round(forward_metrics["jsc"] / max(reverse_metrics["jsc"], 1e-9), 3),
        "voc_ratio": round(forward_metrics["voc"] / max(reverse_metrics["voc"], 1e-9), 3),
        "possible_mechanisms": mechanisms,
    }, next_actions=[
        "If severity >= 'significant': run IonMonger hysteresis mode to identify dominant ion species.",
        "build_mechanism_evidence_table() to link hysteresis to DFT/EIS/TRPL evidence.",
        "Check VOC ratio — if < 0.95, interface recombination likely involved.",
    ])


# =============================================================================
# Tool 11: compute_band_alignment
# =============================================================================

async def compute_band_alignment(
    perovskite_vbm: float,
    perovskite_cbm: float,
    contact_work_function: float,
    contact_type: str = "ETL",
) -> dict[str, Any]:
    """Compute band offsets at perovskite / transport layer interfaces.

    For ETL: favorable when perovskite_CBM > ETL_CBM (or work_function_n).
    For HTL: favorable when perovskite_VBM < HTL_HOMO (or work_function_p).

    All energies in eV, referenced to vacuum level (negative values).

    Args:
        perovskite_vbm: VBM of perovskite (eV vs vacuum, e.g., −5.43).
        perovskite_cbm: CBM of perovskite (eV vs vacuum, e.g., −3.88).
        contact_work_function: Work function / CBM / HOMO of contact layer.
        contact_type: "ETL" or "HTL".

    Returns:
        Unified dict with band offsets, favorable flag, interpretation.
    """
    tool_name = "compute_band_alignment"

    if contact_type not in ("ETL", "HTL"):
        return _err(tool_name, "contact_type must be 'ETL' or 'HTL'")

    if perovskite_cbm <= perovskite_vbm:
        return _err(tool_name, f"Invalid band edges: CBM ({perovskite_cbm}) must be > VBM ({perovskite_vbm})")

    band_gap = round(perovskite_cbm - perovskite_vbm, 3)

    if contact_type == "ETL":
        # ETL: electron extraction — CBM alignment
        cbm_offset = round(perovskite_cbm - contact_work_function, 3)
        vbm_offset = round(perovskite_vbm - contact_work_function, 3)
        favorable = cbm_offset >= -0.1  # small positive or near-zero offset
        interpretation = (
            f"ETL CBM offset = {cbm_offset} eV (perovskite CBM {perovskite_cbm} − ETL {contact_work_function}). "
            f"{'Favorable' if favorable else 'Unfavorable'} for electron extraction. "
            f"Larger positive offset (> 0.3 eV) increases driving force but also ΔG for recombination. "
            f"VBM offset = {vbm_offset} eV provides hole blocking."
        )
    else:
        # HTL: hole extraction — VBM alignment
        vbm_offset = round(contact_work_function - perovskite_vbm, 3)
        cbm_offset = round(contact_work_function - perovskite_cbm, 3)
        favorable = vbm_offset >= -0.1
        interpretation = (
            f"HTL VBM offset = {vbm_offset} eV (HTL {contact_work_function} − perovskite VBM {perovskite_vbm}). "
            f"{'Favorable' if favorable else 'Unfavorable'} for hole extraction. "
            f"CBM offset = {cbm_offset} eV provides electron blocking."
        )

    return _ok(tool_name, {
        "band_gap_eV": band_gap,
        "contact_type": contact_type,
        "band_offsets_eV": {
            "cbm_offset" if contact_type == "ETL" else "vbm_offset":
                cbm_offset if contact_type == "ETL" else vbm_offset,
            "electron_blocking_eV": vbm_offset if contact_type == "ETL" else cbm_offset,
        },
        "favorable": favorable,
        "interpretation": interpretation,
    }, next_actions=[
        "If not favorable: consider alternative contact material or interface dipole engineering.",
        "infer_interface_recombination_mechanism() to combine with TRPL/EIS/JV evidence.",
    ])


# =============================================================================
# Tool 12: infer_interface_recombination_mechanism
# =============================================================================

async def infer_interface_recombination_mechanism(
    band_alignment: dict[str, Any] | None = None,
    trpl_results: dict[str, Any] | None = None,
    eis_results: dict[str, Any] | None = None,
    jv_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Infer the dominant interface recombination mechanism from multiple evidence sources.

    Combines band alignment, TRPL lifetime, EIS recombination resistance,
    and J-V hysteresis data using a rule-based inference engine.

    Args:
        band_alignment: Output from compute_band_alignment (or None).
        trpl_results: PL lifetime data dict with keys like tau1_ns, tau2_ns (or None).
        eis_results: EIS analysis dict with recombination_resistance_ohm (or None).
        jv_results: JV metrics with voc_v, ideality_factor (or None).

    Returns:
        Unified dict with proposed_mechanism, evidence_chain, missing_evidence, confidence.
    """
    tool_name = "infer_interface_recombination_mechanism"

    evidence_chain: list[dict[str, Any]] = []
    scores: dict[str, float] = {
        "srh_interface": 0.0,
        "band_misalignment": 0.0,
        "surface_dipole": 0.0,
        "ion_accumulation": 0.0,
        "pin_holes": 0.0,
    }

    # --- band alignment evidence ---
    if band_alignment:
        evidence_chain.append({"source": "DFT band alignment", "data": band_alignment})
        if not band_alignment.get("favorable", True):
            scores["band_misalignment"] += 0.6
        cbm_offset = band_alignment.get("band_offsets_eV", {}).get("cbm_offset", 0)
        if abs(cbm_offset) < 0.05:
            scores["srh_interface"] += 0.3  # near-zero offset → SRH
        if cbm_offset > 0.3:
            scores["srh_interface"] += 0.2  # large offset → hot carriers/interface SRH

    # --- TRPL evidence ---
    if trpl_results:
        evidence_chain.append({"source": "TRPL", "data": trpl_results})
        tau_fast = trpl_results.get("tau1_ns", 100)
        tau_slow = trpl_results.get("tau2_ns", 100)
        if tau_fast < 20:
            scores["srh_interface"] += 0.4
            scores["surface_dipole"] += 0.2
        if tau_fast > 50:
            scores["srh_interface"] -= 0.2
        ratio = tau_slow / max(tau_fast, 1e-9)
        if ratio > 5:
            scores["pin_holes"] += 0.15  # large τ₂/τ₁ ratio

    # --- EIS evidence ---
    if eis_results:
        evidence_chain.append({"source": "EIS", "data": eis_results})
        r_rec = eis_results.get("recombination_resistance_ohm", 1e6)
        if r_rec < 100:
            scores["srh_interface"] += 0.3
            scores["surface_dipole"] += 0.2
        if r_rec > 1000:
            scores["srh_interface"] -= 0.15
            scores["ion_accumulation"] += 0.2  # high R_rec → ions dominate?

    # --- JV evidence ---
    if jv_results:
        evidence_chain.append({"source": "JV", "data": jv_results})
        voc = jv_results.get("voc_v", 1.1)
        ideality = jv_results.get("ideality_factor", 1.5)
        if ideality > 2.0:
            scores["srh_interface"] += 0.3
            scores["band_misalignment"] += 0.15
        if voc < 1.0:
            scores["srh_interface"] += 0.2
            scores["band_misalignment"] += 0.2

    # --- Determine dominant mechanism ---
    if not evidence_chain:
        return _err(tool_name, "At least one evidence source must be provided")

    dominant = max(scores, key=scores.get)
    max_score = scores[dominant]

    mechanism_map = {
        "srh_interface": "SRH trap-assisted recombination at interface — "
                         "mid-gap states from undercoordinated Pb/I or dangling bonds",
        "band_misalignment": "Band misalignment causing extraction barrier — "
                             "accumulated carriers recombine at interface",
        "surface_dipole": "Surface dipole / band bending induced by ion redistribution "
                          "or molecular orientation at interface",
        "ion_accumulation": "Mobile ion accumulation at interface — "
                            "screening of built-in field causes recombination zone shift",
        "pin_holes": "Pin-hole / incomplete coverage — direct contact between "
                     "transport layers causing shunt recombination",
    }

    # Compute confidence
    n_sources = len(evidence_chain)
    if n_sources >= 3 and max_score > 0.5:
        confidence = "high"
    elif n_sources >= 2 and max_score > 0.3:
        confidence = "moderate"
    elif max_score > 0.1:
        confidence = "low"
    else:
        confidence = "speculative — insufficient evidence"

    missing = []
    if not band_alignment:
        missing.append("DFT band alignment (compute_band_alignment)")
    if not trpl_results:
        missing.append("TRPL lifetime data (fast/slow components)")
    if not eis_results:
        missing.append("EIS recombination resistance (fit_eis_equivalent_circuit)")
    if not jv_results:
        missing.append("J-V metrics with ideality factor")

    return _ok(tool_name, {
        "proposed_mechanism": mechanism_map[dominant],
        "mechanism_type": dominant,
        "confidence": confidence,
        "mechanism_scores": {k: round(v, 2) for k, v in scores.items()},
        "evidence_chain": evidence_chain,
        "missing_evidence": missing,
        "interpretation": (
            f"Inferred mechanism: {mechanism_map[dominant]} "
            f"(confidence: {confidence}, score: {max_score:.2f}). "
            f"Evidence from {n_sources} source(s). "
            f"Missing: {', '.join(missing) if missing else 'none'}."
        ),
    }, next_actions=[
        f"If confidence < 'moderate': collect missing evidence ({', '.join(missing[:2])}...).",
        "build_mechanism_evidence_table() to document the inference chain for publication.",
    ])


# =============================================================================
# Tool 13: infer_dynamic_instability_mechanism
# =============================================================================

async def infer_dynamic_instability_mechanism(
    pdyna_descriptors: dict[str, Any],
    migration_barrier_eV: float | None = None,
    temperature_K: float = 300.0,
) -> dict[str, Any]:
    """Infer the dynamic instability mechanism from PDynA and migration data.

    Combines octahedral tilting, A-site orientational disorder, and ion migration
    barrier to assess instability risk at a given temperature.

    Args:
        pdyna_descriptors: Output dict from analyze_pdyna_descriptors_mock.
        migration_barrier_eV: Ion migration activation energy (eV) or None.
        temperature_K: Operating temperature in Kelvin.

    Returns:
        Unified dict with instability_risk, proposed_mechanism, evidence_chain.
    """
    tool_name = "infer_dynamic_instability_mechanism"

    required_pdyna = {"octahedral_tilting", "a_site_orientation"}
    missing = required_pdyna - set(pdyna_descriptors.keys())
    if missing:
        return _err(tool_name, f"pdyna_descriptors missing keys: {missing}")

    evidence_chain: list[dict[str, Any]] = [{"source": "PDynA", "data": pdyna_descriptors}]
    risk_factors: list[str] = []
    risk_score = 0.0

    # --- Octahedral tilting ---
    tilting = pdyna_descriptors["octahedral_tilting"]
    mean_tilt = tilting.get("mean_tilt_angle_deg", 0)
    if mean_tilt > 15:
        risk_score += 0.4
        risk_factors.append(f"High octahedral tilt ({mean_tilt}°) suggesting imminent phase transition")
    elif mean_tilt > 10:
        risk_score += 0.2
        risk_factors.append(f"Moderate octahedral tilt ({mean_tilt}°) → dynamic disorder present")

    # --- A-site orientation ---
    orientation = pdyna_descriptors["a_site_orientation"]
    s2 = orientation.get("orientation_order_parameter_S2", 0.5)
    relax_time = orientation.get("relaxation_time_ps", 3.0)
    if s2 < 0.3:
        risk_score += 0.3
        risk_factors.append(f"Low orientational order S₂={s2} — rotational fluidity")
    elif s2 < 0.5:
        risk_score += 0.15
        risk_factors.append(f"Partial orientational disorder S₂={s2}")

    if relax_time < 2.0:
        risk_score += 0.1
        risk_factors.append(f"Fast reorientation (τ={relax_time} ps) enables dynamic disorder")

    # --- Ion migration ---
    if migration_barrier_eV is not None:
        evidence_chain.append({"source": "DFT NEB", "data": {"barrier_eV": migration_barrier_eV}})
        if migration_barrier_eV < 0.3:
            risk_score += 0.3
            risk_factors.append(f"Very low migration barrier ({migration_barrier_eV} eV) → mobile ions at RT")
        elif migration_barrier_eV < 0.5:
            kbT = temperature_K * 8.617e-5  # eV/K
            if kbT > migration_barrier_eV / 10:
                risk_score += 0.15
                risk_factors.append(
                    f"Thermal energy ({kbT:.3f} eV at {temperature_K}K) "
                    f"approaches migration barrier ({migration_barrier_eV} eV)"
                )

    if risk_score == 0:
        risk = "low — structure is dynamically stable"
        mechanism = "Stable perovskite with well-ordered octahedra and oriented A-site cations"
    elif risk_score < 0.3:
        risk = "moderate — mild dynamic instability detected"
        mechanism = "Weak dynamic disorder: minor octahedral tilting or slow A-site reorientation"
    elif risk_score < 0.6:
        risk = "high — significant dynamic instability"
        mechanism = (
            "Combined octahedral tilting + A-site disorder + ion migration: "
            "likely to cause local polarization fluctuations, phase segregation "
            "under illumination, and enhanced non-radiative recombination"
        )
    else:
        risk = "critical — multiple instability drivers present"
        mechanism = (
            "Severe structural dynamics: rapid A-site tumbling, strong octahedral "
            "distortion, and fast ion migration together constitute a triple threat. "
            "Expect phase degradation within hours at operating temperature."
        )

    return _ok(tool_name, {
        "instability_risk": risk,
        "risk_score": round(risk_score, 2),
        "risk_factors": risk_factors,
        "temperature_K": temperature_K,
        "proposed_mechanism": mechanism,
        "evidence_chain": evidence_chain,
        "missing_evidence": (
            ["Ion migration barrier (compute_migration_barrier)"]
            if migration_barrier_eV is None else []
        ),
    }, next_actions=[
        "Mitigation strategies: A-site alloying, 2D capping, additive engineering.",
        "build_mechanism_evidence_table() to document instability for publication.",
    ])


# =============================================================================
# Tool 14: build_mechanism_evidence_table
# =============================================================================

async def build_mechanism_evidence_table(
    claims: list[dict[str, Any]],
    evidence_sources: list[dict[str, Any]],
) -> dict[str, Any]:
    """Aggregate DFT, MD, device simulation, and characterization results
    into a publication-ready evidence table.

    Args:
        claims: List of claim dicts, each with at least a "statement" key.
            Optional keys: "required_evidence_level", "supporting_tools".
        evidence_sources: List of evidence source dicts with keys:
            "source_name", "data", "reliability" (high/medium/low).

    Returns:
        Unified dict with evidence_table, unsupported_claims, overclaiming_risk.
    """
    tool_name = "build_mechanism_evidence_table"

    if not claims:
        return _err(tool_name, "claims must not be empty")
    if not evidence_sources:
        return _ok(tool_name, {
            "evidence_table": [],
            "unsupported_claims": [c.get("statement", str(c)) for c in claims],
            "overclaiming_risk": "high — no evidence provided",
            "note": "Add evidence_sources to support claims",
        })

    table: list[dict[str, Any]] = []
    unsupported: list[str] = []

    reliability_weight = {"high": 3, "medium": 2, "low": 1}

    for claim_dict in claims:
        statement = claim_dict.get("claim", claim_dict.get("statement", str(claim_dict)))
        required_level = claim_dict.get("required_evidence_level", 1)

        # Find evidence supporting this claim
        matched: list[dict[str, Any]] = []
        total_weight = 0

        for src in evidence_sources:
            src_data = src.get("data", {})
            src_name = src.get("source_name", src.get("source", "unknown"))
            reliability = src.get("reliability", "medium")

            # Simple keyword-based matching (production would use semantic matching)
            relevance = _compute_relevance(statement, src_data, src_name)
            if relevance > 0:
                weight = reliability_weight.get(reliability, 2) * relevance
                total_weight += weight
                matched.append({
                    "source": src_name,
                    "reliability": reliability,
                    "finding": _summarize_finding(src_name, src_data),
                    "relevance": round(relevance, 2),
                })

        if total_weight >= required_level:
            table.append({
                "claim": statement,
                "evidence": matched,
                "total_evidence_weight": round(total_weight, 2),
                "status": "supported",
            })
        else:
            table.append({
                "claim": statement,
                "evidence": matched,
                "total_evidence_weight": round(total_weight, 2),
                "status": "unsupported" if total_weight == 0 else "partially_supported",
            })
            if total_weight == 0:
                unsupported.append(statement)

    # Assess overclaiming risk
    total_claims = len(claims)
    supported = sum(1 for row in table if row["status"] == "supported")
    partial = sum(1 for row in table if row["status"] == "partially_supported")

    if supported / max(total_claims, 1) > 0.8:
        overclaiming = "low — most claims well-supported"
    elif supported / max(total_claims, 1) > 0.5:
        overclaiming = "moderate — several claims need more evidence"
    else:
        overclaiming = "high — majority of claims lack evidence support"

    return _ok(tool_name, {
        "evidence_table": table,
        "unsupported_claims": unsupported,
        "overclaiming_risk": overclaiming,
        "statistics": {
            "total_claims": total_claims,
            "supported": supported,
            "partially_supported": partial,
            "unsupported": len(unsupported),
        },
    }, next_actions=[
        f"Address {len(unsupported)} unsupported claims with additional experiments/calculations.",
        "Generate methods/results section text with generate_methods_section MCP tool.",
    ])


# =============================================================================
# Helper: keyword-based evidence matching
# =============================================================================

def _compute_relevance(statement: str, data: dict[str, Any], source_name: str) -> float:
    """Compute a simple keyword relevance score between a claim statement
    and an evidence source's data + source name.

    In production, this would use embedding similarity or a domain-specific
    ontology match. The mock version uses simple keyword overlap.
    """
    statement_lower = statement.lower()
    data_str = str(data).lower()
    combined_text = f"{source_name.lower()} {data_str}"

    keywords_map = {
        "hysteresis": ["ion", "migration", "mobility", "j-v", "hysteresis", "ionmonger"],
        "recombination": ["interface", "srh", "trpl", "lifetime", "eis", "recombination"],
        "stability": ["degradation", "phase", "instability", "tilting", "pdyna", "orientation"],
        "tilting": ["octahedr", "tilt", "pdyna", "glazer", "distortion"],
        "migration": ["neb", "barrier", "migration", "ion"],
        "band": ["alignment", "offset", "vbm", "cbm", "work_function"],
    }

    score = 0.0
    for concept, kw_list in keywords_map.items():
        if concept in statement_lower:
            hits = sum(1 for kw in kw_list if kw in combined_text)
            score += hits / len(kw_list)

    return min(score, 1.0)


def _summarize_finding(source_name: str, data: dict[str, Any]) -> str:
    """Extract a one-line summary from evidence source data."""
    if source_name == "DFT NEB":
        return f"Migration barrier: {data.get('activation_energy_eV', 'N/A')} eV"
    if source_name == "IonMonger sim":
        return f"HI={data.get('hysteresis_index_percent', 'N/A')}%"
    if source_name == "TRPL":
        return f"τ₁={data.get('tau1_ns', 'N/A')} ns, τ₂={data.get('tau2_ns', 'N/A')} ns"
    if source_name == "EIS":
        return f"R_rec={data.get('recombination_resistance_ohm', 'N/A')} Ω"
    if source_name == "DFT band alignment":
        return f"Favorable={data.get('favorable', 'N/A')}"
    if source_name == "PDynA":
        return f"Mean tilt={data.get('octahedral_tilting', {}).get('mean_tilt_angle_deg', 'N/A')}°"
    if source_name == "JV":
        return f"PCE={data.get('pce_fwd_percent', 'N/A')}%"
    return str(data.get(list(data.keys())[0], "N/A")) if data else "N/A"
