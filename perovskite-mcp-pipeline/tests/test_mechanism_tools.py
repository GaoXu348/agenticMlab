"""
Tests for mechanism analysis MCP tools and adapters.

Coverage:
  - All 14 tools have at least one smoke test
  - Mock tools verify status == "mock_only" or mock warnings
  - Numerical tools verify correct calculations with assertions
  - Error paths verified for invalid inputs
  - Deterministic outputs verified (no randomness in results)
  - Adapter listing and availability checks
"""

from __future__ import annotations

import pytest

from perovskite_mcp.tools.mechanism import (
    _MOCK_TRAJECTORY_METADATA,
    analyze_pdyna_descriptors_mock,
    build_ionmonger_input,
    build_mechanism_evidence_table,
    compute_a_site_orientation,
    compute_band_alignment,
    compute_defect_formation_energy,
    compute_migration_barrier,
    compute_octahedral_tilting,
    infer_dynamic_instability_mechanism,
    infer_interface_recombination_mechanism,
    load_md_trajectory,
    parse_hysteresis_curve,
    run_ionmonger_simulation_mock,
    run_mace_md_mock,
)
from perovskite_mcp.adapters.mechanism_adapters import (
    AiiDAAdapter,
    BaseAdapter,
    GpvdmAdapter,
    IonMongerAdapter,
    MACEAdapter,
    PDynAAdapter,
    QuantumEspressoParserAdapter,
    VASPParserAdapter,
    get_adapter,
    list_adapters,
)


# =============================================================================
# Tool 1: run_mace_md_mock
# =============================================================================

class TestRunMaceMdMock:
    @pytest.mark.asyncio
    async def test_basic_run(self):
        result = await run_mace_md_mock("CsPbI3")
        assert result["success"] is True
        assert result["tool"] == "run_mace_md_mock"
        assert "trajectory_id" in result["data"]
        assert result["data"]["status"] == "mock_only"
        assert result["data"]["temperature_K"] == 300.0
        assert result["data"]["time_ps"] == 10.0
        assert result["data"]["frame_count"] > 0
        assert any("mock" in w.lower() for w in result["warnings"])

    @pytest.mark.asyncio
    async def test_custom_parameters(self):
        result = await run_mace_md_mock("FAPbI3", temperature_K=400, time_ps=5.0, timestep_fs=0.5)
        assert result["data"]["temperature_K"] == 400.0
        assert result["data"]["time_ps"] == 5.0
        assert result["data"]["frame_count"] > result["data"].get("n_frames", 0)

    @pytest.mark.asyncio
    async def test_known_structure_ids(self):
        for sid in ["MAPbI3", "CsPbI3", "FAPbI3"]:
            result = await run_mace_md_mock(sid)
            assert result["success"]

    @pytest.mark.asyncio
    async def test_empty_structure_id_errors(self):
        result = await run_mace_md_mock("")
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_negative_timestep_errors(self):
        result = await run_mace_md_mock("CsPbI3", timestep_fs=-1.0)
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_deterministic_output(self):
        result1 = await run_mace_md_mock("CsPbI3")
        result2 = await run_mace_md_mock("CsPbI3")
        assert result1["data"]["frame_count"] == result2["data"]["frame_count"]
        assert result1["data"]["temperature_K"] == result2["data"]["temperature_K"]


# =============================================================================
# Tool 2: load_md_trajectory
# =============================================================================

class TestLoadMdTrajectory:
    @pytest.mark.asyncio
    async def test_mock_format(self):
        result = await load_md_trajectory("traj-default-001")
        assert result["success"] is True
        assert result["data"]["n_frames"] > 0
        assert result["data"]["n_atoms"] > 0
        assert "available_analysis" in result["data"]

    @pytest.mark.asyncio
    async def test_unknown_trajectory_creates_new(self):
        result = await load_md_trajectory("my-new-trajectory")
        assert result["success"] is True
        assert len(result["data"]["trajectory_id"]) > 0

    @pytest.mark.asyncio
    async def test_invalid_format_errors(self):
        result = await load_md_trajectory("test", format="invalid_format")
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_supported_formats(self):
        for fmt in ["XDATCAR", "xyz", "extxyz", "ase_traj", "lammps_dump", "mock"]:
            result = await load_md_trajectory("test", format=fmt)
            assert result["success"] is True


