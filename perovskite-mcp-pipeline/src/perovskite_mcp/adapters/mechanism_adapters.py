"""
Mechanism Analysis — External Tool Adapters
============================================
Reserved interfaces for real external scientific software.
These adapters are stubs in Phase 1 — they define the contract but do NOT
call real executables, submit HPC jobs, or depend on proprietary software.

Each adapter follows the same pattern:
  1. __init__ checks if the external tool is available (import, path, license).
  2. A status property reports availability.
  3. Methods raise NotImplementedError with guidance on what to install/configure.

When the infrastructure layer (HPC access, VASP/QE/MACE installation) is ready,
replace each stub with the real implementation.
"""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


# =============================================================================
# Base adapter
# =============================================================================

class BaseAdapter:
    """Common interface for all external tool adapters."""

    tool_name: str = "base"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self) -> None:
        self._available: Optional[bool] = None

    @property
    def is_available(self) -> bool:
        """Check if the external tool is installed and configured."""
        if self._available is None:
            self._available = self._check_availability()
        return self._available

    def _check_availability(self) -> bool:
        """Probe for executables and environment variables."""
        for exe in self.required_executables:
            if shutil.which(exe) is None:
                logger.debug("%s: executable '%s' not found in PATH", self.tool_name, exe)
                return False
        for var in self.required_env_vars:
            if var not in os.environ:
                logger.debug("%s: env var '%s' not set", self.tool_name, var)
                return False
        return True

    def _require(self) -> None:
        """Raise if the tool is not available, with helpful install guidance."""
        if not self.is_available:
            raise NotImplementedError(
                f"{self.tool_name} is not available. "
                f"Required executables: {self.required_executables}. "
                f"Required env vars: {self.required_env_vars}. "
                f"See adapters/mechanism_adapters.py for setup instructions."
            )


# =============================================================================
# 1. MACEAdapter — MLFF Molecular Dynamics
# =============================================================================

class MACEAdapter(BaseAdapter):
    """Adapter for MACE / MACE-MP0 machine-learned force field MD.

    MACE (Multi Atomic Cluster Expansion) provides pre-trained universal
    MLFFs (MACE-MP0) for molecular dynamics of arbitrary materials.

    Setup (for Phase 2+):
        1. pip install mace-torch
        2. Download MACE-MP0 model: mace-mp0.model
        3. Ensure ASE is installed: pip install ase
        4. Set MACE_MODEL_PATH env var or pass model_path to constructor.

    Usage:
        adapter = MACEAdapter(model_path="/path/to/mace-mp0.model")
        if adapter.is_available:
            trajectory = adapter.run_md(structure, temperature=300, steps=10000)
    """

    tool_name = "MACE"
    required_executables: list[str] = []
    required_env_vars: list[str] = ["MACE_MODEL_PATH"]

    def __init__(self, model_path: str | None = None) -> None:
        super().__init__()
        self.model_path = model_path or os.environ.get("MACE_MODEL_PATH", "")
        self._model_loaded = False

    def load_model(self) -> Any:
        """Load the MACE model. Stub — raises NotImplementedError."""
        self._require()
        raise NotImplementedError(
            "MACE model loading not yet implemented. "
            "Install mace-torch and provide a model file at: " +
            (self.model_path or "$MACE_MODEL_PATH")
        )

    def run_md(
        self,
        structure: Any,
        temperature_K: float = 300.0,
        time_ps: float = 10.0,
        timestep_fs: float = 1.0,
    ) -> Any:
        """Run MACE-MP0 molecular dynamics. Stub — raises NotImplementedError."""
        self._require()
        raise NotImplementedError(
            "MACE MD simulation not yet implemented. "
            "Use run_mace_md_mock() for mock simulation."
        )


# =============================================================================
# 2. PDynAAdapter — Perovskite Dynamics Analyzer
# =============================================================================

class PDynAAdapter(BaseAdapter):
    """Adapter for PDynA structural dynamics descriptor computation.

    PDynA analyzes MD trajectories to extract octahedral tilting,
    A-site orientation, local lattice parameters, and spatial correlations.

    Setup (for Phase 2+):
        1. Clone PDynA: git clone https://github.com/PDynA/PDynA.git
        2. pip install -e PDynA/
        3. Requires ASE, numpy, scipy.

    Usage:
        adapter = PDynAAdapter()
        descriptors = adapter.analyze(trajectory_file="traj.extxyz")
    """

    tool_name = "PDynA"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self, pdyna_path: str | None = None) -> None:
        super().__init__()
        self.pdyna_path = pdyna_path or os.environ.get("PDYNA_PATH", "")

    def analyze(
        self,
        trajectory_file: str,
        perovskite_type: str = "ABX3",
    ) -> dict[str, Any]:
        """Run PDynA analysis on a trajectory. Stub — raises NotImplementedError."""
        self._require()
        raise NotImplementedError(
            "PDynA analysis not yet implemented. "
            "Use analyze_pdyna_descriptors_mock() for mock analysis. "
            "Set PDYNA_PATH env var to the PDynA installation directory."
        )


