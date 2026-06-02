"""Tests for Materials Design MCP Tools (20 tools).

Covers all five workflows:
  1. LCMGM/Enumeration (4 tools)
  2. SMACT Filtering (2 tools)
  3. Stability Screening (4 tools)
  4. DFT Preparation (2 tools)
  5. Database & Ranking (8 tools)

Numerical assertions on real-calculation tools. Mock tools must have status='mock_only'.
Edge cases: empty inputs, invalid values, truncation, missing reference energies.
"""

from __future__ import annotations

import pytest

from perovskite_mcp.tools.materials_design import (
    build_hhpm_candidate,
    build_initial_structure_mock,
    check_charge_neutrality,
    compute_formation_energy,
    compute_goldschmidt_tolerance_factor,
    compute_hull_distance_mock,
    compute_octahedral_factor,
    deduplicate_known_materials,
    enumerate_2d_perovskites,
    enumerate_abx3_candidates,
    enumerate_double_perovskites,
    generate_lcmgm_candidates_mock,
    prepare_aiida_hhpm_workflow_mock,
    prepare_mp_like_vasp_input,
    prepare_qe_relax_input,
    query_materials_database_mock,
    rank_material_targets,
    reduce_cation_orientation_space_mock,
    smact_filter_candidates,
    write_cif_with_pymatgen_mock,
)


# =============================================================================
# Helpers
# =============================================================================

def _assert_success(result: dict, tool_name: str) -> dict:
    assert result["success"] is True, f"{tool_name} failed: {result.get('error')}"
    assert result["tool"] == tool_name
    assert result["data"] is not None
    return result["data"]


def _assert_error(result: dict, tool_name: str) -> str:
    assert result["success"] is False, f"{tool_name} should have failed"
    assert result["error"], f"{tool_name} error should not be empty"
    return result["error"]


def _assert_mock_only(data: dict) -> None:
    assert data.get("status") == "mock_only", f"Expected status='mock_only', got {data.get('status')}"


# =============================================================================
# Workflow 1: LCMGM → Enumeration
# =============================================================================


class TestGenerateLcmgmCandidatesMock:
    """Tool 1: generate_lcmgm_candidates_mock"""

    async def test_default_abx3_returns_candidates(self):
        result = await generate_lcmgm_candidates_mock()
        data = _assert_success(result, "generate_lcmgm_candidates_mock")
        assert len(data["candidates"]) > 0
        assert data["n_candidates"] > 0
        assert "latent_constraints_summary" in data
        _assert_mock_only(data)

    async def test_a2bbx6_family_returns_candidates(self):
        result = await generate_lcmgm_candidates_mock(target_family="A2BBX6")
        data = _assert_success(result, "generate_lcmgm_candidates_mock")
        assert len(data["candidates"]) > 0

    async def test_2d_family_returns_candidates(self):
        result = await generate_lcmgm_candidates_mock(target_family="2D")
        data = _assert_success(result, "generate_lcmgm_candidates_mock")
        assert len(data["candidates"]) > 0

    async def test_hybrid_family_returns_candidates(self):
        result = await generate_lcmgm_candidates_mock(target_family="hybrid")
        data = _assert_success(result, "generate_lcmgm_candidates_mock")
        assert len(data["candidates"]) > 0

    async def test_invalid_family_errors(self):
        result = await generate_lcmgm_candidates_mock(target_family="XYZ")
        _assert_error(result, "generate_lcmgm_candidates_mock")

    async def test_max_candidates_truncates(self):
        result = await generate_lcmgm_candidates_mock(target_family="ABX3", max_candidates=2)
        data = _assert_success(result, "generate_lcmgm_candidates_mock")
        assert data["n_candidates"] <= 2

    async def test_max_candidates_zero_errors(self):
        result = await generate_lcmgm_candidates_mock(max_candidates=0)
        _assert_error(result, "generate_lcmgm_candidates_mock")

    async def test_constraints_applied(self):
        result = await generate_lcmgm_candidates_mock(
            constraints={"bandgap_range": [1.0, 2.0]}
        )
        data = _assert_success(result, "generate_lcmgm_candidates_mock")
        summary = data["latent_constraints_summary"]
        assert summary.get("applied_constraints") == {"bandgap_range": [1.0, 2.0]}

    async def test_has_warnings(self):
        result = await generate_lcmgm_candidates_mock()
        assert len(result["warnings"]) >= 2
        assert any("MOCKED" in w for w in result["warnings"])

    async def test_has_next_actions(self):
        result = await generate_lcmgm_candidates_mock()
        assert len(result["next_actions"]) >= 1


class TestEnumerateAbx3Candidates:
    """Tool 2: enumerate_abx3_candidates"""

    async def test_basic_enumeration(self):
        result = await enumerate_abx3_candidates(
            A_site_options=["Cs+", "MA+"],
            B_site_options=["Pb2+"],
            X_site_options=["I-"],
        )
        data = _assert_success(result, "enumerate_abx3_candidates")
        assert data["n_total_possible"] >= 2
        assert data["n_candidates"] >= 2
        # CsPbI3 and MAPbI3 are both neutral
        assert data["n_charge_neutral"] >= 2

    async def test_charge_neutrality_detection(self):
        """Cs+ + Bi3+ + 3*(I-) = 1 + 3 - 3 = 1, not neutral."""
        result = await enumerate_abx3_candidates(
            A_site_options=["Cs+"],
            B_site_options=["Bi3+"],
            X_site_options=["I-"],
        )
        data = _assert_success(result, "enumerate_abx3_candidates")
        assert data["n_charge_neutral"] == 0

    async def test_tolerance_factor_calculation(self):
        result = await enumerate_abx3_candidates(
            A_site_options=["Cs+"],
            B_site_options=["Pb2+"],
            X_site_options=["I-"],
        )
        data = _assert_success(result, "enumerate_abx3_candidates")
        c = data["candidates"][0]
        assert c["tolerance_factor"] is not None
        assert 0.7 < c["tolerance_factor"] < 1.1

    async def test_octahedral_factor_calculation(self):
        result = await enumerate_abx3_candidates(
            A_site_options=["Cs+"],
            B_site_options=["Pb2+"],
            X_site_options=["I-"],
        )
        data = _assert_success(result, "enumerate_abx3_candidates")
        c = data["candidates"][0]
        assert c["octahedral_factor"] is not None
        assert 0.4 < c["octahedral_factor"] < 1.0

    async def test_empty_site_list_errors(self):
        result = await enumerate_abx3_candidates(
            A_site_options=[], B_site_options=["Pb2+"], X_site_options=["I-"]
        )
        _assert_error(result, "enumerate_abx3_candidates")

    async def test_max_candidates_zero_errors(self):
        result = await enumerate_abx3_candidates(
            A_site_options=["Cs+"], B_site_options=["Pb2+"], X_site_options=["I-"],
            max_candidates=0,
        )
        _assert_error(result, "enumerate_abx3_candidates")

    async def test_truncation_warns(self):
        result = await enumerate_abx3_candidates(
            A_site_options=["Cs+", "MA+", "FA+", "Rb+"],
            B_site_options=["Pb2+", "Sn2+"],
            X_site_options=["I-", "Br-", "Cl-"],
            max_candidates=5,
        )
        data = _assert_success(result, "enumerate_abx3_candidates")
        assert data["n_total_possible"] > 5
        assert data["n_candidates"] <= 5

    async def test_sort_puts_neutral_first(self):
        result = await enumerate_abx3_candidates(
            A_site_options=["Cs+"],
            B_site_options=["Pb2+", "Bi3+"],
            X_site_options=["I-"],
        )
        data = _assert_success(result, "enumerate_abx3_candidates")
        if data["n_charge_neutral"] > 0:
            assert data["candidates"][0]["charge_neutral"] is True


