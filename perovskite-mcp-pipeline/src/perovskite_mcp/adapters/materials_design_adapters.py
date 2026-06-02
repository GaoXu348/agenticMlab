"""
Materials Design — External Tool Adapters
=========================================
Reserved interfaces for real external scientific software and databases.
These adapters are stubs in Phase 1 — they define the contract but do NOT
call real executables, submit HPC jobs, or depend on proprietary software.

Each adapter follows the same pattern:
  1. __init__ checks if the external tool is available (import, path, license).
  2. A status property reports availability.
  3. Methods raise NotImplementedError with guidance on what to install/configure.

When the infrastructure layer (HPC access, VASP/QE installation, API keys) is
ready, replace each stub with the real implementation.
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
                f"See adapters/materials_design_adapters.py for setup instructions."
            )


# =============================================================================
# 1. LCMGMAdapter — Lattice-Constrained Molecular Generative Model
# =============================================================================

class LCMGMAdapter(BaseAdapter):
    """Adapter for LCMGM lattice-constrained generative model.

    LCMGM generates novel perovskite compositions in a lattice-constrained
    latent space, decoding directly to stable crystal structures.

    Setup (for Phase 2+):
        1. Clone LCMGM: git clone https://github.com/lcmgm/LCMGM.git
        2. pip install -e LCMGM/
        3. Download pre-trained model weights to models/lcmgm/
        4. Set LCMGM_MODEL_PATH env var.

    Usage:
        adapter = LCMGMAdapter(model_path="/path/to/lcmgm-model.pt")
        candidates = adapter.generate(target_family="ABX3", n_samples=100)
    """

    tool_name = "LCMGM"
    required_executables: list[str] = []
    required_env_vars: list[str] = ["LCMGM_MODEL_PATH"]

    def __init__(self, model_path: str | None = None) -> None:
        super().__init__()
        self.model_path = model_path or os.environ.get("LCMGM_MODEL_PATH", "")
        self._model_loaded = False

    def load_model(self) -> Any:
        """Load the LCMGM model. Stub — raises NotImplementedError."""
        self._require()
        raise NotImplementedError(
            "LCMGM model loading not yet implemented. "
            "Install LCMGM and provide a model file at: " +
            (self.model_path or "$LCMGM_MODEL_PATH")
        )

    def generate(
        self,
        target_family: str = "ABX3",
        n_samples: int = 100,
        temperature: float = 0.7,
    ) -> list[dict[str, Any]]:
        """Generate perovskite candidates via LCMGM. Stub."""
        self._require()
        raise NotImplementedError(
            "LCMGM generation not yet implemented. "
            "Use generate_lcmgm_candidates_mock() for mock generation."
        )


# =============================================================================
# 2. SMACTAdapter — Semiconducting Materials from Analogy and Chemical Theory
# =============================================================================

class SMACTAdapter(BaseAdapter):
    """Adapter for SMACT high-throughput screening.

    SMACT provides charge neutrality, electronegativity, and geometry-based
    filters for screening candidate perovskite compositions.

    Setup (for Phase 2+):
        1. pip install smact
        2. No additional configuration needed — pure Python.

    Usage:
        adapter = SMACTAdapter()
        filtered = adapter.filter(candidates, rule_set=["charge_neutrality","electronegativity"])
    """

    tool_name = "SMACT"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self) -> None:
        super().__init__()
        self._smact_available = False
        try:
            import smact  # noqa: F401
            self._smact_available = True
        except ImportError:
            pass

    def _check_availability(self) -> bool:
        return self._smact_available

    def filter(
        self,
        candidates: list[dict[str, Any]],
        rule_set: list[str] | None = None,
    ) -> dict[str, Any]:
        """Run SMACT filter rules on candidate list. Stub."""
        self._require()
        raise NotImplementedError(
            "SMACT filtering not yet implemented. "
            "Install smact: pip install smact. "
            "Use smact_filter_candidates() for mock filtering."
        )

    def check_charge_neutrality(self, formula: str) -> bool:
        """Check if a formula is charge-neutral. Stub."""
        self._require()
        raise NotImplementedError(
            "SMACT charge neutrality check not yet implemented. "
            "Use check_charge_neutrality() for real calculation."
        )


# =============================================================================
# 3. PymatgenAdapter — Structure Generation and CIF I/O
# =============================================================================

class PymatgenAdapter(BaseAdapter):
    """Adapter for pymatgen structure building and CIF writing.

    Pymatgen (Python Materials Genomics) powers structure generation,
    symmetry analysis, and CIF format I/O for perovskite crystals.

    Setup (for Phase 2+):
        1. pip install pymatgen
        2. No additional configuration needed.

    Usage:
        adapter = PymatgenAdapter()
        structure = adapter.build_structure(formula="CsPbI3", phase="cubic")
        adapter.write_cif(structure, "CsPbI3.cif")
    """

    tool_name = "pymatgen"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self) -> None:
        super().__init__()
        self._pymatgen_available = False
        try:
            import pymatgen  # noqa: F401
            self._pymatgen_available = True
        except ImportError:
            pass

    def _check_availability(self) -> bool:
        return self._pymatgen_available

    def build_structure(
        self,
        formula: str,
        phase: str = "cubic",
        lattice_params: dict[str, float] | None = None,
    ) -> Any:
        """Build a perovskite crystal structure. Stub."""
        self._require()
        raise NotImplementedError(
            "pymatgen structure building not yet implemented. "
            "Install pymatgen: pip install pymatgen. "
            "Use build_initial_structure_mock() for mock structure generation."
        )

    def write_cif(
        self,
        structure: Any,
        filepath: str,
    ) -> None:
        """Write structure to CIF file. Stub."""
        self._require()
        raise NotImplementedError(
            "pymatgen CIF writing not yet implemented. "
            "Install pymatgen: pip install pymatgen. "
            "Use write_cif_with_pymatgen_mock() for mock CIF output."
        )


# =============================================================================
# 4. MaterialsProjectAdapter — Materials Project API
# =============================================================================

class MaterialsProjectAdapter(BaseAdapter):
    """Adapter for Materials Project database queries.

    The Materials Project (materialsproject.org) is the primary source of
    DFT-computed materials data: structures, formation energies, band gaps,
    phase diagrams, and more.

    Setup (for Phase 2+):
        1. pip install mp-api
        2. Register at materialsproject.org and get an API key.
        3. Set MP_API_KEY env var.

    Usage:
        adapter = MaterialsProjectAdapter(api_key="...")
        entries = adapter.query(formula="CsPbI3", properties=["band_gap","formation_energy"])
    """

    tool_name = "MaterialsProject"
    required_executables: list[str] = []
    required_env_vars: list[str] = ["MP_API_KEY"]

    def __init__(self, api_key: str | None = None) -> None:
        super().__init__()
        self.api_key = api_key or os.environ.get("MP_API_KEY", "")
        self._client = None

    def query(
        self,
        formula: str | None = None,
        material_id: str | None = None,
        properties: list[str] | None = None,
    ) -> dict[str, Any]:
        """Query Materials Project for material data. Stub."""
        self._require()
        raise NotImplementedError(
            "Materials Project API not yet implemented. "
            "Set MP_API_KEY env var. "
            "Use query_materials_database_mock() for mock queries."
        )

    def get_phase_diagram(
        self,
        chemsys: str,
    ) -> Any:
        """Fetch phase diagram for a chemical system. Stub."""
        self._require()
        raise NotImplementedError(
            "Materials Project phase diagram query not yet implemented."
        )


# =============================================================================
# 5. OPTIMADEAdapter — Open Databases Integration for Materials Design
# =============================================================================

class OPTIMADEAdapter(BaseAdapter):
    """Adapter for OPTIMADE-compliant materials database queries.

    OPTIMADE standardizes access to multiple materials databases (MP, OQMD,
    NOMAD, COD, ICSD, etc.) through a unified REST API.

    Setup (for Phase 2+):
        1. pip install optimade
        2. No API key required for most providers.

    Usage:
        adapter = OPTIMADEAdapter(base_url="https://optimade.materialsproject.org")
        results = adapter.search(filter="elements HAS Pb AND elements HAS I")
    """

    tool_name = "OPTIMADE"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self, base_url: str = "https://optimade.materialsproject.org") -> None:
        super().__init__()
        self.base_url = base_url
        self._optimade_available = False
        try:
            import optimade  # noqa: F401
            self._optimade_available = True
        except ImportError:
            pass

    def _check_availability(self) -> bool:
        return self._optimade_available

    def search(
        self,
        filter: str,
        response_format: str = "json",
        page_limit: int = 100,
    ) -> dict[str, Any]:
        """Search OPTIMADE-compliant databases. Stub."""
        self._require()
        raise NotImplementedError(
            "OPTIMADE queries not yet implemented. "
            "Install optimade: pip install optimade. "
            "Use query_materials_database_mock(database='optimade') for mock queries."
        )


# =============================================================================
# 6. OQMDAdapter — Open Quantum Materials Database
# =============================================================================

class OQMDAdapter(BaseAdapter):
    """Adapter for OQMD (Open Quantum Materials Database) queries.

    OQMD contains DFT-calculated thermodynamic properties for over 1M
    compounds, with a focus on formation energies and phase stability.

    Setup (for Phase 2+):
        1. pip install oqmd
        2. No API key required for public data.

    Usage:
        adapter = OQMDAdapter()
        entries = adapter.query(formula="CsPbI3")
    """

    tool_name = "OQMD"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self) -> None:
        super().__init__()
        self._oqmd_available = False
        try:
            import oqmd  # noqa: F401
            self._oqmd_available = True
        except ImportError:
            pass

    def _check_availability(self) -> bool:
        return self._oqmd_available

    def query(
        self,
        formula: str | None = None,
        composition: str | None = None,
    ) -> dict[str, Any]:
        """Query OQMD for thermodynamic data. Stub."""
        self._require()
        raise NotImplementedError(
            "OQMD queries not yet implemented. "
            "Install oqmd client. "
            "Use query_materials_database_mock(database='oqmd') for mock queries."
        )


# =============================================================================
# 7. NOMADAdapter — Novel Materials Discovery Database
# =============================================================================

class NOMADAdapter(BaseAdapter):
    """Adapter for NOMAD (Novel Materials Discovery) database queries.

    NOMAD hosts raw and processed data from DFT calculations across
    a wide range of codes (VASP, QE, FHI-aims, etc.).

    Setup (for Phase 2+):
        1. pip install nomad-lab
        2. Register at nomad-lab.eu for API access.

    Usage:
        adapter = NOMADAdapter()
        entries = adapter.search(query={"elements": ["Cs","Pb","I"]})
    """

    tool_name = "NOMAD"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self, api_url: str = "https://nomad-lab.eu/prod/v1/api") -> None:
        super().__init__()
        self.api_url = api_url
        self._nomad_available = False
        try:
            import nomad  # noqa: F401
            self._nomad_available = True
        except ImportError:
            pass

    def _check_availability(self) -> bool:
        return self._nomad_available

    def search(
        self,
        query: dict[str, Any],
        page_limit: int = 100,
    ) -> dict[str, Any]:
        """Search NOMAD database. Stub."""
        self._require()
        raise NotImplementedError(
            "NOMAD queries not yet implemented. "
            "Install nomad-lab: pip install nomad-lab. "
            "Use query_materials_database_mock(database='nomad') for mock queries."
        )


# =============================================================================
# 8. QuantumEspressoAdapter — QE Input/Output
# =============================================================================

class QuantumEspressoAdapter(BaseAdapter):
    """Adapter for Quantum ESPRESSO DFT input preparation and output parsing.

    Generates QE pwscf input cards for perovskite structure relaxation,
    band structure, and defect calculations.

    Setup (for Phase 2+):
        1. Install Quantum ESPRESSO: brew install quantum-espresso (macOS)
           or apt-get install quantum-espresso (Ubuntu).
        2. Set PW_BIN, PH_BIN env vars pointing to pw.x, ph.x.
        3. Install pseudopotential library (SSSP, GBRV, etc.).
        4. Set QE_PSEUDO_DIR env var.

    Usage:
        adapter = QuantumEspressoAdapter()
        input_deck = adapter.prepare_relax_input(structure, functional="PBEsol")
    """

    tool_name = "QuantumESPRESSO"
    required_executables: list[str] = ["pw.x"]
    required_env_vars: list[str] = ["QE_PSEUDO_DIR"]

    def __init__(self, pseudopotential_dir: str | None = None) -> None:
        super().__init__()
        self.pseudo_dir = pseudopotential_dir or os.environ.get("QE_PSEUDO_DIR", "")

    def prepare_relax_input(
        self,
        structure: dict[str, Any],
        functional: str = "PBEsol",
        ecutwfc: float = 60.0,
        ecutrho: float = 480.0,
        k_points: tuple[int, int, int] = (4, 4, 4),
    ) -> dict[str, Any]:
        """Prepare QE pw.x relax input deck. Stub."""
        self._require()
        raise NotImplementedError(
            "QE input preparation not yet implemented. "
            "Install Quantum ESPRESSO and set QE_PSEUDO_DIR. "
            "Use prepare_qe_relax_input() for mock input generation."
        )

    def parse_scf_output(self, output_dir: str | Path) -> dict[str, Any]:
        """Parse QE SCF output. Stub."""
        self._require()
        raise NotImplementedError("QE SCF parser not yet implemented.")


# =============================================================================
# 9. VASPAdapter — VASP Input/Output
# =============================================================================

class VASPAdapter(BaseAdapter):
    """Adapter for VASP DFT input preparation and output parsing.

    Generates VASP INCAR/KPOINTS/POSCAR/POTCAR for perovskite structure
    relaxation, band structure, and defect calculations.

    Setup (for Phase 2+):
        1. Install VASP (commercial license required).
        2. Set VASP_BIN env var pointing to vasp_std.
        3. Set VASP_PP_DIR env var for pseudopotentials.

    Usage:
        adapter = VASPAdapter()
        inputs = adapter.prepare_input(structure, workflow_type="relax")
    """

    tool_name = "VASP"
    required_executables: list[str] = ["vasp_std"]
    required_env_vars: list[str] = ["VASP_PP_DIR"]

    def __init__(self, pp_dir: str | None = None) -> None:
        super().__init__()
        self.pp_dir = pp_dir or os.environ.get("VASP_PP_DIR", "")

    def prepare_input(
        self,
        structure: dict[str, Any],
        workflow_type: str = "relax",
        functional: str = "PBE",
        k_spacing: float = 0.3,
    ) -> dict[str, Any]:
        """Prepare VASP input files (INCAR, KPOINTS, POSCAR, POTCAR). Stub."""
        self._require()
        raise NotImplementedError(
            "VASP input preparation not yet implemented. "
            "Install VASP and set VASP_PP_DIR. "
            "Use prepare_mp_like_vasp_input() for mock input generation."
        )

    def parse_output(self, calc_dir: str | Path) -> dict[str, Any]:
        """Parse VASP OUTCAR/vasprun.xml. Stub."""
        self._require()
        raise NotImplementedError("VASP output parser not yet implemented.")


# =============================================================================
# 10. AiiDAAdapter — Workflow Management for Materials Design
# =============================================================================

class AiiDAAdapter(BaseAdapter):
    """Adapter for AiiDA high-throughput workflow management.

    Manages automated high-throughput screening workflows: structure
    generation → DFT relaxation → property extraction → database insertion.

    Setup (for Phase 2+):
        1. pip install aiida-core
        2. verdi setup --profile materials_design
        3. verdi daemon start
        4. Configure VASP/QE codes and computer resources.

    Usage:
        adapter = AiiDAAdapter(profile="materials_design")
        pk = adapter.submit_hhpm_workflow(structure, opts)
    """

    tool_name = "AiiDA"
    required_executables: list[str] = ["verdi"]
    required_env_vars: list[str] = []

    def __init__(self, profile: str = "default") -> None:
        super().__init__()
        self.profile = profile

    def submit_hhpm_workflow(
        self,
        candidate: dict[str, Any],
        options: dict[str, Any] | None = None,
    ) -> Any:
        """Submit an HHPM high-throughput workflow. Stub."""
        self._require()
        raise NotImplementedError(
            f"AiiDA HHPM workflow submission not yet implemented. "
            f"Profile: {self.profile}. "
            f"Run 'verdi setup' and 'verdi daemon start' first. "
            f"Use prepare_aiida_hhpm_workflow_mock() for mock preparation."
        )

    def query_workchain(self, pk: int) -> dict[str, Any]:
        """Query an AiiDA workchain status. Stub."""
        self._require()
        raise NotImplementedError(f"AiiDA workchain query not yet implemented. pk={pk}.")


# =============================================================================
# 11. Atomate2Adapter — High-Throughput Workflow Library
# =============================================================================

class Atomate2Adapter(BaseAdapter):
    """Adapter for atomate2 high-throughput DFT workflow library.

    Atomate2 provides pre-built workflows for VASP and QE: relax, band
    structure, elastic constants, NEB, and more. Built on jobflow + FireWorks.

    Setup (for Phase 2+):
        1. pip install atomate2
        2. Configure ~/.atomate2.yaml with VASP/QE paths and DB connection.
        3. Set up MongoDB for jobflow results storage.

    Usage:
        adapter = Atomate2Adapter()
        flow = adapter.create_relax_flow(structure, code="vasp")
    """

    tool_name = "atomate2"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self, config_file: str | None = None) -> None:
        super().__init__()
        self.config_file = config_file or os.path.expanduser("~/.atomate2.yaml")
        self._atomate2_available = False
        try:
            import atomate2  # noqa: F401
            self._atomate2_available = True
        except ImportError:
            pass

    def _check_availability(self) -> bool:
        return self._atomate2_available

    def create_relax_flow(
        self,
        structure: dict[str, Any],
        code: str = "vasp",
    ) -> Any:
        """Create a structure relaxation workflow. Stub."""
        self._require()
        raise NotImplementedError(
            "atomate2 workflow creation not yet implemented. "
            "Install atomate2: pip install atomate2. "
            "Configure ~/.atomate2.yaml."
        )

    def create_band_structure_flow(
        self,
        structure: dict[str, Any],
        code: str = "vasp",
    ) -> Any:
        """Create a band structure workflow. Stub."""
        self._require()
        raise NotImplementedError(
            "atomate2 band structure workflow not yet implemented."
        )


# =============================================================================
# Adapter registry
# =============================================================================

_ADAPTER_REGISTRY: dict[str, type[BaseAdapter]] = {
    "lcmgm": LCMGMAdapter,
    "smact": SMACTAdapter,
    "pymatgen": PymatgenAdapter,
    "materials_project": MaterialsProjectAdapter,
    "optimade": OPTIMADEAdapter,
    "oqmd": OQMDAdapter,
    "nomad": NOMADAdapter,
    "quantum_espresso": QuantumEspressoAdapter,
    "vasp": VASPAdapter,
    "aiida": AiiDAAdapter,
    "atomate2": Atomate2Adapter,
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