# =============================================================================
# 3. AiiDAAdapter — Workflow Manager
# =============================================================================

class AiiDAAdapter(BaseAdapter):
    """Adapter for AiiDA computational workflow management.

    AiiDA provides provenance tracking and reproducibility for DFT workflows.

    Setup (for Phase 2+):
        1. pip install aiida-core
        2. verdi setup  (interactive, creates profile)
        3. verdi daemon start
        4. Configure computer + code nodes for VASP/QE.

    Usage:
        adapter = AiiDAAdapter(profile="perovskite")
        node = adapter.submit_calculation(code="vasp@hpc", structure=...)
    """

    tool_name = "AiiDA"
    required_executables: list[str] = ["verdi"]
    required_env_vars: list[str] = []

    def __init__(self, profile: str = "default") -> None:
        super().__init__()
        self.profile = profile

    def submit_calculation(
        self,
        code: str,
        structure: Any,
        parameters: dict[str, Any] | None = None,
    ) -> Any:
        """Submit a DFT calculation via AiiDA. Stub."""
        self._require()
        raise NotImplementedError(
            f"AiiDA submission not yet implemented. "
            f"Profile: {self.profile}, Code: {code}. "
            f"Run 'verdi setup' and 'verdi daemon start' first."
        )

    def query_node(self, pk: int) -> dict[str, Any]:
        """Query an AiiDA node. Stub."""
        self._require()
        raise NotImplementedError(f"AiiDA query not yet implemented. Node pk={pk}.")


# =============================================================================
# 4. IonMongerAdapter — Drift-Diffusion Solver
# =============================================================================

class IonMongerAdapter(BaseAdapter):
    """Adapter for IonMonger drift-diffusion solver.

    IonMonger is a MATLAB-based solver for coupled ion-electron
    drift-diffusion in perovskite solar cells.

    Setup (for Phase 2+):
        1. Install MATLAB (R2020a+) with PDE Toolbox.
        2. Clone IonMonger from GitHub.
        3. Set IONMONGER_PATH env var.
        4. Set MATLAB_PATH env var.

    Alternative: Use gpvdm (Python-based) via GpvdmAdapter.

    Usage:
        adapter = IonMongerAdapter()
        result = adapter.solve(params, mode="JV")
    """

    tool_name = "IonMonger"
    required_executables: list[str] = ["matlab"]
    required_env_vars: list[str] = ["IONMONGER_PATH"]

    def __init__(self, ionmonger_path: str | None = None) -> None:
        super().__init__()
        self.ionmonger_path = ionmonger_path or os.environ.get("IONMONGER_PATH", "")

    def solve(
        self,
        params: dict[str, Any],
        mode: str = "JV",
    ) -> dict[str, Any]:
        """Run IonMonger simulation. Stub — raises NotImplementedError."""
        self._require()
        raise NotImplementedError(
            "IonMonger simulation not yet implemented. "
            f"Set IONMONGER_PATH and ensure MATLAB is on PATH. "
            f"Use run_ionmonger_simulation_mock() for mock simulation."
        )


# =============================================================================
# 5. GpvdmAdapter — General-purpose Photovoltaic Device Model
# =============================================================================

class GpvdmAdapter(BaseAdapter):
    """Adapter for gpvdm drift-diffusion simulator.

    gpvdm is an open-source (Python/C) alternative to IonMonger for
    simulating perovskite and organic solar cells.

    Setup (for Phase 2+):
        1. git clone https://github.com/roderickmackenzie/gpvdm
        2. cd gpvdm && make
        3. Set GPVDM_PATH env var.

    Usage:
        adapter = GpvdmAdapter()
        result = adapter.simulate(input_deck)
    """

    tool_name = "gpvdm"
    required_executables: list[str] = ["gpvdm"]
    required_env_vars: list[str] = []

    def __init__(self, gpvdm_path: str | None = None) -> None:
        super().__init__()
        self.gpvdm_path = gpvdm_path or os.environ.get("GPVDM_PATH", "")

    def simulate(self, input_deck: dict[str, Any]) -> dict[str, Any]:
        """Run gpvdm simulation. Stub."""
        self._require()
        raise NotImplementedError(
            "gpvdm simulation not yet implemented. "
            "Install gpvdm and set GPVDM_PATH."
        )


# =============================================================================
# 6. VASPParserAdapter — VASP Output Parser
# =============================================================================