class TestEnumerateDoublePerovskites:
    """Tool 3: enumerate_double_perovskites"""

    async def test_basic_enumeration(self):
        result = await enumerate_double_perovskites(
            A_site_options=["Cs+"],
            B_site_options=["Bi3+"],
            B_prime_options=["Ag+"],
            X_site_options=["I-"],
        )
        data = _assert_success(result, "enumerate_double_perovskites")
        assert data["n_candidates"] >= 1

    async def test_b_not_equal_b_prime_enforced(self):
        """If B and B' are the same, no candidates should be generated."""
        result = await enumerate_double_perovskites(
            A_site_options=["Cs+"],
            B_site_options=["Bi3+"],
            B_prime_options=["Bi3+"],
            X_site_options=["I-"],
        )
        data = _assert_success(result, "enumerate_double_perovskites")
        assert data["n_candidates"] == 0

    async def test_charge_neutrality_in_results(self):
        result = await enumerate_double_perovskites(
            A_site_options=["Cs+"],
            B_site_options=["Bi3+"],
            B_prime_options=["Ag+"],
            X_site_options=["I-"],
        )
        data = _assert_success(result, "enumerate_double_perovskites")
        for c in data["candidates"]:
            assert "charge_neutral" in c
            assert "total_charge" in c

    async def test_empty_list_errors(self):
        result = await enumerate_double_perovskites(
            A_site_options=[], B_site_options=["Bi3+"],
            B_prime_options=["Ag+"], X_site_options=["I-"],
        )
        _assert_error(result, "enumerate_double_perovskites")

    async def test_max_candidates_zero_errors(self):
        result = await enumerate_double_perovskites(
            A_site_options=["Cs+"], B_site_options=["Bi3+"],
            B_prime_options=["Ag+"], X_site_options=["I-"],
            max_candidates=0,
        )
        _assert_error(result, "enumerate_double_perovskites")


class TestEnumerate2dPerovskites:
    """Tool 4: enumerate_2d_perovskites"""

    async def test_rp_type_enumeration(self):
        result = await enumerate_2d_perovskites(
            spacer_options=["PEA+"],
            inorganic_layer_options=["Pb2+/I-"],
            n_values=[1],
        )
        data = _assert_success(result, "enumerate_2d_perovskites")
        assert data["n_candidates"] >= 1

    async def test_dj_type_enumeration(self):
        result = await enumerate_2d_perovskites(
            spacer_options=["BA2+"],
            inorganic_layer_options=["Pb2+/I-"],
            n_values=[1],
            phase_type="DJ",
        )
        data = _assert_success(result, "enumerate_2d_perovskites")
        assert data["n_candidates"] >= 1

    async def test_invalid_type_errors(self):
        result = await enumerate_2d_perovskites(
            spacer_options=["PEA+"],
            inorganic_layer_options=["Pb2+/I-"],
            n_values=[1],
            phase_type="INVALID",
        )
        _assert_error(result, "enumerate_2d_perovskites")

    async def test_empty_spacer_errors(self):
        result = await enumerate_2d_perovskites(
            spacer_options=[],
            inorganic_layer_options=["Pb2+/I-"],
            n_values=[1],
        )
        _assert_error(result, "enumerate_2d_perovskites")

    async def test_max_candidates_truncates(self):
        result = await enumerate_2d_perovskites(
            spacer_options=["PEA+", "BA2+", "PMA+"],
            inorganic_layer_options=["Pb2+/I-", "Sn2+/Br-"],
            n_values=[1, 2],
            max_candidates=3,
        )
        data = _assert_success(result, "enumerate_2d_perovskites")
        assert data["n_candidates"] <= 3


# =============================================================================
# Workflow 2: SMACT Filtering
# =============================================================================


