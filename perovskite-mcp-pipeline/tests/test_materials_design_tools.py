from __future__ import annotations

import pytest

from perovskite_mcp.schemas import MCPToolInput
from tools.materials_design.octahedral_factor import OctahedralFactor
from tools.materials_design.candidate_generator import ABX3CandidateGenerator
from tools.materials_design.structure_builder import StructureBuilder, _HAS_PYMATGEN
from tools.materials_design.materials_project_query import MaterialsProjectQuery


class TestOctahedralFactor:
    """Tests for OctahedralFactor tool."""

    @pytest.fixture
    def tool(self):
        return OctahedralFactor()

    @pytest.mark.asyncio
    async def test_mapbi3_octahedral(self, tool):
        """MAPbI3: μ = 1.19/2.20 ≈ 0.541 → octahedral coordination."""
        input_data = MCPToolInput(
            tool_name="octahedral_factor",
            parameters={"b_ion": "Pb2+", "x_ion": "I-"},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert 0.44 < result.data["octahedral_factor"] < 0.90
        assert result.data["is_stable"] is True
        assert "octahedral" in result.data["expected_coordination"]

    @pytest.mark.asyncio
    async def test_ba_f_unstable(self, tool):
        """Ba²⁺/F⁻: μ = 1.35/1.33 ≈ 1.015 → unstable (too large)."""
        input_data = MCPToolInput(
            tool_name="octahedral_factor",
            parameters={"b_ion": "Ba2+", "x_ion": "F-"},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data["octahedral_factor"] > 1.0
        assert result.data["is_stable"] is False

    @pytest.mark.asyncio
    async def test_from_formula_mapbi3(self, tool):
        """from_formula parsing MAPbI3."""
        input_data = MCPToolInput(
            tool_name="octahedral_factor",
            parameters={"formula": "MAPbI3"},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert "octahedral_factor" in result.data
        assert result.data.get("detected_b_ion") == "Pb2+"
        assert result.data.get("detected_x_ion") == "I-"

    @pytest.mark.asyncio
    async def test_boundary_warning_lower(self, tool):
        """μ near 0.44 should trigger warning."""
        # Find a B/X pair giving μ ≈ 0.44
        # Ni2+ (0.69) / I- (2.20) = 0.314 → too low
        # Cu2+ (0.73) / I- (2.20) = 0.332 → too low
        # Let's use direct radii: r_b=0.99, r_x=2.20 → μ≈0.45
        input_data = MCPToolInput(
            tool_name="octahedral_factor",
            parameters={"r_b": 0.99, "r_x": 2.20},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data["warning"] is not None
        assert "lower" in result.data["warning"].lower()

    @pytest.mark.asyncio
    async def test_boundary_warning_upper(self, tool):
        """μ near 0.90 should trigger warning."""
        input_data = MCPToolInput(
            tool_name="octahedral_factor",
            parameters={"r_b": 1.98, "r_x": 2.20},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data.get("warning") is not None
        assert "upper" in result.data["warning"].lower() if result.data.get("warning") else True

    @pytest.mark.asyncio
    async def test_unknown_ion_error(self, tool):
        """Unknown ion name should return error."""
        input_data = MCPToolInput(
            tool_name="octahedral_factor",
            parameters={"b_ion": "Xx2+", "x_ion": "I-"},
        )
        result = await tool.execute(input_data)
        assert result.success is False
        assert "Unknown" in result.error

    @pytest.mark.asyncio
    async def test_zero_rx_error(self, tool):
        """Zero rX should error."""
        input_data = MCPToolInput(
            tool_name="octahedral_factor",
            parameters={"r_b": 1.0, "r_x": 0.0},
        )
        result = await tool.execute(input_data)
        assert result.success is False
        assert "zero" in result.error.lower()


class TestABX3CandidateGenerator:
    """Tests for ABX3CandidateGenerator tool."""

    @pytest.fixture
    def tool(self):
        return ABX3CandidateGenerator()

    @pytest.mark.asyncio
    async def test_default_generates_candidates(self, tool):
        """Default params should generate > 0 candidates."""
        input_data = MCPToolInput(
            tool_name="abx3_candidate_generator",
            parameters={},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data["total_generated"] > 0
        assert result.data["filtered_count"] > 0
        assert len(result.data["candidates"]) > 0

    @pytest.mark.asyncio
    async def test_charge_balanced_only(self, tool):
        """Charge balanced mode should exclude unbalanced combos with mixed-valence ions."""
        # Use default ion set which includes Bi3+/Sb3+ that create unbalanced combos
        input_data = MCPToolInput(
            tool_name="abx3_candidate_generator",
            parameters={"charge_balanced_only": True},
        )
        result = await tool.execute(input_data)
        fs = result.data["filter_summary"]
        # All B²⁺ combos are balanced (1+2-3=0), Bi³⁺/Sb³⁺ combos are not (1+3-3=+1)
        assert fs["charge_balance_excluded"] > 0
        # Verify no unbalanced combos in final candidates
        for c in result.data["candidates"]:
            assert c["is_charge_balanced"] is True

    @pytest.mark.asyncio
    async def test_tolerance_factor_filter(self, tool):
        """Narrow tolerance factor range should reduce candidates."""
        input_all = MCPToolInput(
            tool_name="abx3_candidate_generator",
            parameters={},
        )
        result_all = await tool.execute(input_all)

        input_narrow = MCPToolInput(
            tool_name="abx3_candidate_generator",
            parameters={"filters": {"tolerance_factor_range": [0.95, 1.0]}},
        )
        result_narrow = await tool.execute(input_narrow)
        assert result_narrow.data["filtered_count"] <= result_all.data["filtered_count"]

    @pytest.mark.asyncio
    async def test_exclude_toxic_pb(self, tool):
        """Exclude toxic should remove Pb-containing candidates."""
        input_with = MCPToolInput(
            tool_name="abx3_candidate_generator",
            parameters={"filters": {"exclude_toxic": False}},
        )
        result_with = await tool.execute(input_with)

        input_without = MCPToolInput(
            tool_name="abx3_candidate_generator",
            parameters={"filters": {"exclude_toxic": True}},
        )
        result_without = await tool.execute(input_without)

        # With toxic exclusion, should have fewer candidates
        assert result_without.data["filtered_count"] < result_with.data["filtered_count"]

    @pytest.mark.asyncio
    async def test_candidate_structure(self, tool):
        """Verify candidate dict structure."""
        input_data = MCPToolInput(
            tool_name="abx3_candidate_generator",
            parameters={},
        )
        result = await tool.execute(input_data)
        candidates = result.data["candidates"]
        assert len(candidates) > 0
        c = candidates[0]
        assert "formula" in c
        assert "tolerance_factor" in c
        assert "octahedral_factor" in c
        assert "score" in c
        assert "is_charge_balanced" in c
        assert "contains_toxic_elements" in c

    @pytest.mark.asyncio
    async def test_candidates_sorted_by_score(self, tool):
        """Candidates should be sorted by score descending."""
        input_data = MCPToolInput(
            tool_name="abx3_candidate_generator",
            parameters={},
        )
        result = await tool.execute(input_data)
        candidates = result.data["candidates"]
        scores = [c["score"] for c in candidates]
        assert scores == sorted(scores, reverse=True)

    @pytest.mark.asyncio
    async def test_specific_ions_parameter(self, tool):
        """Specifying a limited ion set should reduce output."""
        input_data = MCPToolInput(
            tool_name="abx3_candidate_generator",
            parameters={
                "a_site_ions": ["Cs+"],
                "b_site_ions": ["Pb2+"],
                "x_site_ions": ["I-", "Br-"],
            },
        )
        result = await tool.execute(input_data)
        assert result.data["total_generated"] == 2  # Cs+Pb2+I-3 and Cs+Pb2+Br-3
        # Both should pass charge balance (1+2-3=0)
        assert result.data["filtered_count"] == 2


class TestStructureBuilder:
    """Tests for StructureBuilder tool."""

    @pytest.fixture
    def tool(self):
        return StructureBuilder()

    @pytest.mark.asyncio
    @pytest.mark.skipif(not _HAS_PYMATGEN, reason="pymatgen not installed")
    async def test_build_mapbi3_structure(self, tool):
        """Build Pm-3m structure for MAPbI3."""
        input_data = MCPToolInput(
            tool_name="structure_builder",
            parameters={"sub_command": "build_structure", "formula": "MAPbI3"},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        data = result.data
        assert "Pm-3m" in data.get("space_group", "")
        assert data["lattice_parameters"]["alpha"] == 90.0
        assert len(data["atomic_positions"]) > 0

    @pytest.mark.asyncio
    @pytest.mark.skipif(not _HAS_PYMATGEN, reason="pymatgen not installed")
    async def test_build_returns_cif(self, tool):
        """Build should include CIF string."""
        input_data = MCPToolInput(
            tool_name="structure_builder",
            parameters={"sub_command": "build_structure", "formula": "MAPbI3"},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data.get("cif_string") is not None

    @pytest.mark.asyncio
    @pytest.mark.skipif(not _HAS_PYMATGEN, reason="pymatgen not installed")
    async def test_substitute_sites(self, tool):
        """Substitute Pb with Sn."""
        # First build a structure
        build_input = MCPToolInput(
            tool_name="structure_builder",
            parameters={"sub_command": "build_structure", "formula": "MAPbI3"},
        )
        build_result = await tool.execute(build_input)
        structure_data = build_result.data

        # Then substitute
        sub_input = MCPToolInput(
            tool_name="structure_builder",
            parameters={
                "sub_command": "substitute_sites",
                "structure": structure_data,
                "substitutions": {"Pb": "Sn"},
            },
        )
        sub_result = await tool.execute(sub_input)
        assert sub_result.success is True
        assert "Sn" in sub_result.data["new_formula"]
        assert sub_result.data["substitutions"] == {"Pb": "Sn"}

    @pytest.mark.asyncio
    @pytest.mark.skipif(not _HAS_PYMATGEN, reason="pymatgen not installed")
    async def test_write_cif_format(self, tool):
        """Write structure to CIF format."""
        build_input = MCPToolInput(
            tool_name="structure_builder",
            parameters={"sub_command": "build_structure", "formula": "MAPbI3"},
        )
        build_result = await tool.execute(build_input)
        structure_data = build_result.data

        write_input = MCPToolInput(
            tool_name="structure_builder",
            parameters={
                "sub_command": "write_structure",
                "structure": structure_data,
                "format": "cif",
                "filename": "test.cif",
            },
        )
        write_result = await tool.execute(write_input)
        assert write_result.success is True
        assert write_result.data["format"] == "cif"
        assert len(write_result.data["file_content"]) > 0

    @pytest.mark.asyncio
    async def test_unknown_subcommand_errors(self, tool):
        """Unknown sub_command should return error."""
        input_data = MCPToolInput(
            tool_name="structure_builder",
            parameters={"sub_command": "nonexistent"},
        )
        result = await tool.execute(input_data)
        if not _HAS_PYMATGEN:
            assert result.success is False
        else:
            assert result.success is False
            assert "Unknown" in result.error

    @pytest.mark.asyncio
    @pytest.mark.skipif(not _HAS_PYMATGEN, reason="pymatgen not installed")
    async def test_make_supercell(self, tool):
        """Build 2x2x2 supercell."""
        build_input = MCPToolInput(
            tool_name="structure_builder",
            parameters={"sub_command": "build_structure", "formula": "MAPbI3"},
        )
        build_result = await tool.execute(build_input)

        supercell_input = MCPToolInput(
            tool_name="structure_builder",
            parameters={
                "sub_command": "make_supercell",
                "structure": build_result.data,
                "scaling_matrix": [[2, 0, 0], [0, 2, 0], [0, 0, 2]],
            },
        )
        sc_result = await tool.execute(supercell_input)
        assert sc_result.success is True
        assert sc_result.data["num_atoms"] > 5


class TestMaterialsProjectQuery:
    """Tests for MaterialsProjectQuery tool (mock mode)."""

    @pytest.fixture
    def tool(self):
        return MaterialsProjectQuery()

    @pytest.mark.asyncio
    async def test_search_returns_mock_data(self, tool):
        """Search without formula should return all mock entries."""
        input_data = MCPToolInput(
            tool_name="materials_project_query",
            parameters={"sub_command": "query_materials_project"},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data["total_count"] > 0
        assert result.data["mode"] == "mock"

    @pytest.mark.asyncio
    async def test_search_by_formula(self, tool):
        """Search by specific formula."""
        input_data = MCPToolInput(
            tool_name="materials_project_query",
            parameters={"sub_command": "query_materials_project", "formula": "MAPbI3"},
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data["total_count"] >= 1
        assert result.data["results"][0]["formula"] == "MAPbI3"

    @pytest.mark.asyncio
    async def test_search_with_filters(self, tool):
        """Search with band_gap filter."""
        input_data = MCPToolInput(
            tool_name="materials_project_query",
            parameters={
                "sub_command": "query_materials_project",
                "filters": {"band_gap_min": 2.0},
            },
        )
        result = await tool.execute(input_data)
        assert result.success is True
        for r in result.data["results"]:
            assert r["band_gap"] >= 2.0

    @pytest.mark.asyncio
    async def test_fetch_structure_by_id(self, tool):
        """Fetch structure by valid material_id."""
        input_data = MCPToolInput(
            tool_name="materials_project_query",
            parameters={
                "sub_command": "fetch_structure",
                "material_id": "mp-540839",
            },
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data["formula"] == "MAPbI3"

    @pytest.mark.asyncio
    async def test_fetch_structure_missing_id(self, tool):
        """Fetch with missing material_id should error."""
        input_data = MCPToolInput(
            tool_name="materials_project_query",
            parameters={
                "sub_command": "fetch_structure",
                "material_id": "mp-999999",
            },
        )
        result = await tool.execute(input_data)
        assert result.success is False

    @pytest.mark.asyncio
    async def test_fetch_formation_energy(self, tool):
        """Fetch formation energy for known material."""
        input_data = MCPToolInput(
            tool_name="materials_project_query",
            parameters={
                "sub_command": "fetch_formation_energy",
                "material_id": "mp-540839",
            },
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert "formation_energy_ev_per_atom" in result.data
        assert "energy_above_hull" in result.data
        assert isinstance(result.data["is_stable"], bool)
        # Formation energy should be in a reasonable range
        assert -10 < result.data["formation_energy_ev_per_atom"] < 10

    @pytest.mark.asyncio
    async def test_fetch_formation_energy_by_formula(self, tool):
        """Fetch formation energy by formula."""
        input_data = MCPToolInput(
            tool_name="materials_project_query",
            parameters={
                "sub_command": "fetch_formation_energy",
                "formula": "CsPbI3",
            },
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data["formula"] == "CsPbI3"

    @pytest.mark.asyncio
    async def test_compare_with_database(self, tool):
        """Compare formula against database."""
        input_data = MCPToolInput(
            tool_name="materials_project_query",
            parameters={
                "sub_command": "compare_with_database",
                "formula": "MAPbI3",
            },
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data["num_matches"] >= 1
        assert result.data["best_match"] is not None

    @pytest.mark.asyncio
    async def test_compare_unknown_formula(self, tool):
        """Compare with unknown formula returns empty but successful."""
        input_data = MCPToolInput(
            tool_name="materials_project_query",
            parameters={
                "sub_command": "compare_with_database",
                "formula": "KMgF3",
            },
        )
        result = await tool.execute(input_data)
        assert result.success is True
        assert result.data["num_matches"] == 0

    @pytest.mark.asyncio
    async def test_unknown_subcommand_error(self, tool):
        """Unknown sub_command should return error."""
        input_data = MCPToolInput(
            tool_name="materials_project_query",
            parameters={"sub_command": "invalid_command"},
        )
        result = await tool.execute(input_data)
        assert result.success is False
        assert "Unknown" in result.error