# =============================================================================
# Tool 3: analyze_pdyna_descriptors_mock
# =============================================================================

class TestAnalyzePdynaDescriptorsMock:
    @pytest.mark.asyncio
    async def test_abx3_type(self):
        result = await analyze_pdyna_descriptors_mock("traj-default-001", "ABX3")
        assert result["success"] is True
        assert result["data"]["status"] == "mock_only"
        assert result["data"]["octahedral_tilting"]["mean_tilt_angle_deg"] > 0
        assert "orientational_order_S2" in result["data"]["a_site_orientation"]

    @pytest.mark.asyncio
    async def test_A2BBX6_type(self):
        result = await analyze_pdyna_descriptors_mock("traj-default-001", "A2BBX6")
        assert result["success"] is True
        assert result["data"]["octahedral_tilting"]["mean_tilt_angle_deg"] < 20

    @pytest.mark.asyncio
    async def test_invalid_type_errors(self):
        result = await analyze_pdyna_descriptors_mock("traj-default-001", "invalid")
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_deterministic_output(self):
        r1 = await analyze_pdyna_descriptors_mock("traj-default-001", "ABX3")
        r2 = await analyze_pdyna_descriptors_mock("traj-default-001", "ABX3")
        assert r1["data"]["octahedral_tilting"] == r2["data"]["octahedral_tilting"]


# =============================================================================
# Tool 4: compute_octahedral_tilting
# =============================================================================

class TestComputeOctahedralTilting:
    @pytest.mark.asyncio
    async def test_near_ideal_cubic(self):
        angles = [180.0, 179.5, 180.2, 89.8, 90.0, 90.1]
        result = await compute_octahedral_tilting(angles)
        assert result["success"] is True
        assert result["data"]["mean_tilt_deg"] < 1.0
        assert "negligible" in result["data"]["distortion_level"]

    @pytest.mark.asyncio
    async def test_moderate_distortion(self):
        angles = [168.0, 172.0, 170.0, 82.0, 78.0, 80.0]
        result = await compute_octahedral_tilting(angles)
        assert result["success"] is True
        assert result["data"]["mean_tilt_deg"] > 8.0
        assert "moderate" in result["data"]["distortion_level"]

    @pytest.mark.asyncio
    async def test_severe_distortion(self):
        angles = [150.0, 148.0, 155.0, 65.0, 62.0, 68.0]
        result = await compute_octahedral_tilting(angles)
        assert result["success"] is True
        assert result["data"]["mean_tilt_deg"] > 20.0
        assert "severe" in result["data"]["distortion_level"]

    @pytest.mark.asyncio
    async def test_empty_input_errors(self):
        result = await compute_octahedral_tilting([])
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_invalid_angles_errors(self):
        result = await compute_octahedral_tilting([400.0, 180.0])
        assert result["success"] is False


# =============================================================================
# Tool 5: compute_a_site_orientation
# =============================================================================

class TestComputeASiteOrientation:
    @pytest.mark.asyncio
    async def test_highly_ordered(self):
        vectors = [[0.0, 0.0, 1.0], [0.0, 0.1, 0.99], [0.1, 0.0, 0.99], [0.0, -0.1, 0.99]]
        result = await compute_a_site_orientation(vectors)
        assert result["success"] is True
        assert result["data"]["orientation_order_parameter_S2"] > 0.7
        assert "ordered" in result["data"]["rotational_disorder_level"]

    @pytest.mark.asyncio
    async def test_disordered(self):
        vectors = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [-1.0, 0.0, 0.0]]
        result = await compute_a_site_orientation(vectors)
        assert result["success"] is True
        assert result["data"]["orientation_order_parameter_S2"] < 0.3
        assert "disordered" in result["data"]["rotational_disorder_level"]

    @pytest.mark.asyncio
    async def test_empty_vectors_errors(self):
        result = await compute_a_site_orientation([])
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_too_few_vectors_errors(self):
        result = await compute_a_site_orientation([[1.0, 0.0, 0.0]])
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_invalid_vector_dimension(self):
        result = await compute_a_site_orientation([[1.0, 0.0], [0.0, 1.0]])
        assert result["success"] is False