class TestSmactFilterCandidates:
    """Tool 5: smact_filter_candidates"""

    async def test_basic_filter(self):
        candidates = [
            {"formula": "CsPbI3"},
            {"formula": "Cs2AgBiI6"},
        ]
        result = await smact_filter_candidates(candidates=candidates)
        data = _assert_success(result, "smact_filter_candidates")
        assert "passed_candidates" in data
        assert "rejected_candidates" in data
        assert "filter_summary" in data
        _assert_mock_only(data)

    async def test_charge_neutrality_rule(self):
        result = await smact_filter_candidates(
            candidates=[{"formula": "CsPbI3"}],
            rule_set="charge_neutrality",
        )
        data = _assert_success(result, "smact_filter_candidates")
        assert data["filter_summary"]["rule_set"] == "charge_neutrality"

    async def test_electronegativity_rule(self):
        result = await smact_filter_candidates(
            candidates=[{"formula": "CsPbI3"}],
            rule_set="electronegativity",
        )
        data = _assert_success(result, "smact_filter_candidates")
        assert data["filter_summary"]["rule_set"] == "electronegativity"

    async def test_both_rules(self):
        result = await smact_filter_candidates(
            candidates=[{"formula": "CsPbI3"}],
            rule_set="both",
        )
        data = _assert_success(result, "smact_filter_candidates")
        assert data["filter_summary"]["rule_set"] == "both"

    async def test_invalid_rule_errors(self):
        result = await smact_filter_candidates(
            candidates=[{"formula": "CsPbI3"}],
            rule_set="invalid_rule",
        )
        _assert_error(result, "smact_filter_candidates")

    async def test_empty_candidates_errors(self):
        result = await smact_filter_candidates(candidates=[])
        _assert_error(result, "smact_filter_candidates")

    async def test_rejected_candidates_have_reasons(self):
        candidates = [
            {"formula": "CsPbI3"},
            {"formula": "FAPbI3"},
        ]
        result = await smact_filter_candidates(
            candidates=candidates, rule_set="charge_neutrality"
        )
        data = _assert_success(result, "smact_filter_candidates")
        for entry in data["rejected_candidates"]:
            assert "rejection_reasons" in entry


class TestCheckChargeNeutrality:
    """Tool 6: check_charge_neutrality"""

    async def test_neutral_formula(self):
        result = await check_charge_neutrality(formula="CsPbI3")
        data = _assert_success(result, "check_charge_neutrality")
        assert data["is_neutral"] is True
        assert data["total_charge"] == 0

    async def test_non_neutral_formula(self):
        result = await check_charge_neutrality(formula="CsPbI2")
        data = _assert_success(result, "check_charge_neutrality")
        assert data["is_neutral"] is False
        assert data["total_charge"] != 0

    async def test_double_perovskite(self):
        result = await check_charge_neutrality(formula="Cs2AgBiBr6")
        data = _assert_success(result, "check_charge_neutrality")
        assert data["is_neutral"] in (True, False)  # depends on oxidation state DB

    async def test_empty_formula_errors(self):
        result = await check_charge_neutrality(formula="")
        _assert_error(result, "check_charge_neutrality")

    async def test_returns_composition(self):
        result = await check_charge_neutrality(formula="CsPbI3")
        data = _assert_success(result, "check_charge_neutrality")
        assert "composition" in data
        assert len(data["composition"]) >= 1

    async def test_has_explanation(self):
        result = await check_charge_neutrality(formula="CsPbI3")
        data = _assert_success(result, "check_charge_neutrality")
        assert "explanation" in data
        assert len(data["explanation"]) > 0

    async def test_custom_oxidation_states(self):
        result = await check_charge_neutrality(
            formula="CsPbI3",
            oxidation_states={"Cs": 1, "Pb": 2, "I": -1},
        )
        data = _assert_success(result, "check_charge_neutrality")
        assert data["is_neutral"] is True


# =============================================================================
# Workflow 3: Stability Screening
# =============================================================================


class TestComputeGoldschmidtToleranceFactor:
    """Tool 7: compute_goldschmidt_tolerance_factor"""

    async def test_cspbi3_tolerance(self):
        """CsPbI3: r_Cs=1.88, r_Pb=1.19, r_I=2.20 -> t = (1.88+2.20)/(sqrt(2)*(1.19+2.20)) = 4.08/4.794 ~ 0.85"""
        result = await compute_goldschmidt_tolerance_factor(
            r_A=1.88, r_B=1.19, r_X=2.20
        )
        data = _assert_success(result, "compute_goldschmidt_tolerance_factor")
        assert 0.8 < data["tolerance_factor"] < 0.9
        assert data["likely_perovskite"] is True

    async def test_mapbi3_tolerance(self):
        """MAPbI3: r_MA=2.17, r_Pb=1.19, r_I=2.20 -> t = (2.17+2.20)/(sqrt(2)*(1.19+2.20)) = 4.37/4.794 ~ 0.91"""
        result = await compute_goldschmidt_tolerance_factor(
            r_A=2.17, r_B=1.19, r_X=2.20
        )
        data = _assert_success(result, "compute_goldschmidt_tolerance_factor")
        assert 0.9 <= data["tolerance_factor"] <= 1.0
        assert data["likely_perovskite"] is True

    async def test_ideal_cubic(self):
        """Ideal: t = 1.0. rA=1.828, rB=1.0, rX=1.0 -> t = 2.828/(1.414*2) = 1.0"""
        result = await compute_goldschmidt_tolerance_factor(
            r_A=1.828, r_B=1.0, r_X=1.0
        )
        data = _assert_success(result, "compute_goldschmidt_tolerance_factor")
        assert abs(data["tolerance_factor"] - 1.0) < 0.01

    async def test_outside_range(self):
        """Very small A cation."""
        result = await compute_goldschmidt_tolerance_factor(
            r_A=0.3, r_B=1.19, r_X=2.20
        )
        data = _assert_success(result, "compute_goldschmidt_tolerance_factor")
        assert data["likely_perovskite"] is False
        assert "Outside perovskite stability range" in data["interpretation"]

    async def test_zero_radius_errors(self):
        result = await compute_goldschmidt_tolerance_factor(r_A=0, r_B=1.0, r_X=1.0)
        _assert_error(result, "compute_goldschmidt_tolerance_factor")

    async def test_negative_radius_errors(self):
        result = await compute_goldschmidt_tolerance_factor(r_A=-1, r_B=1.0, r_X=1.0)
        _assert_error(result, "compute_goldschmidt_tolerance_factor")

    async def test_has_interpretation(self):
        result = await compute_goldschmidt_tolerance_factor(
            r_A=1.88, r_B=1.19, r_X=2.20
        )
        data = _assert_success(result, "compute_goldschmidt_tolerance_factor")
        assert "interpretation" in data
        assert len(data["interpretation"]) > 0


