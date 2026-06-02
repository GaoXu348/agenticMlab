"""Tests for Characterization & Prediction MCP Tools (19 tools).

Covers all four workflows:
  1. PL video → features → PCE prediction → process window
  2. SEM → segmentation → grain/pinhole → morphology score
  3. J-V / EQE / Stability curves
  4. Device records → featurization → ML prediction → explanation

Numerical assertions on real-calculation tools. Mock tools must have status='mock_only'.
Edge cases: length mismatch, empty inputs, invalid values.
"""

from __future__ import annotations

import pytest

from perovskite_mcp.tools.characterization_prediction import (
    analyze_hysteresis,
    analyze_stability_curve,
    compute_grain_size_distribution_mock,
    compute_pinhole_density,
    compute_xai_attribution_mock,
    explain_prediction_mock,
    extract_temporal_pl_features_mock,
    featurize_device_record,
    integrate_eqe_spectrum,
    load_pl_video_metadata,
    parse_jv_curve,
    predict_device_property_mock,
    predict_pce_from_pl_video_mock,
    quantify_phase_fraction,
    recommend_process_window,
    score_film_morphology,
    segment_sem_image_mock,
    train_property_model_mock,
    validate_device_claim,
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
# Workflow 1: PL video → features → PCE prediction → process window
# =============================================================================


class TestLoadPLVideoMetadata:
    """Tool 1: load_pl_video_metadata"""

    async def test_valid_path_returns_metadata(self):
        result = await load_pl_video_metadata(video_path="video-default-001")
        data = _assert_success(result, "load_pl_video_metadata")
        assert "video_id" in data
        assert data["video_id"].startswith("pl-video-")
        assert data["fps"] == 2.0
        assert data["frame_count"] == 3600
        assert data["wavelength_nm"] == 780
        _assert_mock_only(data)

    async def test_custom_fps_override(self):
        result = await load_pl_video_metadata(video_path="video-default-001", fps=5.0)
        data = _assert_success(result, "load_pl_video_metadata")
        assert data["fps"] == 5.0

    async def test_empty_path_fails(self):
        result = await load_pl_video_metadata(video_path="")
        _assert_error(result, "load_pl_video_metadata")

    async def test_negative_fps_fails(self):
        result = await load_pl_video_metadata(video_path="test", fps=-1)
        _assert_error(result, "load_pl_video_metadata")

    async def test_warnings_present(self):
        result = await load_pl_video_metadata(video_path="test")
        assert len(result["warnings"]) > 0
        assert any("mock" in w.lower() for w in result["warnings"])

    async def test_next_actions_includes_feature_extraction(self):
        result = await load_pl_video_metadata(video_path="test")
        data = _assert_success(result, "load_pl_video_metadata")
        assert any("extract_temporal_pl_features_mock" in a for a in result["next_actions"])


class TestExtractTemporalPLFeaturesMock:
    """Tool 2: extract_temporal_pl_features_mock"""

    async def test_valid_video_id_returns_features(self):
        result = await extract_temporal_pl_features_mock(video_id="test-video")
        data = _assert_success(result, "extract_temporal_pl_features_mock")
        assert data["nucleation_onset_time_s"] == 2.3
        assert data["crystallization_rate"] == 0.45
        assert data["spatial_uniformity_score"] == 0.78
        _assert_mock_only(data)

    async def test_empty_video_id_fails(self):
        result = await extract_temporal_pl_features_mock(video_id="")
        _assert_error(result, "extract_temporal_pl_features_mock")

    async def test_with_regions(self):
        result = await extract_temporal_pl_features_mock(
            video_id="test", regions=["center", "edge", "corner"]
        )
        data = _assert_success(result, "extract_temporal_pl_features_mock")
        assert data["regions_analyzed"] == ["center", "edge", "corner"]
        assert "region_features" in data
        assert len(data["region_features"]) == 3
        for r in ["center", "edge", "corner"]:
            assert r in data["region_features"]
            assert "mean_pl_intensity" in data["region_features"][r]

    async def test_next_actions_includes_pce_prediction(self):
        result = await extract_temporal_pl_features_mock(video_id="test")
        assert any("predict_pce_from_pl_video_mock" in a for a in result["next_actions"])


class TestPredictPCEFromPLVideoMock:
    """Tool 3: predict_pce_from_pl_video_mock"""

    async def test_with_default_features(self):
        features = {
            "spatial_uniformity_score": 0.78,
            "nucleation_onset_time_s": 2.3,
            "pl_decay_slope": -0.032,
        }
        result = await predict_pce_from_pl_video_mock(pl_features=features)
        data = _assert_success(result, "predict_pce_from_pl_video_mock")
        assert "predicted_pce_percent" in data
        assert 5.0 <= data["predicted_pce_percent"] <= 26.0
        assert "uncertainty_percent" in data
        _assert_mock_only(data)

    async def test_high_uniformity_gives_higher_pce(self):
        low = await predict_pce_from_pl_video_mock(
            pl_features={"spatial_uniformity_score": 0.3, "nucleation_onset_time_s": 5.0, "pl_decay_slope": -0.01}
        )
        high = await predict_pce_from_pl_video_mock(
            pl_features={"spatial_uniformity_score": 0.95, "nucleation_onset_time_s": 1.0, "pl_decay_slope": -0.05}
        )
        low_pce = _assert_success(low, "predict_pce_from_pl_video_mock")["predicted_pce_percent"]
        high_pce = _assert_success(high, "predict_pce_from_pl_video_mock")["predicted_pce_percent"]
        assert high_pce > low_pce, f"Expected higher uniformity → higher PCE, got {low_pce} vs {high_pce}"

    async def test_empty_features_fails(self):
        result = await predict_pce_from_pl_video_mock(pl_features={})
        _assert_error(result, "predict_pce_from_pl_video_mock")


class TestComputeXAIAttributionMock:
    """Tool 4: compute_xai_attribution_mock"""

    async def test_default_attribution(self):
        result = await compute_xai_attribution_mock()
        data = _assert_success(result, "compute_xai_attribution_mock")
        assert "model_id" in data
        assert data["model_id"].startswith("xai-model-")
        assert "attribution_map_summary" in data
        attr = data["attribution_map_summary"]
        assert "spatial_uniformity_score" in attr
        assert "nucleation_onset_time_s" in attr
        # Attributions should sum to ~1.0
        total = sum(attr.values())
        assert 0.9 <= total <= 1.1, f"Attribution sum {total} not near 1.0"
        _assert_mock_only(data)

    async def test_custom_model_id(self):
        result = await compute_xai_attribution_mock(model_id="my-model")
        data = _assert_success(result, "compute_xai_attribution_mock")
        assert data["model_id"] == "my-model"

    async def test_important_time_windows_present(self):
        result = await compute_xai_attribution_mock()
        data = _assert_success(result, "compute_xai_attribution_mock")
        assert len(data["important_time_windows"]) == 3
        windows = data["important_time_windows"]
        assert windows[0]["label"] == "nucleation"


class TestRecommendProcessWindow:
    """Tool 5: recommend_process_window — real rule-based logic"""

    async def test_low_uniformity_early_antisolvent(self):
        summary = {"spatial_uniformity_score": 0.4, "perovskite_fraction": 0.75, "pinhole_density_per_um2": 0.01}
        pv = {"antisolvent_delay_s": [5, 15], "annealing_temp_C": [100, 150]}
        result = await recommend_process_window(characterization_summary=summary, process_variables=pv)
        data = _assert_success(result, "recommend_process_window")
        assert "antisolvent_delay_s" in data["recommended_window"]
        rec = data["recommended_window"]["antisolvent_delay_s"]
        assert rec[0] == 5
        assert rec[1] < 15  # early window
        assert "earlier antisolvent" in data["rationale"].lower()

    async def test_good_uniformity_wide_window(self):
        summary = {"spatial_uniformity_score": 0.85, "perovskite_fraction": 0.80, "pinhole_density_per_um2": 0.005}
        pv = {"antisolvent_delay_s": [5, 15], "annealing_temp_C": [100, 150]}
        result = await recommend_process_window(characterization_summary=summary, process_variables=pv)
        data = _assert_success(result, "recommend_process_window")
        assert "wider antisolvent" in data["rationale"].lower()

    async def test_low_perovskite_fraction_higher_annealing(self):
        summary = {"spatial_uniformity_score": 0.6, "perovskite_fraction": 0.55, "pinhole_density_per_um2": 0.01}
        pv = {"annealing_temp_C": [100, 150]}
        result = await recommend_process_window(characterization_summary=summary, process_variables=pv)
        data = _assert_success(result, "recommend_process_window")
        assert "increase annealing" in data["rationale"].lower()

    async def test_high_pinhole_risk_warning(self):
        summary = {"spatial_uniformity_score": 0.6, "perovskite_fraction": 0.75, "pinhole_density_per_um2": 0.08}
        pv = {"antisolvent_delay_s": [5, 15]}
        result = await recommend_process_window(characterization_summary=summary, process_variables=pv)
        assert len(result["warnings"]) > 0
        assert any("pinhole" in w.lower() for w in result["warnings"])

    async def test_empty_summary_fails(self):
        result = await recommend_process_window(characterization_summary={}, process_variables={"x": [1, 2]})
        _assert_error(result, "recommend_process_window")

    async def test_empty_process_variables_fails(self):
        result = await recommend_process_window(characterization_summary={"x": 1}, process_variables={})
        _assert_error(result, "recommend_process_window")


# =============================================================================
# Workflow 2: SEM → segmentation → grain/pinhole → morphology score
# =============================================================================


class TestSegmentSEMImageMock:
    """Tool 6: segment_sem_image_mock"""

    async def test_valid_image_path(self):
        result = await segment_sem_image_mock(image_path="sem_001.tif")
        data = _assert_success(result, "segment_sem_image_mock")
        assert data["segmentation_id"].startswith("seg-")
        assert "class_area_fraction" in data
        fracs = data["class_area_fraction"]
        assert "perovskite" in fracs
        assert fracs["perovskite"] == 0.72
        _assert_mock_only(data)

    async def test_empty_image_path_fails(self):
        result = await segment_sem_image_mock(image_path="")
        _assert_error(result, "segment_sem_image_mock")

    async def test_custom_classes(self):
        result = await segment_sem_image_mock(image_path="test", classes=["perovskite", "PbI2"])
        data = _assert_success(result, "segment_sem_image_mock")
        fracs = data["class_area_fraction"]
        assert set(fracs.keys()) == {"perovskite", "PbI2"}
        # Fractions should be renormalized to sum to 1
        total = sum(fracs.values())
        assert abs(total - 1.0) < 0.01

    async def test_next_actions_include_downstream_tools(self):
        result = await segment_sem_image_mock(image_path="test")
        next_actions = result["next_actions"]
        assert any("quantify_phase_fraction" in a for a in next_actions)
        assert any("compute_grain_size_distribution_mock" in a for a in next_actions)
        assert any("compute_pinhole_density" in a for a in next_actions)


class TestQuantifyPhaseFraction:
    """Tool 7: quantify_phase_fraction — real calculation"""

    async def test_high_quality_film(self):
        seg = {"class_area_fraction": {"perovskite": 0.92, "PbI2": 0.05, "pinhole": 0.03}}
        result = await quantify_phase_fraction(segmentation_result=seg)
        data = _assert_success(result, "quantify_phase_fraction")
        assert data["perovskite_fraction"] == 0.92
        assert data["defect_fraction"] == 0.08
        assert "High-quality" in data["interpretation"]

    async def test_moderate_film(self):
        seg = {"class_area_fraction": {"perovskite": 0.72, "PbI2": 0.15, "pinhole": 0.05}}
        result = await quantify_phase_fraction(segmentation_result=seg)
        data = _assert_success(result, "quantify_phase_fraction")
        assert data["perovskite_fraction"] == 0.72
        assert "moderate" in data["interpretation"].lower() or "Adequate" in data["interpretation"]

    async def test_poor_film(self):
        seg = {"class_area_fraction": {"perovskite": 0.45, "PbI2": 0.30, "pinhole": 0.10}}
        result = await quantify_phase_fraction(segmentation_result=seg)
        data = _assert_success(result, "quantify_phase_fraction")
        assert "Poor" in data["interpretation"] or "Significant" in data["interpretation"]

    async def test_missing_area_fraction_fails(self):
        result = await quantify_phase_fraction(segmentation_result={"other": 1})
        _assert_error(result, "quantify_phase_fraction")


class TestComputeGrainSizeDistributionMock:
    """Tool 8: compute_grain_size_distribution_mock"""

    async def test_valid_segmentation_id(self):
        result = await compute_grain_size_distribution_mock(segmentation_id="seg-abc123")
        data = _assert_success(result, "compute_grain_size_distribution_mock")
        assert data["mean_grain_size_nm"] == 420
        assert data["median_grain_size_nm"] == 380
        assert data["grain_count"] == 87
        assert data["min_grain_size_nm"] == 80
        assert data["max_grain_size_nm"] == 1200
        _assert_mock_only(data)

    async def test_empty_segmentation_id_fails(self):
        result = await compute_grain_size_distribution_mock(segmentation_id="")
        _assert_error(result, "compute_grain_size_distribution_mock")

    async def test_mean_greater_than_min(self):
        result = await compute_grain_size_distribution_mock(segmentation_id="test")
        data = _assert_success(result, "compute_grain_size_distribution_mock")
        assert data["mean_grain_size_nm"] > data["min_grain_size_nm"]
        assert data["max_grain_size_nm"] > data["mean_grain_size_nm"]


class TestComputePinholeDensity:
    """Tool 9: compute_pinhole_density — real calculation"""

    async def test_low_pinhole_density(self):
        result = await compute_pinhole_density(
            class_area_fraction={"pinhole": 0.005, "perovskite": 0.9},
            image_area_um2=100.0,
        )
        data = _assert_success(result, "compute_pinhole_density")
        assert data["pinhole_area_fraction"] == 0.005
        assert "negligible" in data["severity"]
        # Numerical: pinhole_density = 0.005 * 100 = 0.5 per um2
        assert data["pinhole_density_per_um2"] == pytest.approx(0.5, abs=0.01)

    async def test_moderate_pinhole_density(self):
        result = await compute_pinhole_density(
            class_area_fraction={"pinhole": 0.03, "perovskite": 0.8},
            image_area_um2=200.0,
        )
        data = _assert_success(result, "compute_pinhole_density")
        assert data["pinhole_density_per_um2"] == pytest.approx(6.0, abs=0.01)
        assert "low" in data["severity"] or "moderate" in data["severity"]

    async def test_high_pinhole_density(self):
        result = await compute_pinhole_density(
            class_area_fraction={"pinhole": 0.08, "perovskite": 0.7},
            image_area_um2=50.0,
        )
        data = _assert_success(result, "compute_pinhole_density")
        assert data["pinhole_density_per_um2"] == pytest.approx(4.0, abs=0.01)
        assert "high" in data["severity"]

    async def test_severe_pinhole(self):
        result = await compute_pinhole_density(
            class_area_fraction={"pinhole": 0.15},
            image_area_um2=100.0,
        )
        data = _assert_success(result, "compute_pinhole_density")
        assert "severe" in data["severity"]

    async def test_zero_image_area_fails(self):
        result = await compute_pinhole_density(
            class_area_fraction={"pinhole": 0.01},
            image_area_um2=0,
        )
        _assert_error(result, "compute_pinhole_density")

    async def test_negative_image_area_fails(self):
        result = await compute_pinhole_density(
            class_area_fraction={"pinhole": 0.01},
            image_area_um2=-10,
        )
        _assert_error(result, "compute_pinhole_density")

    async def test_empty_area_fraction_fails(self):
        result = await compute_pinhole_density(
            class_area_fraction={},
            image_area_um2=100,
        )
        _assert_error(result, "compute_pinhole_density")

    async def test_estimated_pinhole_count_is_positive(self):
        result = await compute_pinhole_density(
            class_area_fraction={"pinhole": 0.02},
            image_area_um2=100.0,
        )
        data = _assert_success(result, "compute_pinhole_density")
        assert data["estimated_pinhole_count"] >= 1

    async def test_high_density_emits_warning(self):
        result = await compute_pinhole_density(
            class_area_fraction={"pinhole": 0.06},
            image_area_um2=100.0,
        )
        assert len(result["warnings"]) > 0


class TestScoreFilmMorphology:
    """Tool 10: score_film_morphology — real weighted scoring"""

    async def test_good_film_scores_high(self):
        phase = {"perovskite_fraction": 0.90}
        grain = {"mean_grain_size_nm": 450, "std_grain_size_nm": 100}
        pinhole = {"severity": "negligible — excellent film coverage"}
        result = await score_film_morphology(
            phase_fraction=phase, grain_statistics=grain, pinhole_metrics=pinhole
        )
        data = _assert_success(result, "score_film_morphology")
        assert data["morphology_score"] >= 70

    async def test_poor_film_scores_low(self):
        phase = {"perovskite_fraction": 0.55}
        grain = {"mean_grain_size_nm": 120, "std_grain_size_nm": 250}
        pinhole = {"severity": "severe"}
        result = await score_film_morphology(
            phase_fraction=phase, grain_statistics=grain, pinhole_metrics=pinhole
        )
        data = _assert_success(result, "score_film_morphology")
        assert data["morphology_score"] < 60

    async def test_component_scores_summary(self):
        phase = {"perovskite_fraction": 0.75}
        grain = {"mean_grain_size_nm": 350, "std_grain_size_nm": 150}
        pinhole = {"severity": "moderate — may cause shunt paths and reduced Voc"}
        result = await score_film_morphology(
            phase_fraction=phase, grain_statistics=grain, pinhole_metrics=pinhole
        )
        data = _assert_success(result, "score_film_morphology")
        assert "component_scores" in data
        cs = data["component_scores"]
        assert "phase_purity" in cs
        assert "grain_size" in cs
        assert "grain_uniformity" in cs
        assert "pinhole_coverage" in cs

    async def test_missing_input_fails(self):
        result = await score_film_morphology(
            phase_fraction={}, grain_statistics={}, pinhole_metrics={}
        )
        _assert_error(result, "score_film_morphology")

    async def test_improvement_suggestions_when_needed(self):
        phase = {"perovskite_fraction": 0.60}
        grain = {"mean_grain_size_nm": 150, "std_grain_size_nm": 200}
        pinhole = {"severity": "high — significant shunt risk, recommend process revision"}
        result = await score_film_morphology(
            phase_fraction=phase, grain_statistics=grain, pinhole_metrics=pinhole
        )
        data = _assert_success(result, "score_film_morphology")
        assert len(data["improvement_suggestions"]) > 0


# =============================================================================
# Workflow 3: J–V / EQE / Stability curves
# =============================================================================


class TestParseJVCurve:
    """Tool 11: parse_jv_curve — real calculation"""

    # Standard forward-scan JV curve for a 23% PCE device
    JV_V = [0.0, 0.2, 0.4, 0.6, 0.8, 0.9, 1.0, 1.05, 1.08, 1.10, 1.12]
    JV_J = [-25.0, -24.9, -24.8, -24.5, -23.0, -20.0, -12.0, -5.0, -1.0, 0.5, 2.0]

    async def test_valid_jv_curve(self):
        result = await parse_jv_curve(
            voltage_V=self.JV_V,
            current_density_mA_cm2=self.JV_J,
            light_intensity_mW_cm2=100.0,
        )
        data = _assert_success(result, "parse_jv_curve")
        # Voc should be near 1.09 V (where J crosses zero between 1.08 and 1.10)
        assert 1.07 <= data["Voc_V"] <= 1.10
        # Jsc should be near 25 mA/cm2 (|J| at V=0)
        assert data["Jsc_mA_cm2"] == pytest.approx(25.0, abs=0.5)
        # FF should be reasonable
        assert 60 <= data["FF_percent"] <= 90
        # PCE = Jsc * Voc * FF / Pin (all in native units)
        # Jsc≈25, Voc≈1.09, FF≈80, Pin=100 => PCE≈21.8%
        assert 18 <= data["PCE_percent"] <= 26
        assert data["n_points"] == len(self.JV_V)

    async def test_length_mismatch_fails(self):
        result = await parse_jv_curve(
            voltage_V=[0.0, 0.5, 1.0],
            current_density_mA_cm2=[-25.0, -20.0],
            light_intensity_mW_cm2=100.0,
        )
        err = _assert_error(result, "parse_jv_curve")
        assert "mismatch" in err.lower()

    async def test_too_few_points_fails(self):
        result = await parse_jv_curve(
            voltage_V=[0.0, 1.0],
            current_density_mA_cm2=[-25.0, 0.0],
            light_intensity_mW_cm2=100.0,
        )
        _assert_error(result, "parse_jv_curve")

    async def test_zero_light_intensity_fails(self):
        result = await parse_jv_curve(
            voltage_V=[0.0, 0.5, 1.0, 1.5, 2.0],
            current_density_mA_cm2=[-20.0, -19.0, -15.0, -5.0, 5.0],
            light_intensity_mW_cm2=0,
        )
        _assert_error(result, "parse_jv_curve")

    async def test_negative_light_intensity_fails(self):
        result = await parse_jv_curve(
            voltage_V=[0.0, 0.5, 1.0, 1.5, 2.0],
            current_density_mA_cm2=[-20.0, -19.0, -15.0, -5.0, 5.0],
            light_intensity_mW_cm2=-100,
        )
        _assert_error(result, "parse_jv_curve")

    async def test_empty_voltage_fails(self):
        result = await parse_jv_curve(
            voltage_V=[],
            current_density_mA_cm2=[-25.0],
            light_intensity_mW_cm2=100.0,
        )
        _assert_error(result, "parse_jv_curve")

    async def test_max_power_point_correct(self):
        result = await parse_jv_curve(
            voltage_V=self.JV_V,
            current_density_mA_cm2=self.JV_J,
        )
        data = _assert_success(result, "parse_jv_curve")
        mpp = data["max_power_point"]
        assert "V_mpp_V" in mpp
        assert "J_mpp_mA_cm2" in mpp
        assert "P_max_mW_cm2" in mpp
        # P_max should be positive
        assert mpp["P_max_mW_cm2"] > 0

    async def test_no_crossing_jv(self):
        """JV with all negative current — no J=0 crossing."""
        result = await parse_jv_curve(
            voltage_V=[0.0, 0.2, 0.4, 0.6, 0.8],
            current_density_mA_cm2=[-20.0, -19.0, -18.0, -17.0, -16.0],
        )
        data = _assert_success(result, "parse_jv_curve")
        assert data["Voc_V"] > 0  # Should approximate
        # A warning should be emitted about no crossing
        assert any("crossing" in w.lower() for w in result["warnings"])


class TestAnalyzeHysteresis:
    """Tool 12: analyze_hysteresis — real calculation"""

    async def test_significant_hysteresis(self):
        fwd = {"pce": 21.5, "jsc": 24.5, "voc": 1.12, "ff": 78.3}
        rev = {"pce": 19.0, "jsc": 24.5, "voc": 1.08, "ff": 68.8}
        result = await analyze_hysteresis(forward_metrics=fwd, reverse_metrics=rev)
        data = _assert_success(result, "analyze_hysteresis")
        # HI = |21.5 - 19.0| / 21.5 * 100 ≈ 11.63%
        assert 10 <= data["hysteresis_index_percent"] <= 13
        assert data["severity"] == "significant"

    async def test_negligible_hysteresis(self):
        fwd = {"pce": 20.0, "jsc": 24.0, "voc": 1.10, "ff": 76.0}
        rev = {"pce": 19.8, "jsc": 24.1, "voc": 1.10, "ff": 74.7}
        result = await analyze_hysteresis(forward_metrics=fwd, reverse_metrics=rev)
        data = _assert_success(result, "analyze_hysteresis")
        # HI = 0.2 / 20.0 * 100 = 1.0%
        assert data["hysteresis_index_percent"] < 2.0
        assert data["severity"] == "negligible"

    async def test_mild_hysteresis(self):
        fwd = {"pce": 20.0, "jsc": 24.0, "voc": 1.10, "ff": 76.0}
        rev = {"pce": 19.2, "jsc": 24.0, "voc": 1.10, "ff": 73.0}
        result = await analyze_hysteresis(forward_metrics=fwd, reverse_metrics=rev)
        data = _assert_success(result, "analyze_hysteresis")
        # HI = 0.8 / 20.0 = 4.0%
        assert 2.0 <= data["hysteresis_index_percent"] < 5.0
        assert data["severity"] == "mild"

    async def test_severe_hysteresis(self):
        fwd = {"pce": 22.0, "jsc": 25.0, "voc": 1.15, "ff": 77.0}
        rev = {"pce": 17.0, "jsc": 25.0, "voc": 1.05, "ff": 65.0}
        result = await analyze_hysteresis(forward_metrics=fwd, reverse_metrics=rev)
        data = _assert_success(result, "analyze_hysteresis")
        # HI = 5.0/22.0 = 22.7%
        assert data["hysteresis_index_percent"] >= 15.0
        assert data["severity"] == "severe"

    async def test_missing_metric_fails(self):
        fwd = {"pce": 20.0, "jsc": 24.0}  # missing voc, ff
        rev = {"pce": 19.0, "jsc": 24.0, "voc": 1.08, "ff": 68.8}
        result = await analyze_hysteresis(forward_metrics=fwd, reverse_metrics=rev)
        _assert_error(result, "analyze_hysteresis")

    async def test_zero_pce_fails(self):
        fwd = {"pce": 0.0, "jsc": 0.0, "voc": 0.0, "ff": 0.0}
        rev = {"pce": 0.0, "jsc": 0.0, "voc": 0.0, "ff": 0.0}
        result = await analyze_hysteresis(forward_metrics=fwd, reverse_metrics=rev)
        _assert_error(result, "analyze_hysteresis")

    async def test_delta_pce_is_absolute_difference(self):
        fwd = {"pce": 21.5, "jsc": 24.5, "voc": 1.12, "ff": 78.3}
        rev = {"pce": 19.0, "jsc": 24.5, "voc": 1.08, "ff": 68.8}
        result = await analyze_hysteresis(forward_metrics=fwd, reverse_metrics=rev)
        data = _assert_success(result, "analyze_hysteresis")
        assert data["delta_pce_percent"] == pytest.approx(2.5, abs=0.1)


class TestIntegrateEQESpectrum:
    """Tool 13: integrate_eqe_spectrum — real calculation (trapezoidal integration)"""

    async def test_valid_eqe_spectrum(self):
        wl = [300, 400, 500, 600, 700, 800]
        eqe = [5.0, 40.0, 80.0, 85.0, 60.0, 10.0]
        result = await integrate_eqe_spectrum(wavelength_nm=wl, eqe_percent=eqe)
        data = _assert_success(result, "integrate_eqe_spectrum")
        assert data["integrated_Jsc_mA_cm2"] > 0
        assert data["spectrum"] == "AM1.5G_mock"
        assert data["n_points"] == 6

    async def test_length_mismatch_fails(self):
        result = await integrate_eqe_spectrum(
            wavelength_nm=[300, 500, 800],
            eqe_percent=[80, 60],
        )
        err = _assert_error(result, "integrate_eqe_spectrum")
        assert "mismatch" in err.lower()

    async def test_eqe_out_of_range_fails(self):
        result = await integrate_eqe_spectrum(
            wavelength_nm=[300, 500, 800],
            eqe_percent=[50, 120, 60],  # 120 > 100
        )
        _assert_error(result, "integrate_eqe_spectrum")

    async def test_negative_eqe_fails(self):
        result = await integrate_eqe_spectrum(
            wavelength_nm=[300, 500, 800],
            eqe_percent=[50, -10, 60],
        )
        _assert_error(result, "integrate_eqe_spectrum")

    async def test_negative_wavelength_fails(self):
        result = await integrate_eqe_spectrum(
            wavelength_nm=[300, -500, 800],
            eqe_percent=[50, 80, 60],
        )
        _assert_error(result, "integrate_eqe_spectrum")

    async def test_empty_inputs_fail(self):
        result = await integrate_eqe_spectrum(wavelength_nm=[], eqe_percent=[])
        _assert_error(result, "integrate_eqe_spectrum")

    async def test_mock_spectrum_warning(self):
        wl = [400, 500, 600]
        eqe = [50, 80, 70]
        result = await integrate_eqe_spectrum(wavelength_nm=wl, eqe_percent=eqe)
        assert any("mock" in w.lower() for w in result["warnings"])

    async def test_higher_eqe_gives_higher_jsc(self):
        wl = [400, 500, 600, 700]
        low_eqe = [10, 15, 20, 10]
        high_eqe = [80, 90, 85, 70]
        low = await integrate_eqe_spectrum(wavelength_nm=wl, eqe_percent=low_eqe)
        high = await integrate_eqe_spectrum(wavelength_nm=wl, eqe_percent=high_eqe)
        low_jsc = _assert_success(low, "integrate_eqe_spectrum")["integrated_Jsc_mA_cm2"]
        high_jsc = _assert_success(high, "integrate_eqe_spectrum")["integrated_Jsc_mA_cm2"]
        assert high_jsc > low_jsc


class TestAnalyzeStabilityCurve:
    """Tool 14: analyze_stability_curve — real calculation"""

    # Degradation data: PCE drops from 1.0 to 0.70 over 2000h
    STAB_TIME = [0, 200, 500, 800, 1000, 1500, 2000]
    STAB_PCE = [1.00, 0.98, 0.95, 0.90, 0.87, 0.79, 0.70]

    async def test_stability_metrics(self):
        result = await analyze_stability_curve(
            time_h=self.STAB_TIME,
            normalized_pce=self.STAB_PCE,
            condition="MPP_85C",
        )
        data = _assert_success(result, "analyze_stability_curve")
        # T80: time when PCE drops to 0.80 — interpolated between 1000h (0.87) and 1500h (0.79)
        assert data["T80_h"] is not None
        assert 1400 <= data["T80_h"] <= 1450, f"T80 = {data['T80_h']}h, expected ~1437h"
        # T90: time when PCE drops to 0.90 — near 800h
        assert data["T90_h"] is not None
        assert 700 <= data["T90_h"] <= 900, f"T90 = {data['T90_h']}h, expected 700-900h"
        # Degradation rate should be positive (degradation)
        assert data["degradation_rate_percent_per_h"] > 0
        assert data["condition"] == "MPP_85C"
        assert data["n_points"] == 7

    async def test_t80_not_reached(self):
        """Data that never drops below 0.85 → T80 is None."""
        result = await analyze_stability_curve(
            time_h=[0, 100, 200, 300],
            normalized_pce=[1.0, 0.95, 0.92, 0.88],
            condition="dark_storage",
        )
        data = _assert_success(result, "analyze_stability_curve")
        assert data["T80_h"] is None
        assert any("T80" in w for w in result["warnings"])

    async def test_length_mismatch_fails(self):
        result = await analyze_stability_curve(
            time_h=[0, 100, 200],
            normalized_pce=[1.0, 0.9],
            condition="test",
        )
        err = _assert_error(result, "analyze_stability_curve")
        assert "mismatch" in err.lower()

    async def test_too_few_points_fails(self):
        result = await analyze_stability_curve(
            time_h=[0, 100],
            normalized_pce=[1.0, 0.9],
            condition="test",
        )
        _assert_error(result, "analyze_stability_curve")

    async def test_pce_out_of_range_fails(self):
        result = await analyze_stability_curve(
            time_h=[0, 100, 200, 300],
            normalized_pce=[1.0, 0.9, 2.0, 0.8],  # 2.0 > 1.5
            condition="test",
        )
        _assert_error(result, "analyze_stability_curve")

    async def test_negative_pce_fails(self):
        result = await analyze_stability_curve(
            time_h=[0, 100, 200, 300],
            normalized_pce=[1.0, 0.9, 0.8, -0.1],
            condition="test",
        )
        _assert_error(result, "analyze_stability_curve")

    async def test_empty_inputs_fail(self):
        result = await analyze_stability_curve(time_h=[], normalized_pce=[], condition="test")
        _assert_error(result, "analyze_stability_curve")

    async def test_interpretation_for_moderate_stability(self):
        # Data drops to 0.78 at 400h → T80 ≈ 400h → "Moderate stability"
        result = await analyze_stability_curve(
            time_h=[0, 100, 200, 300, 400, 500],
            normalized_pce=[1.0, 0.92, 0.85, 0.82, 0.78, 0.73],
            condition="MPP_85C",
        )
        data = _assert_success(result, "analyze_stability_curve")
        assert "Moderate stability" in data["interpretation"]

    async def test_excellent_stability(self):
        result = await analyze_stability_curve(
            time_h=[0, 500, 1000, 1500, 2000],
            normalized_pce=[1.0, 0.97, 0.95, 0.88, 0.80],
            condition="ISOS-L-1",
        )
        data = _assert_success(result, "analyze_stability_curve")
        assert data["T80_h"] is not None
        assert data["T80_h"] >= 1000
        assert "Excellent" in data["interpretation"] or "Good" in data["interpretation"]


# =============================================================================
# Workflow 4: Device records → featurization → ML prediction → explanation
# =============================================================================


class TestFeaturizeDeviceRecord:
    """Tool 15: featurize_device_record — real calculation (one-hot encoding)"""

    async def test_one_hot_encoding(self):
        record = {
            "perovskite": "MAPbI3", "etl": "SnO2", "htl": "Spiro-OMeTAD",
            "antisolvent": "chlorobenzene", "annealing_temp_C": 100,
            "annealing_time_min": 30, "absorber_thickness_nm": 500,
        }
        result = await featurize_device_record(device_record=record)
        data = _assert_success(result, "featurize_device_record")
        feats = data["features"]
        # One-hot: perovskite_MAPbI3 should be 1.0
        assert feats["perovskite_MAPbI3"] == 1.0
        assert feats["perovskite_FAPbI3"] == 0.0
        assert feats["etl_SnO2"] == 1.0
        assert feats["antisolvent_chlorobenzene"] == 1.0
        # Normalized numericals
        assert 0 <= feats["annealing_temp_C_norm"] <= 1
        assert 0 <= feats["absorber_thickness_nm_norm"] <= 1

    async def test_different_composition_encoding(self):
        record = {
            "perovskite": "FAPbI3", "etl": "TiO2", "htl": "PTAA",
            "antisolvent": "ethyl_acetate", "annealing_temp_C": 150,
            "annealing_time_min": 20, "absorber_thickness_nm": 450,
        }
        result = await featurize_device_record(device_record=record)
        data = _assert_success(result, "featurize_device_record")
        feats = data["features"]
        assert feats["perovskite_FAPbI3"] == 1.0
        assert feats["perovskite_MAPbI3"] == 0.0
        assert feats["etl_TiO2"] == 1.0
        assert feats["antisolvent_ethyl_acetate"] == 1.0

    async def test_missing_numerical_fields_warning(self):
        record = {"perovskite": "MAPbI3", "etl": "SnO2", "htl": "Spiro-OMeTAD"}
        result = await featurize_device_record(device_record=record)
        data = _assert_success(result, "featurize_device_record")
        assert "missing_fields" in data
        assert len(data["missing_fields"]) > 0
        # Should warn about missing fields
        assert any("missing" in w.lower() for w in result["warnings"])

    async def test_unknown_perovskite_gets_other(self):
        record = {"perovskite": "UnknownX", "etl": "SnO2", "htl": "Spiro-OMeTAD"}
        result = await featurize_device_record(device_record=record)
        data = _assert_success(result, "featurize_device_record")
        feats = data["features"]
        assert feats.get("perovskite_other") == 1.0

    async def test_empty_record_fails(self):
        result = await featurize_device_record(device_record={})
        _assert_error(result, "featurize_device_record")

    async def test_extra_numeric_fields_included(self):
        record = {"perovskite": "MAPbI3", "etl": "SnO2", "htl": "Spiro-OMeTAD", "extra_param": 42.0}
        result = await featurize_device_record(device_record=record)
        data = _assert_success(result, "featurize_device_record")
        assert "extra_param" in data["features"]


class TestTrainPropertyModelMock:
    """Tool 16: train_property_model_mock"""

    async def test_random_forest_pce(self):
        dataset = [{"pce": 21.5}, {"pce": 19.8}, {"pce": 23.1}, {"pce": 20.0}, {"pce": 22.0}]
        result = await train_property_model_mock(
            dataset=dataset, target="PCE", model_type="random_forest"
        )
        data = _assert_success(result, "train_property_model_mock")
        assert data["model_type"] == "random_forest"
        assert data["target"] == "PCE"
        assert data["model_id"].startswith("random_forest-PCE-")
        assert "metrics" in data
        assert data["metrics"]["r2"] > 0.6
        _assert_mock_only(data)

    async def test_xgboost_stability(self):
        dataset = [{"stability_t80_h": 1200}, {"stability_t80_h": 800}]
        result = await train_property_model_mock(
            dataset=dataset, target="stability", model_type="xgboost"
        )
        data = _assert_success(result, "train_property_model_mock")
        assert data["model_type"] == "xgboost"
        assert data["target"] == "stability"
        _assert_mock_only(data)

    async def test_gaussian_process_jsc(self):
        dataset = [{"jsc": 24.5}, {"jsc": 23.1}]
        result = await train_property_model_mock(
            dataset=dataset, target="Jsc", model_type="gaussian_process"
        )
        data = _assert_success(result, "train_property_model_mock")
        assert data["model_type"] == "gaussian_process"
        _assert_mock_only(data)

    async def test_invalid_target_fails(self):
        result = await train_property_model_mock(
            dataset=[{"x": 1}], target="invalid_target", model_type="random_forest"
        )
        _assert_error(result, "train_property_model_mock")

    async def test_invalid_model_type_fails(self):
        result = await train_property_model_mock(
            dataset=[{"x": 1}], target="PCE", model_type="neural_network"
        )
        _assert_error(result, "train_property_model_mock")

    async def test_empty_dataset_fails(self):
        result = await train_property_model_mock(dataset=[], target="PCE")
        _assert_error(result, "train_property_model_mock")

    async def test_larger_dataset_gives_better_metrics(self):
        small = [{"pce": 20}] * 5
        large = [{"pce": 20}] * 50
        r_small = await train_property_model_mock(dataset=small, target="PCE")
        r_large = await train_property_model_mock(dataset=large, target="PCE")
        small_r2 = _assert_success(r_small, "train_property_model_mock")["metrics"]["r2"]
        large_r2 = _assert_success(r_large, "train_property_model_mock")["metrics"]["r2"]
        assert large_r2 > small_r2

    async def test_feature_importance_present(self):
        result = await train_property_model_mock(dataset=[{"pce": 20}], target="PCE")
        data = _assert_success(result, "train_property_model_mock")
        assert len(data["feature_importance"]) == 7

    async def test_next_actions_point_to_prediction(self):
        result = await train_property_model_mock(dataset=[{"pce": 20}], target="PCE")
        assert any("predict_device_property_mock" in a for a in result["next_actions"])


class TestPredictDevicePropertyMock:
    """Tool 17: predict_device_property_mock"""

    async def test_valid_prediction(self):
        result = await predict_device_property_mock(
            model_id="rf-PCE-abc123",
            device_record={"perovskite": "FAPbI3", "etl": "SnO2", "absorber_thickness_nm": 500},
        )
        data = _assert_success(result, "predict_device_property_mock")
        assert data["model_id"] == "rf-PCE-abc123"
        assert "predictions" in data
        pred = data["predictions"]
        assert "PCE_percent" in pred
        assert "Jsc_mA_cm2" in pred
        assert "Voc_V" in pred
        assert "FF_percent" in pred
        assert 5.0 <= pred["PCE_percent"] <= 26.0
        _assert_mock_only(data)

    async def test_fa_perovskite_gives_higher_pce(self):
        ma = await predict_device_property_mock(
            model_id="test", device_record={"perovskite": "MAPbI3", "etl": "TiO2", "absorber_thickness_nm": 400}
        )
        fa = await predict_device_property_mock(
            model_id="test", device_record={"perovskite": "FAPbI3", "etl": "SnO2", "absorber_thickness_nm": 500}
        )
        ma_pce = _assert_success(ma, "predict_device_property_mock")["predictions"]["PCE_percent"]
        fa_pce = _assert_success(fa, "predict_device_property_mock")["predictions"]["PCE_percent"]
        assert fa_pce > ma_pce, f"FA-based should have higher PCE: {fa_pce} vs {ma_pce}"

    async def test_cs_containing_bonus(self):
        base = await predict_device_property_mock(
            model_id="test", device_record={"perovskite": "MAPbI3", "etl": "TiO2", "absorber_thickness_nm": 400}
        )
        cs = await predict_device_property_mock(
            model_id="test", device_record={"perovskite": "Cs0.05FA0.95PbI3", "etl": "SnO2", "absorber_thickness_nm": 500}
        )
        base_pce = _assert_success(base, "predict_device_property_mock")["predictions"]["PCE_percent"]
        cs_pce = _assert_success(cs, "predict_device_property_mock")["predictions"]["PCE_percent"]
        assert cs_pce > base_pce

    async def test_empty_model_id_fails(self):
        result = await predict_device_property_mock(model_id="", device_record={"x": 1})
        _assert_error(result, "predict_device_property_mock")

    async def test_empty_device_record_fails(self):
        result = await predict_device_property_mock(model_id="test", device_record={})
        _assert_error(result, "predict_device_property_mock")


class TestExplainPredictionMock:
    """Tool 18: explain_prediction_mock"""

    async def test_valid_explanation(self):
        result = await explain_prediction_mock(
            model_id="rf-PCE-abc123",
            device_record={"perovskite": "FAPbI3", "etl": "SnO2", "absorber_thickness_nm": 500},
        )
        data = _assert_success(result, "explain_prediction_mock")
        assert data["model_id"] == "rf-PCE-abc123"
        assert "top_positive_features" in data
        assert "top_negative_features" in data
        assert "explanation" in data
        assert len(data["top_positive_features"]) > 0
        _assert_mock_only(data)

    async def test_thick_device_has_negative_thickness_attribution(self):
        result = await explain_prediction_mock(
            model_id="test",
            device_record={"perovskite": "MAPbI3", "etl": "TiO2", "absorber_thickness_nm": 700},
        )
        data = _assert_success(result, "explain_prediction_mock")
        negative = data["top_negative_features"]
        assert any("thickness" in f["feature"].lower() for f in negative)

    async def test_mapbi3_has_stability_concern(self):
        result = await explain_prediction_mock(
            model_id="test",
            device_record={"perovskite": "MAPbI3", "etl": "TiO2", "absorber_thickness_nm": 500},
        )
        data = _assert_success(result, "explain_prediction_mock")
        negative = data["top_negative_features"]
        assert any("stability" in f.get("feature", "").lower() for f in negative)

    async def test_empty_model_id_fails(self):
        result = await explain_prediction_mock(model_id="", device_record={"x": 1})
        _assert_error(result, "explain_prediction_mock")

    async def test_empty_device_record_fails(self):
        result = await explain_prediction_mock(model_id="test", device_record={})
        _assert_error(result, "explain_prediction_mock")


class TestValidateDeviceClaim:
    """Tool 19: validate_device_claim — real rule-based logic"""

    async def test_strong_evidence(self):
        result = await validate_device_claim(
            claim="High-efficiency perovskite solar cells",
            metrics={"pce": 23.0, "jsc": 25.0, "voc": 1.15, "ff": 80.0},
            statistics={"n_devices": 30, "mean_pce": 22.5, "std_pce": 0.5},
            stability={"T80_h": 1500},
        )
        data = _assert_success(result, "validate_device_claim")
        assert data["claim_supported"] is True
        assert data["evidence_strength"] in ("strong", "moderate")
        assert data["evidence_score"] >= 0.5

    async def test_weak_evidence_low_device_count(self):
        result = await validate_device_claim(
            claim="Novel perovskite composition",
            metrics={"pce": 8.0, "jsc": 15.0, "voc": 0.85, "ff": 60.0},
            statistics={"n_devices": 2},
            stability=None,
        )
        data = _assert_success(result, "validate_device_claim")
        assert data["evidence_strength"] in ("weak", "insufficient")

    async def test_extraordinary_claim_triggers_warning(self):
        result = await validate_device_claim(
            claim="World record breakthrough efficiency for perovskite",
            metrics={"pce": 18.0, "jsc": 22.0, "voc": 1.05, "ff": 75.0},
            statistics={"n_devices": 5},
            stability={"T80_h": 500},
        )
        assert result["warnings"] is not None
        assert len(result["warnings"]) > 0
        warning_text = " ".join(result["warnings"])
        assert "superlative" in warning_text.lower() or "record" in warning_text.lower()

    async def test_missing_stability_reduces_evidence(self):
        result = await validate_device_claim(
            claim="Stable perovskite solar cells",
            metrics={"pce": 20.0},
            statistics={"n_devices": 10},
            stability=None,
        )
        data = _assert_success(result, "validate_device_claim")
        assert any("stability" in m.lower() for m in data.get("missing_evidence", []))

    async def test_empty_claim_fails(self):
        result = await validate_device_claim(claim="", metrics={"pce": 20})
        _assert_error(result, "validate_device_claim")

    async def test_empty_metrics_fails(self):
        result = await validate_device_claim(claim="test", metrics={})
        _assert_error(result, "validate_device_claim")

    async def test_high_device_count_boosts_evidence(self):
        result = await validate_device_claim(
            claim="Test claim",
            metrics={"pce": 20.0},
            statistics={"n_devices": 50},
            stability={"T80_h": 1000},
        )
        data = _assert_success(result, "validate_device_claim")
        assert data["evidence_score"] >= 0.6

    async def test_reasons_list_not_empty(self):
        result = await validate_device_claim(
            claim="Test claim", metrics={"pce": 15.0}, statistics={"n_devices": 15}
        )
        data = _assert_success(result, "validate_device_claim")
        assert len(data["reasons"]) > 0