# =============================================================================
# Tool 6: compute_defect_formation_energy
# =============================================================================

class TestComputeDefectFormationEnergy:
    @pytest.mark.asyncio
    async def test_shallow_acceptor(self):
        result = await compute_defect_formation_energy(
            defect_total_energy=-500.0,
            pristine_total_energy=-498.0,
            chemical_potentials={"Pb": -3.0, "I": -1.5},
            charge_state=-1,
            fermi_level=0.1,
        )
        assert result["success"] is True
        assert "defect_formation_energy_eV" in result["data"]
        assert isinstance(result["data"]["defect_formation_energy_eV"], float)

    @pytest.mark.asyncio
    async def test_full_calculation(self):
        """Known test case: V_Pb²⁻ in MAPbI3 with typical DFT values."""
        result = await compute_defect_formation_energy(
            defect_total_energy=-495.5,
            pristine_total_energy=-500.0,
            chemical_potentials={"Pb": -3.0},
            charge_state=-2,
            fermi_level=0.3,
            correction_energy=0.15,
        )
        assert result["success"] is True
        fe = result["data"]["defect_formation_energy_eV"]
        # ΔE = -495.5 - (-500.0) = 4.5 eV
        # ΔH_f = 4.5 - (-3.0) + (-2)*(0 + 0.3) + 0.15 = 4.5 + 3.0 - 0.6 + 0.15 = 7.05
        assert abs(fe - 7.05) < 0.01
        assert result["data"]["charge_state"] == -2

    @pytest.mark.asyncio
    async def test_negative_fermi_errors(self):
        result = await compute_defect_formation_energy(
            defect_total_energy=-500.0,
            pristine_total_energy=-498.0,
            chemical_potentials={"Pb": -3.0},
            charge_state=0,
            fermi_level=-0.1,
        )
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_defect_level_classification(self):
        result = await compute_defect_formation_energy(
            defect_total_energy=-500.0,
            pristine_total_energy=-498.0,
            chemical_potentials={},
            charge_state=0,
            fermi_level=0.5,
        )
        assert "defect_level_type" in result["data"]
        assert result["data"]["defect_level_type"] is not None


# =============================================================================
# Tool 7: compute_migration_barrier
# =============================================================================

class TestComputeMigrationBarrier:
    @pytest.mark.asyncio
    async def test_iodide_migration(self):
        energies = [-500.0, -499.7, -499.5, -499.6, -499.9]
        result = await compute_migration_barrier(energies, "I-")
        assert result["success"] is True
        assert result["data"]["activation_energy_eV"] > 0
        # Max energy = -499.5, min endpoint = -500.0, barrier = 0.5 eV
        assert abs(result["data"]["activation_energy_eV"] - 0.5) < 0.01
        assert result["data"]["saddle_point_index"] == 2

    @pytest.mark.asyncio
    async def test_ma_migration(self):
        energies = [-500.0, -499.7, -499.45, -499.6, -499.85]
        result = await compute_migration_barrier(energies, "MA+")
        assert result["success"] is True
        assert abs(result["data"]["activation_energy_eV"] - 0.55) < 0.01

    @pytest.mark.asyncio
    async def test_too_few_images_errors(self):
        result = await compute_migration_barrier([-500.0, -499.5], "I-")
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_empty_energies_errors(self):
        result = await compute_migration_barrier([], "I-")
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_barrier_level_classification(self):
        energies = [-500.0, -499.85, -500.0]
        result = await compute_migration_barrier(energies, "I-")
        assert "barrier_level" in result["data"]
        assert result["data"]["barrier_level"] is not None


# =============================================================================
# Tool 8: build_ionmonger_input
# =============================================================================