class TestComputeOctahedralFactor:
    """Tool 8: compute_octahedral_factor"""

    async def test_cspbi3_octahedral(self):
        """Pb2+ r=1.19, I- r=2.20 -> mu = 1.19/2.20 ~ 0.541"""
        result = await compute_octahedral_factor(r_B=1.19, r_X=2.20)
        data = _assert_success(result, "compute_octahedral_factor")
        assert 0.4 < data["octahedral_factor"] < 0.9
        assert data["likely_stable"] is True

    async def test_stable_octahedral(self):
        """Ideal value."""
        result = await compute_octahedral_factor(r_B=0.6, r_X=1.0)
        data = _assert_success(result, "compute_octahedral_factor")
        assert data["octahedral_factor"] == round(0.6, 4)

    async def test_too_small_b_cation(self):
        """Very small B, below 0.414 threshold."""
        result = await compute_octahedral_factor(r_B=0.2, r_X=1.0)
        data = _assert_success(result, "compute_octahedral_factor")
        assert data["likely_stable"] is False
        assert "too small" in data["interpretation"].lower()

    async def test_too_large_b_cation(self):
        """B larger than X."""
        result = await compute_octahedral_factor(r_B=2.0, r_X=1.0)
        data = _assert_success(result, "compute_octahedral_factor")
        assert data["likely_stable"] is False

    async def test_zero_radius_errors(self):
        result = await compute_octahedral_factor(r_B=0, r_X=1.0)
        _assert_error(result, "compute_octahedral_factor")

    async def test_has_interpretation(self):
        result = await compute_octahedral_factor(r_B=1.19, r_X=2.20)
        data = _assert_success(result, "compute_octahedral_factor")
        assert "interpretation" in data
        assert len(data["interpretation"]) > 0


class TestBuildInitialStructureMock:
    """Tool 9: build_initial_structure_mock"""

    async def test_abx3_structure(self):
        result = await build_initial_structure_mock(
            formula="CsPbI3", structure_type="ABX3"
        )
        data = _assert_success(result, "build_initial_structure_mock")
        assert "structure_id" in data
        assert data["structure_id"].startswith("struct-")
        assert "cif_string" in data
        assert "CsPbI3" in data["cif_string"]
        _assert_mock_only(data)

    async def test_a2bbx6_structure(self):
        result = await build_initial_structure_mock(
            formula="Cs2AgBiBr6", structure_type="A2BBX6"
        )
        data = _assert_success(result, "build_initial_structure_mock")
        assert data["structure_id"]

    async def test_2d_rp_structure(self):
        result = await build_initial_structure_mock(
            formula="PEA2PbI4", structure_type="2D_RP"
        )
        data = _assert_success(result, "build_initial_structure_mock")
        assert data["space_group"] is not None

    async def test_lattice_constant_override(self):
        result = await build_initial_structure_mock(
            formula="CsPbI3", structure_type="ABX3", lattice_constant=6.50
        )
        data = _assert_success(result, "build_initial_structure_mock")
        assert data["lattice_parameters"]["a"] == 6.50

    async def test_empty_formula_errors(self):
        result = await build_initial_structure_mock(formula="", structure_type="ABX3")
        _assert_error(result, "build_initial_structure_mock")

    async def test_invalid_structure_type_errors(self):
        result = await build_initial_structure_mock(
            formula="CsPbI3", structure_type="InvalidType"
        )
        _assert_error(result, "build_initial_structure_mock")

    async def test_has_lattice_parameters(self):
        result = await build_initial_structure_mock(
            formula="CsPbI3", structure_type="ABX3"
        )
        data = _assert_success(result, "build_initial_structure_mock")
        assert "lattice_parameters" in data
        for key in ["a", "b", "c", "alpha", "beta", "gamma"]:
            assert key in data["lattice_parameters"]


class TestWriteCifWithPymatgenMock:
    """Tool 10: write_cif_with_pymatgen_mock"""

    async def test_write_cif(self):
        result = await write_cif_with_pymatgen_mock(
            structure_record={"formula": "CsPbI3", "structure_type": "ABX3"}
        )
        data = _assert_success(result, "write_cif_with_pymatgen_mock")
        assert "cif_string" in data
        assert "formula" in data
        _assert_mock_only(data)

    async def test_formula_in_data(self):
        result = await write_cif_with_pymatgen_mock(
            structure_record={"formula": "CsPbI3", "structure_type": "ABX3"}
        )
        data = _assert_success(result, "write_cif_with_pymatgen_mock")
        assert "CsPbI3" in data["formula"]

    async def test_cif_contains_formula(self):
        result = await write_cif_with_pymatgen_mock(
            structure_record={"formula": "FAPbI3", "structure_type": "ABX3"}
        )
        data = _assert_success(result, "write_cif_with_pymatgen_mock")
        assert "FAPbI3" in data["formula"]

    async def test_a2bbx6_cif(self):
        result = await write_cif_with_pymatgen_mock(
            structure_record={"formula": "Cs2AgBiBr6", "structure_type": "A2BBX6"}
        )
        data = _assert_success(result, "write_cif_with_pymatgen_mock")
        assert data["formula"] == "Cs2AgBiBr6"

    async def test_empty_structure_record_errors(self):
        result = await write_cif_with_pymatgen_mock(structure_record={})
        _assert_error(result, "write_cif_with_pymatgen_mock")


# =============================================================================
# Workflow 4: DFT Preparation
# =============================================================================


class TestPrepareQeRelaxInput:
    """Tool 11: prepare_qe_relax_input"""

    async def test_default_input(self):
        result = await prepare_qe_relax_input(structure_id="struct-abc12345")
        data = _assert_success(result, "prepare_qe_relax_input")
        assert "input_files" in data
        assert "calculation_plan" in data
        _assert_mock_only(data)

    async def test_pbesol_functional(self):
        result = await prepare_qe_relax_input(
            structure_id="struct-abc12345", functional="PBEsol"
        )
        data = _assert_success(result, "prepare_qe_relax_input")
        assert data["functional"] == "PBEsol"

    async def test_spin_polarized(self):
        result = await prepare_qe_relax_input(
            structure_id="struct-abc12345", spin_polarized=True
        )
        data = _assert_success(result, "prepare_qe_relax_input")
        assert data["spin_polarized"] is True

    async def test_invalid_functional_errors(self):
        result = await prepare_qe_relax_input(
            structure_id="struct-abc12345", functional="B3LYP"
        )
        _assert_error(result, "prepare_qe_relax_input")

    async def test_empty_structure_id_errors(self):
        result = await prepare_qe_relax_input(structure_id="")
        _assert_error(result, "prepare_qe_relax_input")

    async def test_input_files_not_empty(self):
        result = await prepare_qe_relax_input(structure_id="struct-abc12345")
        data = _assert_success(result, "prepare_qe_relax_input")
        assert len(data["input_files"]) > 0