class VASPParserAdapter(BaseAdapter):
    """Adapter for VASP output parsing (delegates to parsers/vasp/).

    This adapter wraps the standardized VASP parsers from the parser layer
    (see docs/parser-standardization-layer-design.md) for use within
    mechanism inference tools.

    Setup (for Phase 2+):
        1. Install pymatgen: pip install pymatgen
        2. Parsers in parsers/vasp/ handle OUTCAR, vasprun.xml, EIGENVAL, DOSCAR.

    Usage:
        adapter = VASPParserAdapter()
        scf = adapter.parse_scf(calc_dir="/path/to/vasp/calc")
        band = adapter.parse_band_structure(calc_dir="/path/to/vasp/calc")
    """

    tool_name = "VASP"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self, calc_dir: str | Path | None = None) -> None:
        super().__init__()
        self.calc_dir = Path(calc_dir) if calc_dir else None

    def parse_scf(self, calc_dir: str | Path | None = None) -> dict[str, Any]:
        """Parse VASP SCF output → ScfResult. Stub."""
        _dir = Path(calc_dir) if calc_dir else self.calc_dir
        if _dir is None:
            raise ValueError("calc_dir must be provided")
        raise NotImplementedError(
            f"VASP SCF parser not yet implemented. "
            f"Calc dir: {_dir}. See parsers/vasp/ design doc."
        )

    def parse_band_structure(self, calc_dir: str | Path | None = None) -> dict[str, Any]:
        """Parse VASP band structure → BandStructure. Stub."""
        _dir = Path(calc_dir) if calc_dir else self.calc_dir
        if _dir is None:
            raise ValueError("calc_dir must be provided")
        raise NotImplementedError(
            f"VASP band structure parser not yet implemented. "
            f"Calc dir: {_dir}."
        )

    def parse_defect(self, calc_dir: str | Path | None = None) -> dict[str, Any]:
        """Parse VASP defect calculation → DefectResult. Stub."""
        _dir = Path(calc_dir) if calc_dir else self.calc_dir
        if _dir is None:
            raise ValueError("calc_dir must be provided")
        raise NotImplementedError(
            f"VASP defect parser not yet implemented. "
            f"Calc dir: {_dir}."
        )


# =============================================================================
# 7. QuantumEspressoParserAdapter — QE Output Parser
# =============================================================================

class QuantumEspressoParserAdapter(BaseAdapter):
    """Adapter for Quantum ESPRESSO output parsing.

    Setup (for Phase 2+):
        1. Install pymatgen or ASE: pip install pymatgen ase
        2. Parsers in parsers/qe/ handle pwscf.out, bands.dat, data-file.xml.

    Usage:
        adapter = QuantumEspressoParserAdapter()
        scf = adapter.parse_scf(calc_dir="/path/to/qe/calc")
    """

    tool_name = "QuantumESPRESSO"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self, calc_dir: str | Path | None = None) -> None:
        super().__init__()
        self.calc_dir = Path(calc_dir) if calc_dir else None

    def parse_scf(self, calc_dir: str | Path | None = None) -> dict[str, Any]:
        """Parse QE SCF output → ScfResult. Stub."""
        _dir = Path(calc_dir) if calc_dir else self.calc_dir
        if _dir is None:
            raise ValueError("calc_dir must be provided")
        raise NotImplementedError(
            f"QE SCF parser not yet implemented. "
            f"Calc dir: {_dir}. See parsers/qe/ design doc."
        )


# =============================================================================
# Adapter registry
# =============================================================================

_ADAPTER_REGISTRY: dict[str, type[BaseAdapter]] = {
    "mace": MACEAdapter,
    "pdyna": PDynAAdapter,
    "aiida": AiiDAAdapter,
    "ionmonger": IonMongerAdapter,
    "gpvdm": GpvdmAdapter,
    "vasp_parser": VASPParserAdapter,
    "qe_parser": QuantumEspressoParserAdapter,
}


def get_adapter(name: str) -> BaseAdapter:
    """Factory: instantiate an adapter by name."""
    adapter_cls = _ADAPTER_REGISTRY.get(name)
    if adapter_cls is None:
        raise KeyError(f"Unknown adapter '{name}'. Available: {sorted(_ADAPTER_REGISTRY)}")
    return adapter_cls()


def list_adapters() -> dict[str, dict[str, Any]]:
    """List all registered adapters and their availability status."""
    result = {}
    for name, cls in _ADAPTER_REGISTRY.items():
        inst = cls()
        result[name] = {
            "tool_name": inst.tool_name,
            "is_available": inst.is_available,
            "required_executables": inst.required_executables,
            "required_env_vars": inst.required_env_vars,
        }
    return result