class TestBuildIonmongerInput:
    @pytest.mark.asyncio
    async def test_nip_classic_stack(self):
        stack = ["FTO", "TiO2", "MAPbI3", "Spiro-OMeTAD", "Au"]
        result = await build_ionmonger_input(stack, 1e15, 1e-12, 1e18)
        assert result["success"] is True
        assert result["data"]["stack_name"] == "n-i-p-classic"
        assert len(result["data"]["simulator_input"]["layers"]) == 5

    @pytest.mark.asyncio
    async def test_pin_stack(self):
        stack = ["ITO", "PTAA", "FAPbI3", "C60", "BCP", "Ag"]
        result = await build_ionmonger_input(stack, 5e14, 1e-11, 5e17)
        assert result["success"] is True
        assert result["data"]["stack_name"] == "p-i-n"

    @pytest.mark.asyncio
    async def test_unknown_stack_errors(self):
        result = await build_ionmonger_input(
            ["Glass", "Random"], 1e15, 1e-12, 1e18
        )
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_empty_stack_errors(self):
        result = await build_ionmonger_input([], 1e15, 1e-12, 1e18)
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_mock_warning_present(self):
        stack = ["FTO", "TiO2", "MAPbI3", "Spiro-OMeTAD", "Au"]
        result = await build_ionmonger_input(stack, 1e15, 1e-12, 1e18)
        assert any("NOT executed" in w for w in result["warnings"])


# =============================================================================
# Tool 9: run_ionmonger_simulation_mock
# =============================================================================

class TestRunIonmongerSimulationMock:
    @pytest.fixture
    def sample_input(self):
        return {
            "mesh": {"n_points": 200},
            "layers": [
                {"name": "TiO2", "role": "ETL", "thickness_nm": 30},
                {"name": "MAPbI3", "role": "absorber", "thickness_nm": 500},
                {"name": "Spiro", "role": "HTL", "thickness_nm": 200},
            ],
            "physics": {
                "ion_mobility_cm2_Vs": 1e-12,
                "ion_density_cm3": 1e18,
                "defect_density_cm3": 1e15,
            },
            "scan": {
                "V_start_V": -0.2,
                "V_end_V": 1.2,
                "scan_rate_V_per_s": 0.1,
            },
        }

    @pytest.mark.asyncio
    async def test_jv_mode(self, sample_input):
        result = await run_ionmonger_simulation_mock(sample_input, "JV")
        assert result["success"] is True
        assert result["data"]["status"] == "mock_only"
        assert len(result["data"]["voltage_V"]) > 0
        assert len(result["data"]["current_density_fwd_mA_cm2"]) > 0
        assert result["data"]["pce_fwd_percent"] > 0

    @pytest.mark.asyncio
    async def test_hysteresis_mode(self, sample_input):
        result = await run_ionmonger_simulation_mock(sample_input, "hysteresis")
        assert result["success"] is True
        assert "hysteresis_vs_scan_rate" in result["data"]

    @pytest.mark.asyncio
    async def test_invalid_mode_errors(self, sample_input):
        result = await run_ionmonger_simulation_mock(sample_input, "invalid_mode")
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_empty_input_errors(self):
        result = await run_ionmonger_simulation_mock({}, "JV")
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_deterministic_output(self, sample_input):
        r1 = await run_ionmonger_simulation_mock(sample_input, "JV")
        r2 = await run_ionmonger_simulation_mock(sample_input, "JV")
        assert r1["data"]["voltage_V"] == r2["data"]["voltage_V"]
        assert r1["data"]["pce_fwd_percent"] == r2["data"]["pce_fwd_percent"]
        assert r1["data"]["hysteresis_index_percent"] == r2["data"]["hysteresis_index_percent"]

    @pytest.mark.asyncio
    async def test_mock_warning_present(self, sample_input):
        result = await run_ionmonger_simulation_mock(sample_input, "JV")
        assert any("MOCKED" in w for w in result["warnings"])


# =============================================================================
# Tool 10: parse_hysteresis_curve
# =============================================================================