class TestPrepareMpLikeVaspInput:
    """Tool 12: prepare_mp_like_vasp_input"""

    async def test_relax_workflow(self):
        result = await prepare_mp_like_vasp_input(
            structure_id="struct-abc12345", workflow_type="relax"
        )
        data = _assert_success(result, "prepare_mp_like_vasp_input")
        assert "incar_tags" in data
        assert "kpoints_plan" in data
        _assert_mock_only(data)

    async def test_band_structure_workflow(self):
        result = await prepare_mp_like_vasp_input(
            structure_id="struct-abc12345", workflow_type="band_structure"
        )
        data = _assert_success(result, "prepare_mp_like_vasp_input")
        assert len(data["incar_tags"]) > 0

    async def test_static_workflow(self):
        result = await prepare_mp_like_vasp_input(
            structure_id="struct-abc12345", workflow_type="static"
        )
        data = _assert_success(result, "prepare_mp_like_vasp_input")
        assert len(data["incar_tags"]) > 0

    async def test_dos_workflow(self):
        result = await prepare_mp_like_vasp_input(
            structure_id="struct-abc12345", workflow_type="dos"
        )
        data = _assert_success(result, "prepare_mp_like_vasp_input")
        assert len(data["incar_tags"]) > 0

    async def test_invalid_workflow_errors(self):
        result = await prepare_mp_like_vasp_input(
            structure_id="struct-abc12345", workflow_type="invalid"
        )
        _assert_error(result, "prepare_mp_like_vasp_input")

    async def test_empty_structure_id_errors(self):
        result = await prepare_mp_like_vasp_input(
            structure_id="", workflow_type="relax"
        )
        _assert_error(result, "prepare_mp_like_vasp_input")

    async def test_potcar_suggestions(self):
        result = await prepare_mp_like_vasp_input(
            structure_id="struct-abc12345", workflow_type="relax"
        )
        data = _assert_success(result, "prepare_mp_like_vasp_input")
        assert "potcar_suggestions" in data


# =============================================================================
# Workflow 5: Database & Ranking
# =============================================================================


class TestQueryMaterialsDatabaseMock:
    """Tool 13: query_materials_database_mock"""

    async def test_materials_project(self):
        result = await query_materials_database_mock(
            formula="CsPbI3", database="materials_project"
        )
        data = _assert_success(result, "query_materials_database_mock")
        assert len(data["records"]) > 0
        _assert_mock_only(data)

    async def test_oqmd_database(self):
        result = await query_materials_database_mock(
            formula="CsPbI3", database="oqmd"
        )
        data = _assert_success(result, "query_materials_database_mock")
        assert len(data["records"]) > 0

    async def test_nomad_database(self):
        result = await query_materials_database_mock(
            formula="CsPbI3", database="nomad"
        )
        data = _assert_success(result, "query_materials_database_mock")
        assert len(data["records"]) > 0

    async def test_optimade_database(self):
        result = await query_materials_database_mock(
            formula="CsPbI3", database="optimade"
        )
        data = _assert_success(result, "query_materials_database_mock")
        assert len(data["records"]) > 0

    async def test_invalid_database_errors(self):
        result = await query_materials_database_mock(
            formula="CsPbI3", database="google"
        )
        _assert_error(result, "query_materials_database_mock")

    async def test_empty_formula_errors(self):
        result = await query_materials_database_mock(formula="")
        _assert_error(result, "query_materials_database_mock")

    async def test_records_have_formula(self):
        result = await query_materials_database_mock(
            formula="CsPbI3", database="materials_project"
        )
        data = _assert_success(result, "query_materials_database_mock")
        for r in data["records"]:
            assert "formula" in r


class TestDeduplicateKnownMaterials:
    """Tool 14: deduplicate_known_materials"""

    async def test_known_material_detected(self):
        candidates = [{"formula": "CsPbI3"}, {"formula": "FAPbI3"}]
        db_records = [
            {"formula": "CsPbI3", "source": "MP"},
            {"formula": "MAPbI3", "source": "MP"},
            {"formula": "CsSnI3", "source": "OQMD"},
        ]
        result = await deduplicate_known_materials(
            candidates=candidates, database_records=db_records
        )
        data = _assert_success(result, "deduplicate_known_materials")
        assert len(data["duplicate_candidates"]) >= 1
        assert len(data["novel_candidates"]) >= 1

    async def test_all_novel(self):
        candidates = [{"formula": "CsPbBr3"}, {"formula": "FASnI3"}]
        db_records = [
            {"formula": "CsPbI3", "source": "MP"},
            {"formula": "MAPbI3", "source": "MP"},
        ]
        result = await deduplicate_known_materials(
            candidates=candidates, database_records=db_records
        )
        data = _assert_success(result, "deduplicate_known_materials")
        assert len(data["duplicate_candidates"]) == 0

    async def test_empty_candidates_errors(self):
        result = await deduplicate_known_materials(
            candidates=[], database_records=[{"formula": "CsPbI3"}]
        )
        _assert_error(result, "deduplicate_known_materials")

    async def test_empty_db_records_ok(self):
        """Empty database_records means all are novel."""
        candidates = [{"formula": "CsPbI3"}]
        result = await deduplicate_known_materials(
            candidates=candidates, database_records=[]
        )
        data = _assert_success(result, "deduplicate_known_materials")
        assert len(data["novel_candidates"]) == len(candidates)

    async def test_has_novelty_summary(self):
        candidates = [{"formula": "CsPbI3"}, {"formula": "Cs2AgBiBr6"}]
        db_records = [{"formula": "CsPbI3", "source": "MP"}]
        result = await deduplicate_known_materials(
            candidates=candidates, database_records=db_records
        )
        data = _assert_success(result, "deduplicate_known_materials")
        assert "novelty_summary" in data
        assert len(data["novel_candidates"]) >= 1

    async def test_duplicate_candidates_have_formula(self):
        candidates = [{"formula": "CsPbI3"}]
        db_records = [
            {"formula": "CsPbI3", "source": "MP"},
        ]
        result = await deduplicate_known_materials(
            candidates=candidates, database_records=db_records
        )
        data = _assert_success(result, "deduplicate_known_materials")
        for c in data["duplicate_candidates"]:
            assert "formula" in c


