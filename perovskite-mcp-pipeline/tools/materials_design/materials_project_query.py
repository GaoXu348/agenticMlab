from __future__ import annotations

import os
import time

from perovskite_mcp.base_tool import MCPBaseTool
from perovskite_mcp.schemas import MCPToolInput, MCPToolOutput

# Mock data: common perovskite materials data from Materials Project
_MOCK_DATA = [
    {
        "material_id": "mp-540839",
        "formula": "MAPbI3",
        "pretty_formula": "CH3NH3PbI3",
        "elements": ["C", "H", "N", "Pb", "I"],
        "formation_energy_ev_per_atom": -0.42,
        "energy_above_hull": 0.0,
        "is_stable": True,
        "band_gap": 1.55,
        "space_group": "Pm-3m",
        "volume": 248.5,
        "density": 4.15,
        "cif_string": "# Mock CIF for MAPbI3",
        "crystal_system": "cubic",
        "nsites": 5,
    },
    {
        "material_id": "mp-567590",
        "formula": "FAPbI3",
        "pretty_formula": "CH(NH2)2PbI3",
        "elements": ["C", "H", "N", "Pb", "I"],
        "formation_energy_ev_per_atom": -0.38,
        "energy_above_hull": 0.02,
        "is_stable": True,
        "band_gap": 1.48,
        "space_group": "Pm-3m",
        "volume": 256.0,
        "density": 4.05,
        "cif_string": "# Mock CIF for FAPbI3",
        "crystal_system": "cubic",
        "nsites": 5,
    },
    {
        "material_id": "mp-540917",
        "formula": "CsPbI3",
        "pretty_formula": "CsPbI3",
        "elements": ["Cs", "Pb", "I"],
        "formation_energy_ev_per_atom": -0.85,
        "energy_above_hull": 0.0,
        "is_stable": True,
        "band_gap": 1.73,
        "space_group": "Pnma",
        "volume": 235.0,
        "density": 5.01,
        "cif_string": "# Mock CIF for CsPbI3",
        "crystal_system": "orthorhombic",
        "nsites": 20,
    },
    {
        "material_id": "mp-27941",
        "formula": "CsSnI3",
        "pretty_formula": "CsSnI3",
        "elements": ["Cs", "Sn", "I"],
        "formation_energy_ev_per_atom": -0.71,
        "energy_above_hull": 0.05,
        "is_stable": False,
        "band_gap": 1.27,
        "space_group": "Pnma",
        "volume": 245.2,
        "density": 4.74,
        "cif_string": "# Mock CIF for CsSnI3",
        "crystal_system": "orthorhombic",
        "nsites": 20,
    },
    {
        "material_id": "mp-1096922",
        "formula": "MAPbBr3",
        "pretty_formula": "CH3NH3PbBr3",
        "elements": ["C", "H", "N", "Pb", "Br"],
        "formation_energy_ev_per_atom": -0.51,
        "energy_above_hull": 0.0,
        "is_stable": True,
        "band_gap": 2.28,
        "space_group": "Pm-3m",
        "volume": 214.0,
        "density": 4.28,
        "cif_string": "# Mock CIF for MAPbBr3",
        "crystal_system": "cubic",
        "nsites": 5,
    },
    {
        "material_id": "mp-23048",
        "formula": "FAPbBr3",
        "pretty_formula": "CH(NH2)2PbBr3",
        "elements": ["C", "H", "N", "Pb", "Br"],
        "formation_energy_ev_per_atom": -0.47,
        "energy_above_hull": 0.01,
        "is_stable": True,
        "band_gap": 2.20,
        "space_group": "Pm-3m",
        "volume": 220.0,
        "density": 4.18,
        "cif_string": "# Mock CIF for FAPbBr3",
        "crystal_system": "cubic",
        "nsites": 5,
    },
]