class TestParseHysteresisCurve:
    @pytest.mark.asyncio
    async def test_significant_hysteresis(self):
        result = await parse_hysteresis_curve(
            forward_metrics={"pce": 21.5, "jsc": 24.5, "voc": 1.12, "ff": 78.3},
            reverse_metrics={"pce": 19.0, "jsc": 24.5, "voc": 1.08, "ff": 68.8},
        )
        assert result["success"] is True
        assert result["data"]["hysteresis_index_percent"] > 5
        assert result["data"]["severity"] == "significant"

    @pytest.mark.asyncio
    async def test_negligible_hysteresis(self):
        result = await parse_hysteresis_curve(
            forward_metrics={"pce": 22.0, "jsc": 24.5, "voc": 1.15, "ff": 78.0},
            reverse_metrics={"pce": 21.8, "jsc": 24.5, "voc": 1.14, "ff": 78.0},
        )
        assert result["success"] is True
        assert result["data"]["hysteresis_index_percent"] < 2
        assert result["data"]["severity"] == "negligible"

    @pytest.mark.asyncio
    async def test_severe_hysteresis(self):
        result = await parse_hysteresis_curve(
            forward_metrics={"pce": 20.0, "jsc": 24.0, "voc": 1.10, "ff": 75.8},
            reverse_metrics={"pce": 10.0, "jsc": 22.0, "voc": 0.95, "ff": 47.8},
        )
        assert result["success"] is True
        assert result["data"]["hysteresis_index_percent"] > 15
        assert result["data"]["severity"] == "severe"

    @pytest.mark.asyncio
    async def test_missing_key_errors(self):
        result = await parse_hysteresis_curve(
            forward_metrics={"pce": 21.5},
            reverse_metrics={"pce": 18.2, "jsc": 24.5, "voc": 1.08, "ff": 68.8},
        )
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_zero_pce_errors(self):
        result = await parse_hysteresis_curve(
            forward_metrics={"pce": 0, "jsc": 0, "voc": 0, "ff": 0},
            reverse_metrics={"pce": 0, "jsc": 0, "voc": 0, "ff": 0},
        )
        assert result["success"] is False


# =============================================================================
# Tool 11: compute_band_alignment
# =============================================================================

class TestComputeBandAlignment:
    @pytest.mark.asyncio
    async def test_favorable_etl(self):
        result = await compute_band_alignment(
            perovskite_vbm=-5.43,
            perovskite_cbm=-3.88,
            contact_work_function=-4.0,
            contact_type="ETL",
        )
        assert result["success"] is True
        assert result["data"]["favorable"] is True
        assert result["data"]["band_gap_eV"] == pytest.approx(1.55, abs=0.01)

    @pytest.mark.asyncio
    async def test_unfavorable_etl(self):
        result = await compute_band_alignment(
            perovskite_vbm=-5.43,
            perovskite_cbm=-3.88,
            contact_work_function=-3.5,
            contact_type="ETL",
        )
        assert result["success"] is True
        assert result["data"]["favorable"] is False

    @pytest.mark.asyncio
    async def test_favorable_htl(self):
        result = await compute_band_alignment(
            perovskite_vbm=-5.43,
            perovskite_cbm=-3.88,
            contact_work_function=-5.2,
            contact_type="HTL",
        )
        assert result["success"] is True
        assert result["data"]["favorable"] is True

    @pytest.mark.asyncio
    async def test_invalid_contact_type_errors(self):
        result = await compute_band_alignment(
            perovskite_vbm=-5.43,
            perovskite_cbm=-3.88,
            contact_work_function=-4.0,
            contact_type="Metal",
        )
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_inverted_band_edges_errors(self):
        result = await compute_band_alignment(
            perovskite_vbm=-3.88,
            perovskite_cbm=-5.43,
            contact_work_function=-4.0,
            contact_type="ETL",
        )
        assert result["success"] is False


# =============================================================================
# Tool 12: infer_interface_recombination_mechanism
# =============================================================================

class TestInferInterfaceRecombinationMechanism:
    @pytest.mark.asyncio
    async def test_with_all_evidence_srh(self):
        result = await infer_interface_recombination_mechanism(
            band_alignment={"favorable": True, "band_offsets_eV": {"cbm_offset": 0.02}},
            trpl_results={"tau1_ns": 5.0, "tau2_ns": 50.0},
            eis_results={"recombination_resistance_ohm": 50.0},
            jv_results={"voc_v": 1.05, "ideality_factor": 2.3},
        )
        assert result["success"] is True
        assert result["data"]["mechanism_type"] == "srh_interface"
        assert result["data"]["confidence"] in ("high", "moderate")

    @pytest.mark.asyncio
    async def test_with_band_alignment_only(self):
        result = await infer_interface_recombination_mechanism(
            band_alignment={"favorable": False, "band_offsets_eV": {"cbm_offset": 0.5}},
        )
        assert result["success"] is True
        assert result["data"]["mechanism_type"] == "band_misalignment"
        assert len(result["data"]["missing_evidence"]) > 0

    @pytest.mark.asyncio
    async def test_no_evidence_errors(self):
        result = await infer_interface_recombination_mechanism()
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_deterministic_output(self):
        r1 = await infer_interface_recombination_mechanism(
            trpl_results={"tau1_ns": 5.0, "tau2_ns": 50.0},
            eis_results={"recombination_resistance_ohm": 50.0},
        )
        r2 = await infer_interface_recombination_mechanism(
            trpl_results={"tau1_ns": 5.0, "tau2_ns": 50.0},
            eis_results={"recombination_resistance_ohm": 50.0},
        )
        assert r1["data"]["mechanism_type"] == r2["data"]["mechanism_type"]