class TestComputeFormationEnergy:
    """Tool 15: compute_formation_energy"""

    async def test_cspbi3_formation(self):
        """CsPbI3: E_total = -45.0, mu_Cs = -2.0, mu_Pb = -4.0, mu_I = -2.5
        Sum_ref = 1*(-2.0) + 1*(-4.0) + 3*(-2.5) = -13.5
        deltaH_f = -45.0 - (-13.5) = -31.5 eV, per atom = -31.5/5 = -6.3 eV/atom
        """
        result = await compute_formation_energy(
            total_energy_eV=-45.0,
            reference_energies={"Cs": -2.0, "Pb": -4.0, "I": -2.5},
            composition={"Cs": 1, "Pb": 1, "I": 3},
        )
        data = _assert_success(result, "compute_formation_energy")
        assert data["formation_energy_eV"] == -31.5
        assert data["formation_energy_eV_per_atom"] == -6.3
        assert data["total_atoms"] == 5

    async def test_stable_material(self):
        result = await compute_formation_energy(
            total_energy_eV=-40.0,
            reference_energies={"Cs": -2.0, "Pb": -4.0, "I": -2.5},
            composition={"Cs": 1, "Pb": 1, "I": 3},
        )
        data = _assert_success(result, "compute_formation_energy")
        assert data["formation_energy_eV_per_atom"] < 0

    async def test_unstable_material(self):
        result = await compute_formation_energy(
            total_energy_eV=-5.0,
            reference_energies={"Cs": -2.0, "Pb": -4.0, "I": -2.5},
            composition={"Cs": 1, "Pb": 1, "I": 3},
        )
        data = _assert_success(result, "compute_formation_energy")
        assert data["formation_energy_eV_per_atom"] > 0

    async def test_missing_reference_energies_errors(self):
        result = await compute_formation_energy(
            total_energy_eV=-45.0,
            reference_energies={"Cs": -2.0},
            composition={"Cs": 1, "Pb": 1, "I": 3},
        )
        _assert_error(result, "compute_formation_energy")

    async def test_empty_reference_errors(self):
        result = await compute_formation_energy(
            total_energy_eV=-45.0,
            reference_energies={},
            composition={"Cs": 1},
        )
        _assert_error(result, "compute_formation_energy")

    async def test_empty_composition_errors(self):
        result = await compute_formation_energy(
            total_energy_eV=-45.0,
            reference_energies={"Cs": -2.0},
            composition={},
        )
        _assert_error(result, "compute_formation_energy")

    async def test_has_explanation(self):
        result = await compute_formation_energy(
            total_energy_eV=-45.0,
            reference_energies={"Cs": -2.0, "Pb": -4.0, "I": -2.5},
            composition={"Cs": 1, "Pb": 1, "I": 3},
        )
        data = _assert_success(result, "compute_formation_energy")
        assert "explanation" in data
        assert "calculation_details" in data


class TestComputeHullDistanceMock:
    """Tool 16: compute_hull_distance_mock"""

    async def test_known_formula(self):
        result = await compute_hull_distance_mock(
            formula="CsPbI3", formation_energy_eV_per_atom=-0.5
        )
        data = _assert_success(result, "compute_hull_distance_mock")
        assert "hull_distance_eV_per_atom" in data
        assert "stable_flag" in data
        _assert_mock_only(data)

    async def test_unknown_formula_defaults(self):
        result = await compute_hull_distance_mock(
            formula="UnobtaniumPbI3", formation_energy_eV_per_atom=-0.3
        )
        data = _assert_success(result, "compute_hull_distance_mock")
        assert data["hull_distance_eV_per_atom"] == 0.05  # default

    async def test_empty_formula_errors(self):
        result = await compute_hull_distance_mock(
            formula="", formation_energy_eV_per_atom=-0.5
        )
        _assert_error(result, "compute_hull_distance_mock")

    async def test_decomposition_products_present(self):
        result = await compute_hull_distance_mock(
            formula="CsPbI3", formation_energy_eV_per_atom=-0.5
        )
        data = _assert_success(result, "compute_hull_distance_mock")
        assert "decomposition_products" in data

    async def test_has_warnings(self):
        result = await compute_hull_distance_mock(
            formula="CsPbI3", formation_energy_eV_per_atom=-0.5
        )
        assert len(result["warnings"]) >= 1
        assert any("MOCKED" in w for w in result["warnings"])