class MaterialsProjectQuery(MCPBaseTool):
    """Query the Materials Project database for perovskite materials data.

    In production mode (MP_API_KEY set), calls the Materials Project REST API.
    In mock mode (no API key), returns curated mock data for common perovskites.

    Sub-commands:
    - query_materials_project: search for perovskite materials
    - fetch_structure: get detailed structure by material_id
    - fetch_formation_energy: get formation energy and stability metrics
    - compare_with_database: compare a formula against known database entries
    """

    tool_name = "materials_project_query"
    description = (
        "Query Materials Project database for perovskite structures, formation energies, "
        "and phase stability data. Falls back to mock data when no MP_API_KEY is available."
    )
    version = "0.1.0"
    category = "materials_design"

    def __init__(self):
        super().__init__()
        self._api_key = os.environ.get("MP_API_KEY", "")
        self._use_mock = not bool(self._api_key)

    async def execute(self, input_data: MCPToolInput) -> MCPToolOutput:
        params = input_data.parameters
        sub_command = params.get("sub_command", "query_materials_project")

        if sub_command == "query_materials_project":
            return await self._search_perovskites(params)
        elif sub_command == "fetch_structure":
            return await self._fetch_structure_by_id(params)
        elif sub_command == "fetch_formation_energy":
            return await self._fetch_formation_energy(params)
        elif sub_command == "compare_with_database":
            return await self._compare_with_database(params)
        else:
            return self._build_output(
                success=False,
                error=f"Unknown sub_command: '{sub_command}'. "
                      f"Available: query_materials_project, fetch_structure, fetch_formation_energy, "
                      f"compare_with_database",
            )

    async def _search_perovskites(self, params: dict) -> MCPToolOutput:
        """Search for perovskite materials."""
        formula = params.get("formula", "")
        max_results = int(params.get("max_results", 50))
        filters = params.get("filters", {})

        start = time.perf_counter()

        if self._use_mock:
            results = self._mock_search(formula, filters, max_results)
        else:
            results = await self._api_search(formula, filters, max_results)

        query_time = (time.perf_counter() - start) * 1000

        return self._build_output(
            success=True,
            data={
                "results": results[:max_results],
                "total_count": len(results),
                "query_time_ms": round(query_time, 2),
                "mode": "mock" if self._use_mock else "api",
            },
        )

    async def _fetch_structure_by_id(self, params: dict) -> MCPToolOutput:
        """Fetch detailed structure by material_id."""
        material_id = params.get("material_id", "")

        if not material_id:
            return self._build_output(success=False, error="material_id is required")

        if self._use_mock:
            for entry in _MOCK_DATA:
                if entry["material_id"] == material_id:
                    return self._build_output(success=True, data=dict(entry))
            return self._build_output(
                success=False,
                error=f"Material '{material_id}' not found in mock database",
            )
        else:
            result = await self._api_fetch_structure(material_id)
            if result:
                return self._build_output(success=True, data=result)
            return self._build_output(
                success=False,
                error=f"Material '{material_id}' not found",
            )

    async def _fetch_formation_energy(self, params: dict) -> MCPToolOutput:
        """Fetch formation energy by material_id or formula."""
        material_id = params.get("material_id", "")
        formula = params.get("formula", "")

        if not material_id and not formula:
            return self._build_output(
                success=False, error="Either material_id or formula is required"
            )

        if self._use_mock:
            result = self._mock_find(material_id, formula)
            if result:
                return self._build_output(
                    success=True,
                    data={
                        "material_id": result["material_id"],
                        "formula": result["formula"],
                        "formation_energy_ev_per_atom": result["formation_energy_ev_per_atom"],
                        "energy_above_hull": result["energy_above_hull"],
                        "is_stable": result["is_stable"],
                    },
                )
            return self._build_output(
                success=False,
                error=f"No data found for material_id={material_id}, formula={formula}",
            )
        else:
            result = await self._api_fetch_energy(material_id, formula)
            if result:
                return self._build_output(success=True, data=result)
            return self._build_output(success=False, error="Not found")

    async def _compare_with_database(self, params: dict) -> MCPToolOutput:
        """Compare input formula with database entries."""
        formula = params.get("formula", "")

        if not formula:
            return self._build_output(success=False, error="formula is required")

        # Find matching entries
        matches = self._mock_search(formula, {}, 10)

        if not matches:
            return self._build_output(
                success=True,
                data={
                    "query_formula": formula,
                    "match_results": [],
                    "num_matches": 0,
                    "best_match": None,
                    "similarity_note": "No matching entries found in database",
                },
            )

        # Simple similarity: exact match score
        for m in matches:
            if m["formula"].lower() == formula.lower():
                m["similarity"] = "exact"
            else:
                m["similarity"] = "partial"

        return self._build_output(
            success=True,
            data={
                "query_formula": formula,
                "match_results": matches,
                "num_matches": len(matches),
                "best_match": matches[0] if matches else None,
            },
        )

    # ---- Mock data helpers ----

    @staticmethod
    def _mock_search(formula: str, filters: dict, max_results: int) -> list[dict]:
        """Search mock data with basic filtering."""
        results = []
        formula_lower = formula.lower() if formula else ""

        for entry in _MOCK_DATA:
            if formula_lower and formula_lower not in entry["formula"].lower():
                continue

            # Apply optional filters
            if "band_gap_min" in filters:
                if entry["band_gap"] < float(filters["band_gap_min"]):
                    continue
            if "band_gap_max" in filters:
                if entry["band_gap"] > float(filters["band_gap_max"]):
                    continue
            if "is_stable" in filters:
                if entry["is_stable"] != bool(filters["is_stable"]):
                    continue

            results.append({
                "material_id": entry["material_id"],
                "formula": entry["formula"],
                "pretty_formula": entry["pretty_formula"],
                "band_gap": entry["band_gap"],
                "formation_energy_ev_per_atom": entry["formation_energy_ev_per_atom"],
                "is_stable": entry["is_stable"],
                "space_group": entry["space_group"],
            })

        return results[:max_results]

    @staticmethod
    def _mock_find(material_id: str, formula: str) -> dict | None:
        """Find a single entry in mock data."""
        for entry in _MOCK_DATA:
            if material_id and entry["material_id"] == material_id:
                return entry
            if formula and entry["formula"].lower() == formula.lower():
                return entry
        return None

    # ---- Real API stubs (to be implemented with httpx/aiohttp) ----

    async def _api_search(self, formula: str, filters: dict, max_results: int) -> list[dict]:
        """Real Materials Project API search (stub)."""
        # TODO: Implement with httpx/aiohttp
        return []

    async def _api_fetch_structure(self, material_id: str) -> dict | None:
        """Real Materials Project structure fetch (stub)."""
        return None

    async def _api_fetch_energy(self, material_id: str, formula: str) -> dict | None:
        """Real Materials Project energy fetch (stub)."""
        return None