# =============================================================================
# Tool 13: infer_dynamic_instability_mechanism
# =============================================================================

class TestInferDynamicInstabilityMechanism:
    @pytest.fixture
    def high_risk_pdyna(self):
        return {
            "octahedral_tilting": {"mean_tilt_angle_deg": 18.0, "max_tilt_angle_deg": 30.0},
            "a_site_orientation": {"orientation_order_parameter_S2": 0.15, "relaxation_time_ps": 1.2},
        }

    @pytest.fixture
    def low_risk_pdyna(self):
        return {
            "octahedral_tilting": {"mean_tilt_angle_deg": 5.0, "max_tilt_angle_deg": 8.0},
            "a_site_orientation": {"orientation_order_parameter_S2": 0.85, "relaxation_time_ps": 15.0},
        }

    @pytest.mark.asyncio
    async def test_high_risk(self, high_risk_pdyna):
        result = await infer_dynamic_instability_mechanism(
            high_risk_pdyna, migration_barrier_eV=0.2, temperature_K=350
        )
        assert result["success"] is True
        assert "critical" in result["data"]["instability_risk"]

    @pytest.mark.asyncio
    async def test_low_risk(self, low_risk_pdyna):
        result = await infer_dynamic_instability_mechanism(
            low_risk_pdyna, migration_barrier_eV=1.5
        )
        assert result["success"] is True
        assert "low" in result["data"]["instability_risk"]

    @pytest.mark.asyncio
    async def test_moderate_risk(self):
        moderate = {
            "octahedral_tilting": {"mean_tilt_angle_deg": 12.0, "max_tilt_angle_deg": 20.0},
            "a_site_orientation": {"orientation_order_parameter_S2": 0.4, "relaxation_time_ps": 4.0},
        }
        result = await infer_dynamic_instability_mechanism(moderate)
        assert result["success"] is True

    @pytest.mark.asyncio
    async def test_missing_pdyna_keys_errors(self):
        result = await infer_dynamic_instability_mechanism({})
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_with_migration_barrier(self):
        moderate = {
            "octahedral_tilting": {"mean_tilt_angle_deg": 12.0, "max_tilt_angle_deg": 20.0},
            "a_site_orientation": {"orientation_order_parameter_S2": 0.4, "relaxation_time_ps": 4.0},
        }
        result = await infer_dynamic_instability_mechanism(
            moderate, migration_barrier_eV=0.25
        )
        assert result["success"] is True
        assert result["data"]["risk_score"] > 0.3
        assert any("migration" in f.lower() for f in result["data"]["risk_factors"])


# =============================================================================
# Tool 14: build_mechanism_evidence_table
# =============================================================================