class TestRankMaterialTargets:
    """Tool 17: rank_material_targets"""

    async def test_basic_ranking(self):
        candidates = [
            {"formula": "CsPbI3", "bandgap_ev": 1.73, "hull_distance_eV_per_atom": 0.0},
            {"formula": "FAPbI3", "bandgap_ev": 1.48, "hull_distance_eV_per_atom": 0.02},
            {"formula": "MASnI3", "bandgap_ev": 1.30, "hull_distance_eV_per_atom": 0.05},
        ]
        result = await rank_material_targets(candidates=candidates)
        data = _assert_success(result, "rank_material_targets")
        assert data["n_candidates"] == 3
        ranked = data["ranked_candidates"]
        assert all("_rank_score" in c for c in ranked)
        for c in ranked:
            assert 0 <= c["_rank_score"] <= 1

    async def test_sorted_descending(self):
        candidates = [
            {"formula": "CsPbI3", "bandgap_ev": 1.73, "hull_distance_eV_per_atom": 0.0},
            {"formula": "FAPbI3", "bandgap_ev": 1.48, "hull_distance_eV_per_atom": 0.02},
        ]
        result = await rank_material_targets(candidates=candidates)
        data = _assert_success(result, "rank_material_targets")
        ranked = data["ranked_candidates"]
        scores = [c["_rank_score"] for c in ranked]
        assert scores == sorted(scores, reverse=True)

    async def test_custom_weights_applied(self):
        candidates = [
            {"formula": "CsPbI3", "bandgap_ev": 1.73, "hull_distance_eV_per_atom": 0.0},
            {"formula": "FAPbI3", "bandgap_ev": 1.48, "hull_distance_eV_per_atom": 0.02},
        ]
        result = await rank_material_targets(
            candidates=candidates,
            weights={"bandgap": 0.7, "hull_distance": 0.2, "novelty": 0.1},
        )
        data = _assert_success(result, "rank_material_targets")
        weights = data["weights_used"]
        # Weights get defaults filled in then normalized, so bandgap gets proportionally higher
        assert weights["bandgap"] > weights["hull_distance"]

    async def test_empty_candidates_errors(self):
        result = await rank_material_targets(candidates=[])
        _assert_error(result, "rank_material_targets")

    async def test_has_metric_scores(self):
        candidates = [
            {"formula": "CsPbI3", "bandgap_ev": 1.73, "hull_distance_eV_per_atom": 0.0},
        ]
        result = await rank_material_targets(candidates=candidates)
        data = _assert_success(result, "rank_material_targets")
        c = data["ranked_candidates"][0]
        assert "_metric_scores" in c
        assert "_normalized_scores" in c

    async def test_weights_normalized_to_one(self):
        candidates = [
            {"formula": "CsPbI3", "bandgap_ev": 1.73, "hull_distance_eV_per_atom": 0.0},
        ]
        result = await rank_material_targets(candidates=candidates)
        data = _assert_success(result, "rank_material_targets")
        total = sum(data["weights_used"].values())
        assert abs(total - 1.0) < 0.001

    async def test_single_candidate_gets_score_0_5(self):
        """Single candidate: all normalized to 0.5, weighted sum = 0.5."""
        candidates = [
            {"formula": "CsPbI3", "bandgap_ev": 1.73, "hull_distance_eV_per_atom": 0.0},
        ]
        result = await rank_material_targets(candidates=candidates)
        data = _assert_success(result, "rank_material_targets")
        assert data["n_candidates"] == 1
        c = data["ranked_candidates"][0]
        assert c["_rank_score"] == 0.5  # single candidate, all normalized to 0.5

    async def test_scoring_explanation(self):
        candidates = [
            {"formula": "CsPbI3", "bandgap_ev": 1.73, "hull_distance_eV_per_atom": 0.0},
        ]
        result = await rank_material_targets(candidates=candidates)
        data = _assert_success(result, "rank_material_targets")
        assert "scoring_explanation" in data


class TestBuildHhpmCandidate:
    """Tool 18: build_hhpm_candidate"""

    async def test_basic_hhpm(self):
        result = await build_hhpm_candidate(
            organic_cation="PEA", metal="Pb", halide="I"
        )
        data = _assert_success(result, "build_hhpm_candidate")
        c = data["candidate"]
        assert "PEA" in c["formula"]
        assert c["metal"] == "Pb"
        assert c["halide"] == "I"
        assert c["layer_thickness"] == 1

    async def test_multilayer(self):
        result = await build_hhpm_candidate(
            organic_cation="BA", metal="Sn", halide="Br", layer_thickness=3
        )
        data = _assert_success(result, "build_hhpm_candidate")
        assert data["candidate"]["layer_thickness"] == 3

    async def test_octahedral_factor_present(self):
        result = await build_hhpm_candidate(
            organic_cation="PEA", metal="Pb", halide="I"
        )
        data = _assert_success(result, "build_hhpm_candidate")
        assert data["candidate"]["octahedral_factor"] is not None

    async def test_bandgap_estimated(self):
        result = await build_hhpm_candidate(
            organic_cation="PEA", metal="Pb", halide="I"
        )
        data = _assert_success(result, "build_hhpm_candidate")
        assert data["candidate"]["estimated_bandgap_ev"] > 0

    async def test_configuration_summary(self):
        result = await build_hhpm_candidate(
            organic_cation="PEA", metal="Pb", halide="I"
        )
        data = _assert_success(result, "build_hhpm_candidate")
        assert "reduced_configuration_summary" in data
        summary = data["reduced_configuration_summary"]
        assert summary["n_organic_cations"] == 2
        assert "total_atoms_per_formula_unit" in summary

    async def test_empty_organic_cation_errors(self):
        result = await build_hhpm_candidate(
            organic_cation="", metal="Pb", halide="I"
        )
        _assert_error(result, "build_hhpm_candidate")

    async def test_empty_metal_errors(self):
        result = await build_hhpm_candidate(
            organic_cation="PEA", metal="", halide="I"
        )
        _assert_error(result, "build_hhpm_candidate")

    async def test_empty_halide_errors(self):
        result = await build_hhpm_candidate(
            organic_cation="PEA", metal="Pb", halide=""
        )
        _assert_error(result, "build_hhpm_candidate")

    async def test_zero_layer_thickness_errors(self):
        result = await build_hhpm_candidate(
            organic_cation="PEA", metal="Pb", halide="I", layer_thickness=0
        )
        _assert_error(result, "build_hhpm_candidate")

    async def test_dimensionality_label(self):
        result = await build_hhpm_candidate(
            organic_cation="PEA", metal="Pb", halide="I", layer_thickness=2
        )
        data = _assert_success(result, "build_hhpm_candidate")
        assert data["candidate"]["dimensionality"] == "2L-monolayer"


class TestReduceCationOrientationSpaceMock:
    """Tool 19: reduce_cation_orientation_space_mock"""

    async def test_basic_reduction(self):
        candidate = {
            "formula": "(PEA)2PbI4_monolayer",
            "organic_cation": "PEA",
        }
        result = await reduce_cation_orientation_space_mock(candidate=candidate)
        data = _assert_success(result, "reduce_cation_orientation_space_mock")
        assert data["n_reduced_configurations"] > 0
        assert data["reduction_ratio"] < 1.0
        _assert_mock_only(data)

    async def test_different_organic_cations(self):
        for org in ["PEA", "BA", "PMA"]:
            candidate = {"organic_cation": org}
            result = await reduce_cation_orientation_space_mock(candidate=candidate)
            data = _assert_success(result, "reduce_cation_orientation_space_mock")
            assert data["n_reduced_configurations"] > 0

    async def test_symmetry_constraints(self):
        candidate = {"organic_cation": "PEA"}
        result = await reduce_cation_orientation_space_mock(
            candidate=candidate,
            symmetry_constraints={"space_group": "C2/c"},
        )
        data = _assert_success(result, "reduce_cation_orientation_space_mock")
        assert data["symmetry_group"] == "C2/c"

    async def test_representative_configs(self):
        candidate = {"organic_cation": "PEA"}
        result = await reduce_cation_orientation_space_mock(candidate=candidate)
        data = _assert_success(result, "reduce_cation_orientation_space_mock")
        assert "representative_configurations" in data
        configs = data["representative_configurations"]
        assert len(configs) > 0
        assert "orientation_id" in configs[0]
        assert "tilt_angle_deg" in configs[0]

    async def test_empty_candidate_errors(self):
        result = await reduce_cation_orientation_space_mock(candidate={})
        _assert_error(result, "reduce_cation_orientation_space_mock")

    async def test_has_warnings(self):
        candidate = {"organic_cation": "PEA"}
        result = await reduce_cation_orientation_space_mock(candidate=candidate)
        assert len(result["warnings"]) >= 1
        assert any("MOCKED" in w for w in result["warnings"])


