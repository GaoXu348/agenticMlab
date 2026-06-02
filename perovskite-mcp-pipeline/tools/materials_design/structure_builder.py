from __future__ import annotations

from perovskite_mcp.base_tool import MCPBaseTool
from perovskite_mcp.schemas import MCPToolInput, MCPToolOutput

# Optional dependencies
try:
    from pymatgen.core import Lattice, Structure, Composition
    from pymatgen.symmetry.analyzer import SpacegroupAnalyzer
    _HAS_PYMATGEN = True
except ImportError:
    _HAS_PYMATGEN = False

try:
    from ase import Atoms
    from ase.build import make_supercell as ase_make_supercell
    _HAS_ASE = True
except ImportError:
    _HAS_ASE = False

# Default cubic perovskite Wyckoff positions (Pm-3m)
# A at 1a (0,0,0), B at 1b (0.5,0.5,0.5), X at 3d (0.5,0.5,0), (0.5,0,0.5), (0,0.5,0.5)
PEROVSKITE_WYCKOFF = {
    "A": [(0.0, 0.0, 0.0)],
    "B": [(0.5, 0.5, 0.5)],
    "X": [(0.5, 0.5, 0.0), (0.5, 0.0, 0.5), (0.0, 0.5, 0.5)],
}

# Approximate lattice parameter estimation coefficients (empirical)
# a ≈ factor * (rA + rX)
LATTICE_FACTORS = {
    "I-": 1.85, "Br-": 1.83, "Cl-": 1.80, "F-": 1.78,
    "BF4-": 1.88, "PF6-": 1.90,
}