class TestBuildMechanismEvidenceTable:
    @pytest.mark.asyncio
    async def test_supported_claims(self):
        claims = [
            {"claim": "Ion migration causes J-V hysteresis"},
            {"claim": "Interface recombination is SRH-type"},
        ]
        evidence = [
            {"source_name": "DFT NEB", "data": {"activation_energy_eV": 0.32}, "reliability": "high"},
            {"source_name": "IonMonger sim", "data": {"hysteresis_index_percent": 7.9}, "reliability": "medium"},
            {"source_name": "TRPL", "data": {"tau1_ns": 5.0, "tau2_ns": 50.0}, "reliability": "medium"},
        ]
        result = await build_mechanism_evidence_table(claims, evidence)
        assert result["success"] is True
        assert len(result["data"]["evidence_table"]) == 2
        assert any(row["status"] == "supported" for row in result["data"]["evidence_table"])

    @pytest.mark.asyncio
    async def test_unsupported_claim(self):
        claims = [
            {"claim": "Completely novel mechanism without any evidence"},
        ]
        evidence = [
            {"source_name": "DFT NEB", "data": {"activation_energy_eV": 0.32}, "reliability": "high"},
        ]
        result = await build_mechanism_evidence_table(claims, evidence)
        assert result["success"] is True
        assert len(result["data"]["unsupported_claims"]) == 1

    @pytest.mark.asyncio
    async def test_empty_claims_errors(self):
        result = await build_mechanism_evidence_table([], [])
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_no_evidence_returns_high_risk(self):
        claims = [{"claim": "Some claim"}]
        result = await build_mechanism_evidence_table(claims, [])
        assert result["success"] is True
        assert result["data"]["overclaiming_risk"] == "high — no evidence provided"

    @pytest.mark.asyncio
    async def test_overclaiming_risk(self):
        claims = [{"claim": f"Claim {i}"} for i in range(5)]
        evidence = [
            {"source_name": "DFT NEB", "data": {"activation_energy_eV": 0.32}, "reliability": "high"},
        ]
        result = await build_mechanism_evidence_table(claims, evidence)
        assert "overclaiming_risk" in result["data"]


# =============================================================================
# Adapter tests
# =============================================================================

class TestAdapters:
    def test_all_adapters_instantiate(self):
        classes = [
            MACEAdapter, PDynAAdapter, AiiDAAdapter,
            IonMongerAdapter, GpvdmAdapter,
            VASPParserAdapter, QuantumEspressoParserAdapter,
        ]
        for cls in classes:
            inst = cls()
            assert inst.tool_name is not None

    def test_mace_adapter_not_available_without_env(self):
        adapter = MACEAdapter(model_path="/nonexistent/model.model")
        assert adapter.is_available is False

    def test_ionmonger_adapter_not_available_without_matlab(self):
        adapter = IonMongerAdapter()
        assert adapter.is_available is False

    def test_adapter_stub_raises_not_implemented(self):
        adapter = MACEAdapter()
        with pytest.raises(NotImplementedError):
            adapter.load_model()

    def test_vasp_adapter_raises_without_dir(self):
        adapter = VASPParserAdapter()
        with pytest.raises(ValueError):
            adapter.parse_scf()

    def test_get_adapter_factory(self):
        for name in ["mace", "pdyna", "aiida", "ionmonger", "gpvdm", "vasp_parser", "qe_parser"]:
            adapter = get_adapter(name)
            assert adapter is not None
            assert isinstance(adapter, BaseAdapter)

    def test_get_adapter_unknown_errors(self):
        with pytest.raises(KeyError):
            get_adapter("nonexistent")

    def test_list_adapters(self):
        adapters = list_adapters()
        assert len(adapters) == 7
        for name in ["mace", "pdyna", "aiida", "ionmonger", "gpvdm", "vasp_parser", "qe_parser"]:
            assert name in adapters
            assert "is_available" in adapters[name]


# =============================================================================
# Integration: full workflow chain
# =============================================================================