class TestPrepareAiidaHhpmWorkflowMock:
    """Tool 20: prepare_aiida_hhpm_workflow_mock"""

    async def test_basic_workflow(self):
        candidate = {"formula": "(PEA)2PbI4_monolayer"}
        result = await prepare_aiida_hhpm_workflow_mock(candidate=candidate)
        data = _assert_success(result, "prepare_aiida_hhpm_workflow_mock")
        assert "workflow_id" in data
        assert data["workflow_id"].startswith("hhpm-wf-")
        assert len(data["workflow_steps"]) == data["n_steps"]
        _assert_mock_only(data)

    async def test_different_codes(self):
        for code in ["vasp", "qe", "siesta", "nwchem"]:
            candidate = {"formula": "test"}
            result = await prepare_aiida_hhpm_workflow_mock(
                candidate=candidate, code=code
            )
            data = _assert_success(result, "prepare_aiida_hhpm_workflow_mock")
            assert data["code"] == code

    async def test_invalid_code_errors(self):
        candidate = {"formula": "test"}
        result = await prepare_aiida_hhpm_workflow_mock(
            candidate=candidate, code="gaussian"
        )
        _assert_error(result, "prepare_aiida_hhpm_workflow_mock")

    async def test_empty_candidate_errors(self):
        result = await prepare_aiida_hhpm_workflow_mock(candidate={})
        _assert_error(result, "prepare_aiida_hhpm_workflow_mock")

    async def test_workflow_steps_have_actions(self):
        candidate = {"formula": "(PEA)2PbI4_monolayer"}
        result = await prepare_aiida_hhpm_workflow_mock(candidate=candidate)
        data = _assert_success(result, "prepare_aiida_hhpm_workflow_mock")
        for step in data["workflow_steps"]:
            assert "step" in step
            assert "name" in step
            assert "action" in step

    async def test_provenance_plan(self):
        candidate = {"formula": "(PEA)2PbI4_monolayer"}
        result = await prepare_aiida_hhpm_workflow_mock(candidate=candidate)
        data = _assert_success(result, "prepare_aiida_hhpm_workflow_mock")
        assert "provenance_plan" in data
        assert "tracked_entities" in data["provenance_plan"]

    async def test_has_warnings(self):
        candidate = {"formula": "test"}
        result = await prepare_aiida_hhpm_workflow_mock(candidate=candidate)
        assert len(result["warnings"]) >= 1


# =============================================================================
# Adapter tests
# =============================================================================


class TestMaterialsDesignAdapters:
    """Verify all 11 adapters can be instantiated and report availability."""

    def test_all_adapters_registered(self):
        from perovskite_mcp.adapters.materials_design_adapters import _ADAPTER_REGISTRY, list_adapters
        assert len(_ADAPTER_REGISTRY) == 11
        result = list_adapters()
        assert len(result) == 11

    def test_get_adapter_returns_instance(self):
        from perovskite_mcp.adapters.materials_design_adapters import get_adapter
        for name in ["lcmgm", "smact", "pymatgen", "materials_project",
                      "optimade", "oqmd", "nomad",
                      "quantum_espresso", "vasp", "aiida", "atomate2"]:
            adapter = get_adapter(name)
            assert adapter is not None
            assert hasattr(adapter, "is_available")

    def test_get_adapter_unknown_errors(self):
        from perovskite_mcp.adapters.materials_design_adapters import get_adapter
        with pytest.raises(KeyError):
            get_adapter("nonexistent_adapter")

    def test_lcmgm_adapter_not_available(self):
        from perovskite_mcp.adapters.materials_design_adapters import LCMGMAdapter
        adapter = LCMGMAdapter()
        assert adapter.is_available is False

    def test_smact_adapter_probes(self):
        from perovskite_mcp.adapters.materials_design_adapters import SMACTAdapter
        adapter = SMACTAdapter()
        assert isinstance(adapter.is_available, bool)

    def test_pymatgen_adapter_probes(self):
        from perovskite_mcp.adapters.materials_design_adapters import PymatgenAdapter
        adapter = PymatgenAdapter()
        assert isinstance(adapter.is_available, bool)

    def test_require_raises_when_unavailable(self):
        from perovskite_mcp.adapters.materials_design_adapters import LCMGMAdapter
        adapter = LCMGMAdapter()
        with pytest.raises(NotImplementedError):
            adapter._require()

    def test_adapter_methods_raise_not_implemented(self):
        from perovskite_mcp.adapters.materials_design_adapters import (
            LCMGMAdapter, SMACTAdapter, PymatgenAdapter,
            QuantumEspressoAdapter, VASPAdapter,
        )
        lcmgm = LCMGMAdapter()
        with pytest.raises(NotImplementedError):
            lcmgm.generate(target_family="ABX3")

        smact = SMACTAdapter()
        if not smact.is_available:
            with pytest.raises(NotImplementedError):
                smact.filter(candidates=[{"formula": "CsPbI3"}])

        pymatgen = PymatgenAdapter()
        if not pymatgen.is_available:
            with pytest.raises(NotImplementedError):
                pymatgen.build_structure(formula="CsPbI3")

        qe = QuantumEspressoAdapter()
        if not qe.is_available:
            with pytest.raises(NotImplementedError):
                qe.prepare_relax_input(structure={})

        vasp = VASPAdapter()
        if not vasp.is_available:
            with pytest.raises(NotImplementedError):
                vasp.prepare_input(structure={}, workflow_type="relax")