class StructureBuilder(MCPBaseTool):
    """Build and manipulate perovskite crystal structures.

    Supports: building ideal Pm-3m structures, making supercells,
    substituting sites, and writing structure files (CIF/POSCAR/XYZ/PDB).

    Uses pymatgen (primary) and ASE (fallback for specific operations).
    """

    tool_name = "structure_builder"
    description = (
        "Build perovskite crystal structures and perform structural operations: "
        "build ABX₃ from formula, make supercells, substitute ions, export to CIF/POSCAR/XYZ/PDB."
    )
    version = "0.1.0"
    category = "materials_design"

    async def execute(self, input_data: MCPToolInput) -> MCPToolOutput:
        if not _HAS_PYMATGEN:
            return self._build_output(
                success=False,
                error="pymatgen is required for structure operations. Install with: pip install pymatgen",
            )

        params = input_data.parameters
        sub_command = params.get("sub_command", "build_structure")

        if sub_command == "build_structure":
            return self._build_output(success=True, data=self._build_perovskite_structure(params))
        elif sub_command == "make_supercell":
            return self._build_output(success=True, data=self._make_supercell(params))
        elif sub_command == "substitute_sites":
            return self._build_output(success=True, data=self._substitute_sites(params))
        elif sub_command == "write_structure":
            return self._build_output(success=True, data=self._write_structure_file(params))
        else:
            return self._build_output(
                success=False,
                error=f"Unknown sub_command: '{sub_command}'. "
                      f"Available: build_structure, make_supercell, substitute_sites, write_structure",
            )

    # ---- Sub-command implementations ----

    def _build_perovskite_structure(self, params: dict) -> dict:
        """Build a standard cubic Pm-3m ABX₃ perovskite structure."""
        formula = params.get("formula", "")
        lattice_param = params.get("lattice_parameter")
        temperature = float(params.get("temperature", 300))

        if not formula:
            return {"error": "formula parameter is required"}

        # Parse formula into A, B, X components
        parsed = self._parse_abx3_formula(formula)
        if parsed is None:
            return {"error": f"Could not parse formula '{formula}' as ABX3 perovskite"}

        a_species, b_species, x_species = parsed

        # Map organic A-site cations to Cs (pymatgen requires elemental species)
        organic_to_cs = {"MA": "Cs", "FA": "Cs", "EA": "Cs", "GA": "Cs"}
        a_species_pmg = organic_to_cs.get(a_species, a_species)

        # Estimate lattice parameter if not provided
        if lattice_param is None:
            lattice_param = self._estimate_lattice(a_species, b_species, x_species)

        # Build pymatgen Structure
        lattice = Lattice.cubic(lattice_param)
        species_list = []
        coords_list = []

        for coord in PEROVSKITE_WYCKOFF["A"]:
            species_list.append(a_species_pmg)
            coords_list.append(coord)
        for coord in PEROVSKITE_WYCKOFF["B"]:
            species_list.append(b_species)
            coords_list.append(coord)
        for coord in PEROVSKITE_WYCKOFF["X"]:
            species_list.append(x_species)
            coords_list.append(coord)

        struct = Structure(lattice, species_list, coords_list, coords_are_cartesian=False)

        # Get symmetry
        try:
            sga = SpacegroupAnalyzer(struct)
            space_group = sga.get_space_group_symbol()
        except Exception:
            space_group = "Pm-3m"

        volume = struct.volume
        density = struct.density

        return {
            "formula": formula,
            "note": f"Organic A-site '{a_species}' modeled as Cs in structure" if a_species != a_species_pmg else None,
            "lattice_parameters": {
                "a": lattice_param, "b": lattice_param, "c": lattice_param,
                "alpha": 90.0, "beta": 90.0, "gamma": 90.0,
            },
            "atomic_positions": [
                {"species": str(s), "position": list(c), "wyckoff": "see Pm-3m"}
                for s, c in zip(struct.species, struct.frac_coords)
            ],
            "space_group": space_group,
            "volume": round(volume, 3),
            "density": round(density, 3),
            "temperature_k": temperature,
            "cif_string": self._to_cif(struct),
        }

    def _make_supercell(self, params: dict) -> dict:
        """Create a supercell from an input structure definition."""
        structure_data = params.get("structure")
        scaling_matrix = params.get("scaling_matrix", [[2, 0, 0], [0, 2, 0], [0, 0, 2]])

        if structure_data is None:
            return {"error": "structure parameter is required"}

        # Build pymatgen Structure from input dict
        struct = self._dict_to_structure(structure_data)
        if struct is None:
            return {"error": "Could not parse input structure"}

        try:
            supercell = struct * scaling_matrix
        except Exception as e:
            return {"error": f"Supercell creation failed: {e}"}

        return {
            "formula": str(supercell.composition),
            "scaling_matrix": scaling_matrix,
            "lattice_parameters": {
                "a": round(supercell.lattice.a, 4),
                "b": round(supercell.lattice.b, 4),
                "c": round(supercell.lattice.c, 4),
                "alpha": round(supercell.lattice.alpha, 2),
                "beta": round(supercell.lattice.beta, 2),
                "gamma": round(supercell.lattice.gamma, 2),
            },
            "num_atoms": len(supercell),
            "cif_string": self._to_cif(supercell),
        }

    def _substitute_sites(self, params: dict) -> dict:
        """Substitute elements at specified sites in a structure."""
        structure_data = params.get("structure")
        substitutions = params.get("substitutions", {})

        if structure_data is None:
            return {"error": "structure parameter is required"}
        if not substitutions:
            return {"error": "substitutions dict is required, e.g., {'Pb': 'Sn'}"}

        struct = self._dict_to_structure(structure_data)
        if struct is None:
            return {"error": "Could not parse input structure"}

        new_struct = struct.copy()
        for old_species, new_species in substitutions.items():
            new_struct.replace_species({old_species: new_species})

        return {
            "original_formula": str(struct.composition),
            "new_formula": str(new_struct.composition),
            "substitutions": substitutions,
            "lattice_parameters": {
                "a": round(new_struct.lattice.a, 4),
                "b": round(new_struct.lattice.b, 4),
                "c": round(new_struct.lattice.c, 4),
                "alpha": round(new_struct.lattice.alpha, 2),
                "beta": round(new_struct.lattice.beta, 2),
                "gamma": round(new_struct.lattice.gamma, 2),
            },
            "num_atoms": len(new_struct),
            "cif_string": self._to_cif(new_struct),
        }

    def _write_structure_file(self, params: dict) -> dict:
        """Export structure to a file format string (CIF, POSCAR, XYZ, PDB)."""
        structure_data = params.get("structure")
        fmt = params.get("format", "cif").lower()
        filename = params.get("filename")

        if structure_data is None:
            return {"error": "structure parameter is required"}

        struct = self._dict_to_structure(structure_data)
        if struct is None:
            return {"error": "Could not parse input structure"}

        if fmt == "cif":
            content = self._to_cif(struct)
        elif fmt == "poscar":
            content = self._to_poscar(struct)
        elif fmt == "xyz":
            content = self._to_xyz(struct)
        elif fmt == "pdb":
            content = self._to_pdb(struct)
        else:
            return {"error": f"Unsupported format: '{fmt}'. Use cif/poscar/xyz/pdb"}

        return {
            "format": fmt,
            "file_content": content,
            "filename": filename or f"{structure_data.get('formula', 'structure')}.{fmt}",
        }

    # ---- Helper methods ----

    @staticmethod
    def _parse_abx3_formula(formula: str) -> tuple[str, str, str] | None:
        """Try to parse an ABX3 formula into A, B, X species strings."""
        # Common A-site candidates (including organic)
        a_candidates = ["FA", "MA", "EA", "GA", "Cs", "Rb", "K", "BA", "PEA"]
        b_candidates = ["Pb", "Sn", "Ge", "Mg", "Ca", "Sr", "Ba", "Mn",
                        "Fe", "Co", "Ni", "Cu", "Zn", "Cd", "Eu", "Ti", "Zr"]
        x_candidates = ["BF4", "PF6", "I", "Br", "Cl", "F"]

        # Sort by length (longest first) to match e.g. "BF4" before "Br"
        a_candidates.sort(key=lambda x: -len(x))
        b_candidates.sort(key=lambda x: -len(x))
        x_candidates.sort(key=lambda x: -len(x))

        for a in a_candidates:
            if formula.startswith(a):
                remainder = formula[len(a):]
                for b in b_candidates:
                    if remainder.startswith(b):
                        x_part = remainder[len(b):]
                        for x in x_candidates:
                            if x_part.startswith(x) and x_part.endswith("3"):
                                return a, b, x
                        # Check without trailing 3
                        if x_part.endswith("3"):
                            x_no3 = x_part[:-1]
                            if x_no3:
                                return a, b, x_no3
        return None

    @staticmethod
    def _estimate_lattice(a_species: str, b_species: str, x_species: str) -> float:
        """Estimate lattice parameter from ionic radii using empirical factors."""
        # Approximate radii lookup
        r_a_map = {"MA": 2.17, "FA": 2.53, "Cs": 1.88, "Rb": 1.72, "K": 1.64,
                    "EA": 2.30, "GA": 2.78}
        r_b_map = {"Pb": 1.19, "Sn": 1.18, "Ge": 0.73, "Mg": 0.72, "Ca": 1.00,
                    "Sr": 1.18, "Ba": 1.35, "Mn": 0.83, "Fe": 0.78, "Co": 0.74,
                    "Ni": 0.69, "Cu": 0.73, "Zn": 0.74, "Cd": 0.95, "Eu": 1.17}
        r_x_map = {"I": 2.20, "Br": 1.96, "Cl": 1.81, "F": 1.33, "BF4": 2.30, "PF6": 2.55}

        r_a = r_a_map.get(a_species, 2.0)
        r_x = r_x_map.get(x_species, 1.9)
        factor = LATTICE_FACTORS.get(f"{x_species}-" if not x_species.endswith("-") else x_species,
                                     LATTICE_FACTORS.get(f"{x_species}-", 1.83))
        return round(factor * (r_a + r_x), 4)

    def _dict_to_structure(self, data: dict) -> "Structure | None":
        """Convert a structure dict back to pymatgen Structure."""
        if not _HAS_PYMATGEN:
            return None
        if "cif_string" in data and data["cif_string"]:
            try:
                return Structure.from_str(data["cif_string"], fmt="cif")
            except Exception:
                return None
        if "lattice_parameters" in data and "atomic_positions" in data:
            lp = data["lattice_parameters"]
            try:
                lattice = Lattice.from_parameters(
                    lp.get("a", 6.0), lp.get("b", 6.0), lp.get("c", 6.0),
                    lp.get("alpha", 90), lp.get("beta", 90), lp.get("gamma", 90),
                )
                species = [str(p.get("species", "X")) for p in data["atomic_positions"]]
                coords = [p.get("position", [0, 0, 0]) for p in data["atomic_positions"]]
                return Structure(lattice, species, coords, coords_are_cartesian=False)
            except Exception:
                return None
        return None

    @staticmethod
    def _to_cif(struct: "Structure") -> str:
        """Export pymatgen Structure to CIF string."""
        try:
            return struct.to(fmt="cif")
        except Exception:
            return ""

    @staticmethod
    def _to_poscar(struct: "Structure") -> str:
        try:
            return struct.to(fmt="poscar")
        except Exception:
            return ""

    @staticmethod
    def _to_xyz(struct: "Structure") -> str:
        try:
            return struct.to(fmt="xyz")
        except Exception:
            return ""

    @staticmethod
    def _to_pdb(struct: "Structure") -> str:
        try:
            return struct.to(fmt="pdb")
        except Exception:
            return ""