class TestFullWorkflowIntegration:
    @pytest.mark.asyncio
    async def test_chain_1_md_to_pdyna_to_instability(self):
        """Workflow 1: MLFF-MD → PDynA → dynamic instability inference"""
        # 1. Run mock MD
        md_result = await run_mace_md_mock("CsPbI3", temperature_K=350, time_ps=10)
        assert md_result["success"]
        traj_id = md_result["data"]["trajectory_id"]

        # 2. Load trajectory
        load_result = await load_md_trajectory(traj_id)
        assert load_result["success"]

        # 3. PDynA analysis
        pdyna_result = await analyze_pdyna_descriptors_mock(traj_id, "ABX3")
        assert pdyna_result["success"]

        # 4. Compute octahedral tilting from bond angles
        tilting_result = await compute_octahedral_tilting(
            [180.0 - pdyna_result["data"]["octahedral_tilting"]["mean_tilt_angle_deg"],
             180.0 + pdyna_result["data"]["octahedral_tilting"]["mean_tilt_angle_deg"] * 0.5]
        )
        assert tilting_result["success"]

        # 5. Infer instability
        instability_result = await infer_dynamic_instability_mechanism(
            pdyna_result["data"],
            migration_barrier_eV=0.32,
            temperature_K=350,
        )
        assert instability_result["success"]
        assert "instability_risk" in instability_result["data"]

    @pytest.mark.asyncio
    async def test_chain_2_defect_to_ionmonger_to_hysteresis(self):
        """Workflow 2: DFT defect → IonMonger → hysteresis analysis"""
        # 1. Compute defect formation energy
        defect_result = await compute_defect_formation_energy(
            defect_total_energy=-495.5,
            pristine_total_energy=-500.0,
            chemical_potentials={"I": -1.5},
            charge_state=-1,
            fermi_level=0.3,
        )
        assert defect_result["success"]

        # 2. Compute migration barrier
        barrier_result = await compute_migration_barrier(
            [-500.0, -499.68, -499.75, -499.9], "I-"
        )
        assert barrier_result["success"]

        # 3. Build IonMonger input
        stack_input = await build_ionmonger_input(
            ["FTO", "TiO2", "MAPbI3", "Spiro-OMeTAD", "Au"],
            1e15, 1e-12, 1e18,
        )
        assert stack_input["success"]

        # 4. Run mock IonMonger
        sim_result = await run_ionmonger_simulation_mock(
            stack_input["data"]["simulator_input"], "JV"
        )
        assert sim_result["success"]

        # 5. Parse hysteresis
        hist_result = await parse_hysteresis_curve(
            forward_metrics={
                "pce": sim_result["data"]["pce_fwd_percent"],
                "jsc": 24.5, "voc": 1.12, "ff": 78.3,
            },
            reverse_metrics={
                "pce": sim_result["data"]["pce_fwd_percent"] - 1.7,
                "jsc": 24.5, "voc": 1.08, "ff": 68.8,
            },
        )
        assert hist_result["success"]
        assert hist_result["data"]["hysteresis_index_percent"] > 0

    @pytest.mark.asyncio
    async def test_chain_3_band_alignment_to_recombination_mechanism(self):
        """Workflow 3: DFT band alignment → TRPL → EIS → JV → mechanism inference"""
        # 1. Band alignment
        band_result = await compute_band_alignment(
            perovskite_vbm=-5.43,
            perovskite_cbm=-3.88,
            contact_work_function=-4.0,
            contact_type="ETL",
        )
        assert band_result["success"]

        # 2. Infer recombination mechanism
        mechanism_result = await infer_interface_recombination_mechanism(
            band_alignment=band_result["data"],
            trpl_results={"tau1_ns": 12.0, "tau2_ns": 85.0},
            eis_results={"recombination_resistance_ohm": 120.0},
            jv_results={"voc_v": 1.08, "ideality_factor": 2.1},
        )
        assert mechanism_result["success"]
        assert mechanism_result["data"]["confidence"] in ("high", "moderate")

    @pytest.mark.asyncio
    async def test_chain_4_full_evidence_table(self):
        """Workflow 4: All evidence → publication-ready evidence table"""
        evidence = [
            {"source_name": "DFT NEB", "data": {"activation_energy_eV": 0.32}, "reliability": "high"},
            {"source_name": "IonMonger sim", "data": {"hysteresis_index_percent": 7.9}, "reliability": "medium"},
            {"source_name": "EIS", "data": {"recombination_resistance_ohm": 120}, "reliability": "medium"},
            {"source_name": "TRPL", "data": {"tau1_ns": 12, "tau2_ns": 85}, "reliability": "medium"},
            {"source_name": "PDynA", "data": {"octahedral_tilting": {"mean_tilt_angle_deg": 13.5}}, "reliability": "high"},
            {"source_name": "DFT band alignment", "data": {"favorable": True}, "reliability": "high"},
        ]
        claims = [
            {"claim": "Ion migration causes J-V hysteresis"},
            {"claim": "A-site cation rotation stabilizes cubic phase"},
            {"claim": "Interface recombination dominates at ETL/perovskite"},
        ]
        result = await build_mechanism_evidence_table(claims, evidence)
        assert result["success"] is True
        assert len(result["data"]["evidence_table"]) == 3
        supported = sum(1 for r in result["data"]["evidence_table"] if r["status"] == "supported")
        assert supported >= 2
