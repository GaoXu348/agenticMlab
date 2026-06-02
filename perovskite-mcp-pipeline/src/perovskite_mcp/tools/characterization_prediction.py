"""
Characterization & Prediction MCP Tools
========================================
面向钙钛矿太阳能电池和薄膜材料的表征预测，封装四大工作流：
  1. 原位 PL 视频/传感 → 深度学习/XAI → 工艺窗口解释
  2. SEM 图像 → PerovSegNet 语义分割 → 相/晶粒/针孔统计
  3. J–V / EQE / 稳定性曲线 → 器件性能与退化指标
  4. 结构化实验记录 → PCE/Jsc/稳定性预测与解释

第一阶段: mock 或轻量真实计算，不加载真实深度学习模型。
"""

from __future__ import annotations

import math
import uuid
from typing import Any

# =============================================================================
# Deterministic mock data
# =============================================================================

_MOCK_PL_VIDEOS: dict[str, dict[str, Any]] = {
    "video-default-001": {
        "frame_count": 3600,
        "fps": 2.0,
        "duration_s": 1800.0,
        "width": 1024,
        "height": 768,
        "wavelength_nm": 780,
        "exposure_ms": 500,
        "perovskite": "MAPbI3",
        "substrate": "ITO/SnO2",
        "temperature_C": 25,
        "antisolvent": "chlorobenzene",
    },
}

_MOCK_PL_FEATURES: dict[str, dict[str, Any]] = {
    "default": {
        "nucleation_onset_time_s": 2.3,
        "crystallization_rate": 0.45,
        "pl_intensity_peak_time_s": 8.7,
        "pl_decay_slope": -0.032,
        "spatial_uniformity_score": 0.78,
        "peak_wavelength_shift_nm": 3.2,
        "fwhm_evolution": [28.5, 26.1, 24.8, 24.2, 24.0],
    },
}

_MOCK_SEM_SEGMENTATIONS: dict[str, dict[str, Any]] = {
    "default": {
        "class_area_fraction": {
            "perovskite": 0.72,
            "PbI2": 0.08,
            "pinhole": 0.03,
            "background": 0.17,
        },
        "image_size_px": [2048, 1536],
        "pixel_size_nm": 15.0,
    },
}

_MOCK_GRAIN_STATS: dict[str, dict[str, Any]] = {
    "default": {
        "mean_grain_size_nm": 420,
        "median_grain_size_nm": 380,
        "std_grain_size_nm": 150,
        "grain_count": 87,
        "min_grain_size_nm": 80,
        "max_grain_size_nm": 1200,
    },
}

_MOCK_AM15G: list[dict[str, float]] = [
    {"wl": 300, "flux": 0.001}, {"wl": 400, "flux": 1.2}, {"wl": 500, "flux": 1.55},
    {"wl": 600, "flux": 1.55}, {"wl": 700, "flux": 1.35}, {"wl": 800, "flux": 1.05},
    {"wl": 900, "flux": 0.6}, {"wl": 1000, "flux": 0.3}, {"wl": 1100, "flux": 0.1},
]

_MOCK_DEVICE_RECORDS: list[dict[str, Any]] = [
    {
        "device_id": "dev-001", "perovskite": "MAPbI3", "etl": "SnO2", "htl": "Spiro-OMeTAD",
        "antisolvent": "chlorobenzene", "annealing_temp_C": 100, "annealing_time_min": 30,
        "absorber_thickness_nm": 500, "pce": 21.5, "jsc": 24.5, "voc": 1.12, "ff": 78.3,
        "stability_t80_h": 1200,
    },
    {
        "device_id": "dev-002", "perovskite": "FAPbI3", "etl": "TiO2", "htl": "PTAA",
        "antisolvent": "ethyl_acetate", "annealing_temp_C": 150, "annealing_time_min": 20,
        "absorber_thickness_nm": 450, "pce": 19.8, "jsc": 23.1, "voc": 1.05, "ff": 75.5,
        "stability_t80_h": 800,
    },
    {
        "device_id": "dev-003", "perovskite": "Cs0.05FA0.95PbI3", "etl": "SnO2", "htl": "Spiro-OMeTAD",
        "antisolvent": "chlorobenzene", "annealing_temp_C": 120, "annealing_time_min": 25,
        "absorber_thickness_nm": 520, "pce": 23.1, "jsc": 25.0, "voc": 1.16, "ff": 79.7,
        "stability_t80_h": 2500,
    },
]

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
# Workflow 1: PL video → features → PCE prediction → process window
# =============================================================================


async def load_pl_video_metadata(
    video_path: str,
    fps: float | None = None,
) -> dict[str, Any]:
    """Load in-situ PL video metadata. Phase 1: no real video I/O.

    Args:
        video_path: Path or identifier for the PL video file.
        fps: Override frames per second. Auto-detected if None.

    Returns:
        Unified dict with video metadata and mock status.
    """
    tool_name = "load_pl_video_metadata"
    if not video_path or not video_path.strip():
        return _err(tool_name, "video_path must not be empty")

    video_id = f"pl-video-{uuid.uuid4().hex[:8]}"
    meta = _MOCK_PL_VIDEOS.get(video_path, _MOCK_PL_VIDEOS["video-default-001"])
    detected_fps = fps if fps is not None else meta["fps"]

    if detected_fps <= 0:
        return _err(tool_name, "fps must be positive")

    _MOCK_PL_VIDEOS[video_id] = {**meta, "fps": detected_fps}

    return _ok(tool_name, {
        "video_id": video_id,
        "frame_count": meta["frame_count"],
        "duration_s": meta["duration_s"],
        "fps": detected_fps,
        "resolution": f"{meta['width']}x{meta['height']}",
        "wavelength_nm": meta["wavelength_nm"],
        "status": "mock_only",
    }, warnings=[
        "Not reading real PL video — metadata is mocked.",
        "Use OpenCVAdapter for real video I/O in adapters/characterization_adapters.py.",
    ], next_actions=[
        f"extract_temporal_pl_features_mock(video_id='{video_id}')",
    ])


async def extract_temporal_pl_features_mock(
    video_id: str,
    regions: list[str] | None = None,
) -> dict[str, Any]:
    """Mock extraction of temporal PL features from video.

    Args:
        video_id: PL video identifier from load_pl_video_metadata.
        regions: Optional list of region names to analyze separately.

    Returns:
        Unified dict with nucleation/crystallization kinetics features.
    """
    tool_name = "extract_temporal_pl_features_mock"
    if not video_id or not video_id.strip():
        return _err(tool_name, "video_id must not be empty")

    features = dict(_MOCK_PL_FEATURES["default"])
    if regions:
        features["regions_analyzed"] = regions
        features["region_features"] = {
            r: {
                "mean_pl_intensity": round(0.5 + 0.3 * (hash(r) % 100) / 100, 2),
                "onset_time_s": round(2.0 + (hash(r) % 100) / 50, 2),
            }
            for r in regions
        }

    return _ok(tool_name, {
        "video_id": video_id,
        **features,
        "status": "mock_only",
    }, warnings=[
        "PL features are mocked — not extracted from real video frames.",
    ], next_actions=[
        "predict_pce_from_pl_video_mock(pl_features=...)",
        "compute_xai_attribution_mock(sample_features=...)",
    ])


async def predict_pce_from_pl_video_mock(
    pl_features: dict[str, Any],
) -> dict[str, Any]:
    """Mock PCE prediction from in-situ PL features.

    Args:
        pl_features: Output dict from extract_temporal_pl_features_mock.

    Returns:
        Unified dict with predicted PCE and uncertainty.
    """
    tool_name = "predict_pce_from_pl_video_mock"
    if not pl_features:
        return _err(tool_name, "pl_features must not be empty")

    uniform = pl_features.get("spatial_uniformity_score", 0.5)
    onset = pl_features.get("nucleation_onset_time_s", 5.0)
    decay = pl_features.get("pl_decay_slope", -0.03)

    # Mock prediction formula: uniform film + early nucleation + slow decay → high PCE
    predicted_pce = round(15.0 + 8.0 * uniform - 0.3 * onset + 15.0 * abs(decay), 1)
    predicted_pce = max(5.0, min(26.0, predicted_pce))
    uncertainty = round(1.5 + (1.0 - uniform) * 2.0, 1)

    return _ok(tool_name, {
        "predicted_pce_percent": predicted_pce,
        "uncertainty_percent": uncertainty,
        "important_features": [
            "spatial_uniformity_score",
            "nucleation_onset_time_s",
            "pl_decay_slope",
            "pl_intensity_peak_time_s",
        ],
        "status": "mock_only",
    }, warnings=[
        "PCE prediction is MOCKED — uses heuristic formula, not trained model.",
    ], next_actions=[
        "recommend_process_window(characterization_summary=...)",
    ])


async def compute_xai_attribution_mock(
    model_id: str | None = None,
    sample_features: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Mock XAI attribution analysis for PL-based predictions.

    Args:
        model_id: Optional model identifier.
        sample_features: Features to attribute (from extract_temporal_pl_features_mock).

    Returns:
        Unified dict with attribution map summary and interpretation.
    """
    tool_name = "compute_xai_attribution_mock"
    mid = model_id or f"xai-model-{uuid.uuid4().hex[:8]}"

    attribution = {
        "spatial_uniformity_score": 0.35,
        "nucleation_onset_time_s": 0.25,
        "pl_decay_slope": 0.20,
        "pl_intensity_peak_time_s": 0.12,
        "fwhm_evolution": 0.08,
    }

    important_windows = [
        {"time_range_s": [1.5, 3.5], "label": "nucleation", "attribution": 0.38},
        {"time_range_s": [6.0, 10.0], "label": "crystal_growth", "attribution": 0.33},
        {"time_range_s": [12.0, 15.0], "label": "film_annealing", "attribution": 0.29},
    ]

    return _ok(tool_name, {
        "model_id": mid,
        "attribution_map_summary": attribution,
        "important_time_windows": important_windows,
        "interpretation": (
            "Film uniformity (35%) and nucleation kinetics (25%) dominate PCE prediction. "
            "Time windows near antisolvent drop (1.5–3.5 s) and crystal growth (6–10 s) "
            "are most critical for final device performance."
        ),
        "status": "mock_only",
    }, warnings=[
        "XAI attribution is MOCKED — not from real model inference.",
        "Use PerovskiteXAIAdapter in adapters/characterization_adapters.py for real XAI.",
    ], next_actions=[
        "recommend_process_window(characterization_summary=...)",
    ])


async def recommend_process_window(
    characterization_summary: dict[str, Any],
    process_variables: dict[str, Any],
) -> dict[str, Any]:
    """Recommend a process window from characterization and process variable ranges.

    This tool performs real logic (rule-based recommendation), not mock.

    Args:
        characterization_summary: Dict with keys like spatial_uniformity_score,
            nucleation_onset_time_s, perovskite_fraction, pinhole_density_per_um2.
        process_variables: Dict of {variable_name: [min, max, step]} for each
            tunable process parameter (e.g., antisolvent_delay_s, annealing_temp_C).

    Returns:
        Unified dict with recommended window and rationale.
    """
    tool_name = "recommend_process_window"
    if not characterization_summary:
        return _err(tool_name, "characterization_summary must not be empty")
    if not process_variables:
        return _err(tool_name, "process_variables must not be empty")

    risk_warnings: list[str] = []
    recommendations: dict[str, Any] = {}
    rationale_parts: list[str] = []

    uniformity = characterization_summary.get("spatial_uniformity_score", 0.5)
    perovskite_frac = characterization_summary.get("perovskite_fraction", 0.7)
    pinhole_density = characterization_summary.get("pinhole_density_per_um2", 0.01)

    # Antisolvent timing
    if "antisolvent_delay_s" in process_variables:
        rng = process_variables["antisolvent_delay_s"]
        if uniformity < 0.6:
            recommendations["antisolvent_delay_s"] = [rng[0], rng[0] + (rng[1] - rng[0]) * 0.3]
            rationale_parts.append("Low uniformity → earlier antisolvent drop recommended")
        elif uniformity > 0.8:
            recommendations["antisolvent_delay_s"] = [rng[0] + (rng[1] - rng[0]) * 0.4, rng[1]]
            rationale_parts.append("Good uniformity → wider antisolvent window acceptable")
        else:
            mid = (rng[0] + rng[1]) / 2
            recommendations["antisolvent_delay_s"] = [mid - 1, mid + 1]
            rationale_parts.append("Moderate uniformity → target mid-range antisolvent timing")

    # Annealing temperature
    if "annealing_temp_C" in process_variables:
        rng = process_variables["annealing_temp_C"]
        if perovskite_frac < 0.7:
            recommendations["annealing_temp_C"] = [rng[0] + (rng[1] - rng[0]) * 0.3, rng[1]]
            rationale_parts.append("Low perovskite fraction → increase annealing temperature")
            risk_warnings.append("High temperature may increase pinhole density")
        else:
            recommendations["annealing_temp_C"] = [rng[0], rng[1]]
            rationale_parts.append("Adequate perovskite fraction → standard annealing range")

    # Pinhole risk
    if pinhole_density > 0.05:
        risk_warnings.append(f"High pinhole density ({pinhole_density}/µm²) — consider solvent engineering or slower drying")

    return _ok(tool_name, {
        "recommended_window": recommendations,
        "rationale": " ".join(rationale_parts),
        "risk_warnings": risk_warnings,
        "input_summary": {
            "uniformity": uniformity,
            "perovskite_fraction": perovskite_frac,
            "pinhole_density_per_um2": pinhole_density,
        },
    }, warnings=risk_warnings if risk_warnings else [], next_actions=[
        "Validate recommended window with a calibration run.",
        "featurize_device_record() with optimized parameters.",
    ])


# =============================================================================
# Workflow 2: SEM → segmentation → grain/pinhole → morphology score
# =============================================================================


async def segment_sem_image_mock(
    image_path: str,
    classes: list[str] | None = None,
) -> dict[str, Any]:
    """Mock SEM image semantic segmentation.

    Args:
        image_path: Path or identifier for the SEM image.
        classes: List of semantic classes to segment.

    Returns:
        Unified dict with segmentation ID and class area fractions.
    """
    tool_name = "segment_sem_image_mock"
    if not image_path or not image_path.strip():
        return _err(tool_name, "image_path must not be empty")

    classes = classes or ["perovskite", "PbI2", "pinhole", "background"]
    seg_id = f"seg-{uuid.uuid4().hex[:8]}"
    area_fractions = _MOCK_SEM_SEGMENTATIONS["default"]["class_area_fraction"]
    filtered = {c: area_fractions.get(c, 0.0) for c in classes}
    total = sum(filtered.values())
    if total > 0:
        filtered = {k: round(v / total, 3) for k, v in filtered.items()}
    _MOCK_SEM_SEGMENTATIONS[seg_id] = {"class_area_fraction": filtered, "image_size_px": [2048, 1536], "pixel_size_nm": 15.0}

    return _ok(tool_name, {
        "segmentation_id": seg_id,
        "class_area_fraction": filtered,
        "image_size_px": [2048, 1536],
        "pixel_size_nm": 15.0,
        "status": "mock_only",
    }, warnings=[
        "SEM segmentation is MOCKED — not from real model inference.",
        "Use PerovSegNetAdapter in adapters/characterization_adapters.py for real segmentation.",
    ], next_actions=[
        "quantify_phase_fraction(segmentation_result=...)",
        "compute_grain_size_distribution_mock(segmentation_id=...)",
        "compute_pinhole_density(class_area_fraction=..., image_area_um2=...)",
    ])


async def quantify_phase_fraction(
    segmentation_result: dict[str, Any],
) -> dict[str, Any]:
    """Calculate phase area fractions from segmentation result.

    Real calculation — no mock dependency.

    Args:
        segmentation_result: Output from segment_sem_image_mock or real segmentation.

    Returns:
        Unified dict with perovskite/PbI2/defect fractions and interpretation.
    """
    tool_name = "quantify_phase_fraction"
    area = segmentation_result.get("class_area_fraction")
    if not area:
        return _err(tool_name, "segmentation_result must contain 'class_area_fraction'")

    perovskite_frac = area.get("perovskite", 0)
    pbi2_frac = area.get("PbI2", 0)
    pinhole_frac = area.get("pinhole", 0)
    defect_frac = pbi2_frac + pinhole_frac

    if perovskite_frac > 0.85:
        interp = "High-quality perovskite film with minimal secondary phases"
    elif perovskite_frac > 0.70:
        interp = "Adequate perovskite coverage; moderate PbI₂ or defect presence"
    elif perovskite_frac > 0.50:
        interp = "Significant secondary phases — process optimization recommended"
    else:
        interp = "Poor film quality — major phase impurity or pinhole issues"

    return _ok(tool_name, {
        "perovskite_fraction": round(perovskite_frac, 3),
        "pbi2_fraction": round(pbi2_frac, 3),
        "defect_fraction": round(defect_frac, 3),
        "pinhole_fraction": round(pinhole_frac, 3),
        "interpretation": interp,
    }, next_actions=[
        "If perovskite_fraction < 0.70: adjust antisolvent or annealing in process window.",
        "score_film_morphology(phase_fraction=..., grain_statistics=..., pinhole_metrics=...)",
    ])


async def compute_grain_size_distribution_mock(
    segmentation_id: str,
) -> dict[str, Any]:
    """Mock grain size distribution statistics from segmented image.

    Args:
        segmentation_id: Segmentation identifier from segment_sem_image_mock.

    Returns:
        Unified dict with grain size statistics.
    """
    tool_name = "compute_grain_size_distribution_mock"
    if not segmentation_id or not segmentation_id.strip():
        return _err(tool_name, "segmentation_id must not be empty")

    stats = _MOCK_GRAIN_STATS["default"]

    return _ok(tool_name, {
        "segmentation_id": segmentation_id,
        "mean_grain_size_nm": stats["mean_grain_size_nm"],
        "median_grain_size_nm": stats["median_grain_size_nm"],
        "std_grain_size_nm": stats["std_grain_size_nm"],
        "grain_count": stats["grain_count"],
        "min_grain_size_nm": stats["min_grain_size_nm"],
        "max_grain_size_nm": stats["max_grain_size_nm"],
        "status": "mock_only",
    }, warnings=[
        "Grain size statistics are MOCKED — not from real image analysis.",
        "Use SkimageAdapter or OpenCVAdapter for real grain detection.",
    ], next_actions=[
        "score_film_morphology(phase_fraction=..., grain_statistics=..., pinhole_metrics=...)",
    ])


async def compute_pinhole_density(
    class_area_fraction: dict[str, float],
    image_area_um2: float,
) -> dict[str, Any]:
    """Calculate pinhole density and severity from segmentation area fractions.

    Real calculation.

    Args:
        class_area_fraction: Dict with 'pinhole' key and area fraction.
        image_area_um2: Total image area in µm².

    Returns:
        Unified dict with pinhole density and severity classification.
    """
    tool_name = "compute_pinhole_density"
    if not class_area_fraction:
        return _err(tool_name, "class_area_fraction must not be empty")
    if image_area_um2 <= 0:
        return _err(tool_name, "image_area_um2 must be positive")

    pinhole_frac = class_area_fraction.get("pinhole", 0)
    pinhole_area = pinhole_frac * image_area_um2

    # Assume average pinhole area ~1 µm² → density = pinhole_area / 1
    pinhole_density = round(pinhole_area, 6)

    if pinhole_frac < 0.01:
        severity = "negligible — excellent film coverage"
    elif pinhole_frac < 0.03:
        severity = "low — acceptable for high-efficiency devices"
    elif pinhole_frac < 0.05:
        severity = "moderate — may cause shunt paths and reduced Voc"
    elif pinhole_frac < 0.10:
        severity = "high — significant shunt risk, recommend process revision"
    else:
        severity = "severe — film likely non-functional"

    return _ok(tool_name, {
        "pinhole_area_fraction": round(pinhole_frac, 4),
        "pinhole_density_per_um2": pinhole_density,
        "estimated_pinhole_count": max(1, int(pinhole_area)),
        "severity": severity,
    }, warnings=([
        "High pinhole density detected — device performance may be severely impacted."
    ] if pinhole_frac > 0.05 else []), next_actions=[
        "score_film_morphology(phase_fraction=..., grain_statistics=..., pinhole_metrics=...)",
    ])


async def score_film_morphology(
    phase_fraction: dict[str, float],
    grain_statistics: dict[str, Any],
    pinhole_metrics: dict[str, Any],
) -> dict[str, Any]:
    """Composite film morphology score combining phase purity, grain size, and pinholes.

    Real calculation — rule-based scoring.

    Args:
        phase_fraction: Output from quantify_phase_fraction.
        grain_statistics: Output from compute_grain_size_distribution_mock.
        pinhole_metrics: Output from compute_pinhole_density.

    Returns:
        Unified dict with morphology score (0–100), limiting factors, suggestions.
    """
    tool_name = "score_film_morphology"
    if not phase_fraction or not grain_statistics or not pinhole_metrics:
        return _err(tool_name, "phase_fraction, grain_statistics, and pinhole_metrics are all required")

    perovskite_frac = phase_fraction.get("perovskite_fraction", 0)
    mean_gs = grain_statistics.get("mean_grain_size_nm", 200)
    gs_std = grain_statistics.get("std_grain_size_nm", 100)
    pinhole_severity = pinhole_metrics.get("severity", "moderate")

    # Score components (0–100 each)
    phase_score = min(100, perovskite_frac * 100)
    gs_score = min(100, max(0, 50 + (mean_gs - 200) / 5)) if mean_gs > 50 else 20
    uniformity_score = max(0, 100 - gs_std / 2) if gs_std < 200 else 10

    severity_map = {
        "negligible": 100, "low": 85, "moderate": 60, "high": 30, "severe": 10,
    }
    pinhole_score = severity_map.get(pinhole_severity.split(" — ")[0] if " — " in pinhole_severity else pinhole_severity, 50)

    morphology_score = round(0.35 * phase_score + 0.25 * gs_score + 0.15 * uniformity_score + 0.25 * pinhole_score, 1)

    limiting_factors = []
    if phase_score < 70:
        limiting_factors.append("Low perovskite phase fraction — check antisolvent and annealing")
    if gs_score < 60:
        limiting_factors.append("Small or irregular grains — consider additive engineering")
    if uniformity_score < 60:
        limiting_factors.append("Non-uniform grain size distribution")
    if pinhole_score < 70:
        limiting_factors.append(f"Pinhole issue ({pinhole_severity})")

    suggestions = []
    if "Low perovskite" in " ".join(limiting_factors):
        suggestions.append("Increase annealing temperature or extend annealing time")
    if "Small" in " ".join(limiting_factors):
        suggestions.append("Add MACl or NH4Cl as crystallization aid")
    if "Non-uniform" in " ".join(limiting_factors):
        suggestions.append("Optimize antisolvent dropping speed and delay time")
    if "Pinhole" in " ".join(limiting_factors):
        suggestions.append("Use solvent annealing or reduce spin-coating speed")

    return _ok(tool_name, {
        "morphology_score": morphology_score,
        "component_scores": {
            "phase_purity": round(phase_score, 1),
            "grain_size": round(gs_score, 1),
            "grain_uniformity": round(uniformity_score, 1),
            "pinhole_coverage": round(pinhole_score, 1),
        },
        "limiting_factors": limiting_factors,
        "improvement_suggestions": suggestions,
    }, next_actions=[
        "recommend_process_window(characterization_summary=..., process_variables=...)",
    ])


# =============================================================================
# Workflow 3: J–V / EQE / Stability curves
# =============================================================================


async def parse_jv_curve(
    voltage_V: list[float],
    current_density_mA_cm2: list[float],
    light_intensity_mW_cm2: float = 100.0,
) -> dict[str, Any]:
    """Parse a J–V curve to extract Voc, Jsc, FF, PCE. Real calculation.

    Args:
        voltage_V: Voltage points (V).
        current_density_mA_cm2: Current density (mA/cm²) at each voltage.
        light_intensity_mW_cm2: Incident light intensity (mW/cm²). Standard 1 sun = 100.

    Returns:
        Unified dict with solar cell metrics.
    """
    tool_name = "parse_jv_curve"
    if not voltage_V or not current_density_mA_cm2:
        return _err(tool_name, "voltage_V and current_density_mA_cm2 must not be empty")
    if len(voltage_V) != len(current_density_mA_cm2):
        return _err(tool_name, f"Length mismatch: voltage_V ({len(voltage_V)}) vs current_density_mA_cm2 ({len(current_density_mA_cm2)})")
    if len(voltage_V) < 5:
        return _err(tool_name, "At least 5 data points required for meaningful JV analysis")
    if light_intensity_mW_cm2 <= 0:
        return _err(tool_name, "light_intensity_mW_cm2 must be positive")

    # Find Voc: V where J ≈ 0 (interpolate crossing)
    voc = 0.0
    warnings: list[str] = []
    for i in range(len(voltage_V) - 1):
        if current_density_mA_cm2[i] <= 0 and current_density_mA_cm2[i + 1] > 0:
            # Linear interpolation
            v0, v1 = voltage_V[i], voltage_V[i + 1]
            j0, j1 = current_density_mA_cm2[i], current_density_mA_cm2[i + 1]
            if abs(j1 - j0) > 1e-12:
                voc = v0 - j0 * (v1 - v0) / (j1 - j0)
            else:
                voc = (v0 + v1) / 2
            break
        elif current_density_mA_cm2[i] > 0 and current_density_mA_cm2[i + 1] <= 0:
            v0, v1 = voltage_V[i], voltage_V[i + 1]
            j0, j1 = current_density_mA_cm2[i], current_density_mA_cm2[i + 1]
            if abs(j1 - j0) > 1e-12:
                voc = v0 - j0 * (v1 - v0) / (j1 - j0)
            else:
                voc = (v0 + v1) / 2
            break
    else:
        # No crossing found, approximate
        idx = min(range(len(current_density_mA_cm2)), key=lambda i: abs(current_density_mA_cm2[i]))
        voc = voltage_V[idx]
        warnings.append("No clear J=0 crossing found; Voc approximated")

    # Jsc: |J| at V=0 (or nearest)
    if voltage_V[0] <= 0 <= voltage_V[-1] or voltage_V[-1] <= 0 <= voltage_V[0]:
        jsc = abs(current_density_mA_cm2[min(range(len(voltage_V)), key=lambda i: abs(voltage_V[i]))])
    else:
        jsc = abs(current_density_mA_cm2[0])
        warnings.append("No V=0 point in data; Jsc approximated from first point")

    # FF: max power point / (Voc * Jsc)
    powers = [voltage_V[i] * current_density_mA_cm2[i] for i in range(len(voltage_V))]
    mpp_idx = powers.index(min(powers)) if min(powers) < 0 else powers.index(max(powers))
    p_max = abs(powers[mpp_idx])
    ff = round(p_max / (voc * jsc) * 100, 2) if voc > 0 and jsc > 0 else 0
    if ff > 90:
        warnings.append("FF > 90% is unusually high — verify data quality")

    # PCE = Jsc * Voc * FF / Pin  (FF in %, Pin in mW/cm²)
    pce = round(jsc * voc * ff / light_intensity_mW_cm2, 4)

    return _ok(tool_name, {
        "Voc_V": round(voc, 4),
        "Jsc_mA_cm2": round(jsc, 4),
        "FF_percent": round(ff, 2),
        "PCE_percent": round(pce, 2),
        "max_power_point": {
            "V_mpp_V": round(voltage_V[mpp_idx], 4),
            "J_mpp_mA_cm2": round(current_density_mA_cm2[mpp_idx], 4),
            "P_max_mW_cm2": round(p_max, 4),
        },
        "light_intensity_mW_cm2": light_intensity_mW_cm2,
        "n_points": len(voltage_V),
    }, warnings=warnings if warnings else [], next_actions=[
        "analyze_hysteresis(forward_metrics=..., reverse_metrics=...)",
        "integrate_eqe_spectrum(wavelength_nm=..., eqe_percent=...)",
    ])


async def analyze_hysteresis(
    forward_metrics: dict[str, float],
    reverse_metrics: dict[str, float],
) -> dict[str, Any]:
    """Calculate hysteresis index from forward/reverse scan metrics. Real calculation.

    Args:
        forward_metrics: Dict with pce, jsc, voc, ff for forward scan.
        reverse_metrics: Dict with pce, jsc, voc, ff for reverse scan.

    Returns:
        Unified dict with hysteresis index, severity, and interpretation.
    """
    tool_name = "analyze_hysteresis"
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
        interp = "Excellent interface quality with balanced charge extraction"
    elif hi < 5:
        severity = "mild"
        interp = "Minor hysteresis — likely slow ion redistribution at interface"
    elif hi < 15:
        severity = "significant"
        interp = "Substantial hysteresis — ion migration or interfacial traps present"
    else:
        severity = "severe"
        interp = "Severe hysteresis — device likely dominated by ion migration or poor contact selectivity"

    return _ok(tool_name, {
        "hysteresis_index_percent": hi,
        "severity": severity,
        "pce_fwd_percent": pce_fwd,
        "pce_rev_percent": pce_rev,
        "delta_pce_percent": round(abs(pce_rev - pce_fwd), 2),
        "interpretation": interp,
    }, next_actions=[
        "If severity >= 'significant': cross-reference with EIS or IonMonger simulation.",
        "validate_device_claim(claim=..., metrics=..., ...)",
    ])


async def integrate_eqe_spectrum(
    wavelength_nm: list[float],
    eqe_percent: list[float],
    spectrum: str = "AM1.5G_mock",
) -> dict[str, Any]:
    """Integrate EQE spectrum against AM1.5G to estimate Jsc. Real calculation.

    Args:
        wavelength_nm: Wavelength points (nm).
        eqe_percent: EQE values (%) at each wavelength.
        spectrum: Spectrum identifier. "AM1.5G_mock" uses mock tabulated data.

    Returns:
        Unified dict with integrated Jsc.
    """
    tool_name = "integrate_eqe_spectrum"
    if not wavelength_nm or not eqe_percent:
        return _err(tool_name, "wavelength_nm and eqe_percent must not be empty")
    if len(wavelength_nm) != len(eqe_percent):
        return _err(tool_name, f"Length mismatch: wavelength ({len(wavelength_nm)}) vs eqe ({len(eqe_percent)})")
    if any(e < 0 or e > 100 for e in eqe_percent):
        return _err(tool_name, "EQE values must be in [0, 100]%")
    if any(wl <= 0 for wl in wavelength_nm):
        return _err(tool_name, "Wavelengths must be positive")

    # Interpolate AM1.5G flux at each wavelength
    warnings: list[str] = []
    spectrum_data = _MOCK_AM15G

    def get_flux(wl: float) -> float:
        for k in range(len(spectrum_data) - 1):
            if spectrum_data[k]["wl"] <= wl <= spectrum_data[k + 1]["wl"]:
                w0, w1 = spectrum_data[k]["wl"], spectrum_data[k + 1]["wl"]
                f0, f1 = spectrum_data[k]["flux"], spectrum_data[k + 1]["flux"]
                return f0 + (f1 - f0) * (wl - w0) / (w1 - w0)
        return 0.0

    # Trapezoidal integration: Jsc = q ∫ EQE(λ) · φ_photon(λ) dλ
    # φ_photon in photons/(m²·s·nm), dλ in nm, result in A/m²
    integrated_jsc = 0.0
    for i in range(len(wavelength_nm) - 1):
        dwl_nm = abs(wavelength_nm[i + 1] - wavelength_nm[i])  # nm
        eqe_avg = (eqe_percent[i] + eqe_percent[i + 1]) / 200.0  # % → fraction
        wl_avg = (wavelength_nm[i] + wavelength_nm[i + 1]) / 2
        flux = get_flux(wl_avg)
        energy_ev = 1240.0 / wl_avg
        photon_flux = flux / (energy_ev * 1.602e-19) if flux > 0 else 0  # photons/(m²·s·nm)
        integrated_jsc += eqe_avg * photon_flux * 1.602e-19 * dwl_nm  # A/m²

    jsc_mA_cm2 = round(integrated_jsc / 10, 4)  # A/m² → mA/cm²

    if spectrum == "AM1.5G_mock":
        warnings.append("Using mock AM1.5G spectrum — real tabulated data should be used for publication")

    return _ok(tool_name, {
        "integrated_Jsc_mA_cm2": jsc_mA_cm2,
        "spectrum": spectrum,
        "wavelength_range_nm": [min(wavelength_nm), max(wavelength_nm)],
        "n_points": len(wavelength_nm),
    }, warnings=warnings if warnings else [], next_actions=[
        "Compare integrated Jsc with JV-measured Jsc for spectral mismatch factor.",
    ])


async def analyze_stability_curve(
    time_h: list[float],
    normalized_pce: list[float],
    condition: str,
) -> dict[str, Any]:
    """Calculate T80, T90, and degradation rate from stability data. Real calculation.

    Args:
        time_h: Time points in hours.
        normalized_pce: Normalized PCE (PCE/PCE_initial, dimensionless).
        condition: Test condition description (e.g., "MPP_85C", "ISOS-L-1").

    Returns:
        Unified dict with T80, T90, degradation rate, and interpretation.
    """
    tool_name = "analyze_stability_curve"
    if not time_h or not normalized_pce:
        return _err(tool_name, "time_h and normalized_pce must not be empty")
    if len(time_h) != len(normalized_pce):
        return _err(tool_name, f"Length mismatch: time ({len(time_h)}) vs pce ({len(normalized_pce)})")
    if len(time_h) < 3:
        return _err(tool_name, "At least 3 data points required")
    if any(p < 0 or p > 1.5 for p in normalized_pce):
        return _err(tool_name, "normalized_pce values should be in [0, 1.5]")

    # Find T80 and T90 by linear interpolation
    def find_threshold_time(threshold: float) -> float | None:
        for i in range(len(normalized_pce) - 1):
            if (normalized_pce[i] >= threshold >= normalized_pce[i + 1] or
                    normalized_pce[i] <= threshold <= normalized_pce[i + 1]):
                t0, t1 = time_h[i], time_h[i + 1]
                p0, p1 = normalized_pce[i], normalized_pce[i + 1]
                if abs(p1 - p0) > 1e-12:
                    return round(t0 + (threshold - p0) * (t1 - t0) / (p1 - p0), 1)
                return round((t0 + t1) / 2, 1)
        return None

    t80 = find_threshold_time(0.80)
    t90 = find_threshold_time(0.90)

    # Degradation rate (linear fit of log(PCE) vs time for burn-in period)
    if len(normalized_pce) >= 3:
        log_pce = [math.log(max(p, 0.001)) for p in normalized_pce]
        n = len(time_h)
        t_mean = sum(time_h) / n
        l_mean = sum(log_pce) / n
        num = sum((time_h[i] - t_mean) * (log_pce[i] - l_mean) for i in range(n))
        den = sum((time_h[i] - t_mean) ** 2 for i in range(n))
        degradation_rate = round(-num / den * 100, 4) if den > 0 else 0  # % per hour (positive = degradation)
    else:
        degradation_rate = 0.0

    warnings: list[str] = []
    if t80 is None:
        warnings.append("T80 not reached within measurement period")
    if t90 is None:
        warnings.append("T90 not reached within measurement period")

    if t80 is not None and t80 < 100:
        interp = "Rapid degradation — possible perovskite decomposition or electrode corrosion"
    elif t80 is not None and t80 < 500:
        interp = "Moderate stability — typical for unencapsulated MAPbI3"
    elif t80 is not None and t80 < 1000:
        interp = "Good stability — approaches commercial requirements"
    elif t80 is not None:
        interp = "Excellent stability — suitable for commercialization"
    else:
        interp = "Insufficient data to determine stability lifetime"

    return _ok(tool_name, {
        "T80_h": t80,
        "T90_h": t90,
        "degradation_rate_percent_per_h": degradation_rate,
        "condition": condition,
        "n_points": len(time_h),
        "interpretation": interp,
    }, warnings=warnings if warnings else [], next_actions=[
        "Cross-reference with Arrhenius extrapolation for real-world lifetime.",
        "validate_device_claim(claim=..., stability=..., ...)",
    ])


# =============================================================================
# Workflow 4: Device records → featurization → ML prediction → explanation
# =============================================================================


async def featurize_device_record(
    device_record: dict[str, Any],
) -> dict[str, Any]:
    """Convert a device structure/composition/process record into ML features.

    Real calculation — one-hot encoding + numeric normalization.

    Args:
        device_record: Dict with keys like perovskite, etl, htl, antisolvent,
            annealing_temp_C, annealing_time_min, absorber_thickness_nm.

    Returns:
        Unified dict with feature vector, feature names, and missing fields.
    """
    tool_name = "featurize_device_record"
    if not device_record:
        return _err(tool_name, "device_record must not be empty")

    categoricals: dict[str, list[str]] = {
        "perovskite": ["MAPbI3", "FAPbI3", "Cs0.05FA0.95PbI3", "CsPbI3", "MA3Bi2I9"],
        "etl": ["SnO2", "TiO2", "C60", "ZnO"],
        "htl": ["Spiro-OMeTAD", "PTAA", "NiOx", "PEDOT:PSS"],
        "antisolvent": ["chlorobenzene", "ethyl_acetate", "toluene", "diethyl_ether"],
    }
    numericals = ["annealing_temp_C", "annealing_time_min", "absorber_thickness_nm"]

    features: dict[str, float] = {}
    missing: list[str] = []

    # One-hot encode categoricals
    for cat, options in categoricals.items():
        val = device_record.get(cat, "")
        for opt in options:
            features[f"{cat}_{opt}"] = 1.0 if val == opt else 0.0
        if val and val not in options:
            features[f"{cat}_other"] = 1.0

    # Normalize numericals
    ranges: dict[str, tuple[float, float]] = {
        "annealing_temp_C": (80, 180),
        "annealing_time_min": (10, 60),
        "absorber_thickness_nm": (200, 800),
    }
    for num in numericals:
        if num in device_record:
            lo, hi = ranges[num]
            features[f"{num}_norm"] = round((device_record[num] - lo) / (hi - lo), 4)
        else:
            missing.append(num)

    # Any other fields become extra features
    for k, v in device_record.items():
        if k not in categoricals and k not in numericals and k not in ("device_id", "pce", "jsc", "voc", "ff", "stability_t80_h"):
            if isinstance(v, (int, float)):
                features[k] = float(v)

    feature_names = sorted(features.keys())

    return _ok(tool_name, {
        "features": {k: features[k] for k in feature_names},
        "feature_names": feature_names,
        "n_features": len(feature_names),
        "missing_fields": missing,
    }, warnings=([f"Missing numerical fields: {missing}"] if missing else []), next_actions=[
        "train_property_model_mock(dataset=[...], target='PCE')",
        "predict_device_property_mock(model_id=..., device_record=...)",
    ])


async def train_property_model_mock(
    dataset: list[dict[str, Any]],
    target: str = "PCE",
    model_type: str = "random_forest",
) -> dict[str, Any]:
    """Mock training of a property prediction model (RF, XGBoost, GP).

    Args:
        dataset: List of device records with at least features and target value.
        target: "PCE", "Jsc", "stability", or "morphology_score".
        model_type: "random_forest", "xgboost", or "gaussian_process".

    Returns:
        Unified dict with model_id, mock metrics, and feature importance.
    """
    tool_name = "train_property_model_mock"
    if not dataset:
        return _err(tool_name, "dataset must not be empty")
    valid_targets = {"PCE", "Jsc", "stability", "morphology_score"}
    if target not in valid_targets:
        return _err(tool_name, f"Invalid target '{target}'. Must be one of {sorted(valid_targets)}")
    valid_models = {"random_forest", "xgboost", "gaussian_process"}
    if model_type not in valid_models:
        return _err(tool_name, f"Invalid model_type '{model_type}'. Must be one of {sorted(valid_models)}")

    model_id = f"{model_type}-{target}-{uuid.uuid4().hex[:8]}"

    # Deterministic mock metrics based on dataset size
    n = len(dataset)
    r2 = round(min(0.95, 0.65 + 0.005 * n), 3)
    rmse = round(max(0.3, 2.5 - 0.03 * n), 3)
    mae = round(rmse * 0.78, 3)

    metrics_map = {
        "PCE": {"r2": r2, "rmse_percent": rmse, "mae_percent": mae},
        "Jsc": {"r2": r2 - 0.05, "rmse_mA_cm2": rmse * 0.5, "mae_mA_cm2": mae * 0.5},
        "stability": {"r2": max(0.4, r2 - 0.15), "rmse_log_hours": rmse * 0.3, "mae_log_hours": mae * 0.3},
        "morphology_score": {"r2": r2, "rmse_score": rmse * 3, "mae_score": mae * 3},
    }

    feature_importance = [
        {"feature": "absorber_thickness_nm_norm", "importance": 0.28},
        {"feature": "perovskite_FAPbI3", "importance": 0.22},
        {"feature": "annealing_temp_C_norm", "importance": 0.18},
        {"feature": "etl_SnO2", "importance": 0.13},
        {"feature": "antisolvent_chlorobenzene", "importance": 0.10},
        {"feature": "annealing_time_min_norm", "importance": 0.06},
        {"feature": "htl_Spiro-OMeTAD", "importance": 0.03},
    ]

    return _ok(tool_name, {
        "model_id": model_id,
        "model_type": model_type,
        "target": target,
        "dataset_size": n,
        "metrics": metrics_map.get(target, metrics_map["PCE"]),
        "feature_importance": feature_importance,
        "status": "mock_only",
    }, warnings=[
        f"Model training is MOCKED — metrics are plausible but not from real training.",
        f"Use SklearnAdapter or SHAPAdapter for real ML training and interpretation.",
    ], next_actions=[
        f"predict_device_property_mock(model_id='{model_id}', device_record=...)",
        f"explain_prediction_mock(model_id='{model_id}', device_record=...)",
    ])


async def predict_device_property_mock(
    model_id: str,
    device_record: dict[str, Any],
) -> dict[str, Any]:
    """Mock prediction of device properties using a trained model.

    Args:
        model_id: Model identifier from train_property_model_mock.
        device_record: Device record dict to predict from.

    Returns:
        Unified dict with predictions and uncertainty.
    """
    tool_name = "predict_device_property_mock"
    if not model_id or not model_id.strip():
        return _err(tool_name, "model_id must not be empty")
    if not device_record:
        return _err(tool_name, "device_record must not be empty")

    # Deterministic prediction based on device_record contents
    perovskite = device_record.get("perovskite", "MAPbI3")
    etl = device_record.get("etl", "SnO2")
    thick = device_record.get("absorber_thickness_nm", 500)

    base_pce = 19.0
    if "FA" in str(perovskite):
        base_pce += 2.5
    if "Cs" in str(perovskite):
        base_pce += 1.0
    if etl == "SnO2":
        base_pce += 0.5
    if 450 < thick < 550:
        base_pce += 1.0

    pce_pred = round(base_pce + (hash(str(device_record)) % 100) / 100, 1)
    pce_pred = max(5.0, min(26.0, pce_pred))

    return _ok(tool_name, {
        "model_id": model_id,
        "predictions": {
            "PCE_percent": pce_pred,
            "Jsc_mA_cm2": round(22.0 + (pce_pred - 15) * 0.3, 1),
            "Voc_V": round(0.95 + (pce_pred - 15) * 0.02, 2),
            "FF_percent": round(72.0 + (pce_pred - 15) * 0.6, 1),
        },
        "uncertainty_percent": round(1.5 + 0.5 * (26 - pce_pred) / 20, 1),
        "status": "mock_only",
    }, warnings=[
        "Prediction is MOCKED — outputs are plausible but not from a trained model.",
    ], next_actions=[
        "explain_prediction_mock(model_id=model_id, device_record=device_record)",
    ])


async def explain_prediction_mock(
    model_id: str,
    device_record: dict[str, Any],
) -> dict[str, Any]:
    """Mock SHAP/LIME-style explanation of a device property prediction.

    Args:
        model_id: Model identifier from train_property_model_mock.
        device_record: The device record that was predicted.

    Returns:
        Unified dict with top features and explanation text.
    """
    tool_name = "explain_prediction_mock"
    if not model_id or not model_id.strip():
        return _err(tool_name, "model_id must not be empty")
    if not device_record:
        return _err(tool_name, "device_record must not be empty")

    perovskite = str(device_record.get("perovskite", ""))
    etl = str(device_record.get("etl", ""))
    thick = device_record.get("absorber_thickness_nm", 500)

    top_positive = [
        {"feature": "absorber_thickness_nm", "value": thick, "shap": 1.2},
    ]
    if "FA" in perovskite:
        top_positive.append({"feature": "perovskite_composition", "value": perovskite, "shap": 1.8})
    if etl == "SnO2":
        top_positive.append({"feature": "etl_material", "value": etl, "shap": 0.6})

    top_negative = []
    if thick and thick > 600:
        top_negative.append({"feature": "absorber_thickness_nm", "value": thick, "shap": -0.8})
    if "MAPbI3" == perovskite:
        top_negative.append({"feature": "perovskite_stability", "value": "MAPbI3 (less stable)", "shap": -0.5})

    return _ok(tool_name, {
        "model_id": model_id,
        "top_positive_features": top_positive,
        "top_negative_features": top_negative,
        "explanation": (
            f"Prediction driven primarily by perovskite composition ({perovskite}) "
            f"and absorber thickness ({thick} nm). "
            f"Key positive factors: {', '.join(f['feature'] for f in top_positive)}. "
            f"Key limiting factors: {', '.join(f['feature'] for f in top_negative) if top_negative else 'none identified'}."
        ),
        "status": "mock_only",
    }, warnings=[
        "SHAP explanation is MOCKED — not from real model inference.",
        "Use SHAPAdapter in adapters/characterization_adapters.py for real SHAP/LIME.",
    ], next_actions=[
        "validate_device_claim(claim=..., metrics=..., ...)",
    ])


# =============================================================================
# Tool 19: validate_device_claim
# =============================================================================


async def validate_device_claim(
    claim: str,
    metrics: dict[str, Any],
    statistics: dict[str, Any] | None = None,
    stability: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Check whether a paper claim is supported by device statistics and evidence.

    Real logic — rule-based evidence assessment.

    Args:
        claim: The claim statement to validate.
        metrics: Dict with at least pce, jsc, voc, ff and ideally device_count.
        statistics: Optional dict with mean, std, n_devices for key metrics.
        stability: Optional dict with T80_h, T90_h, degradation_rate.

    Returns:
        Unified dict with claim verification result and evidence assessment.
    """
    tool_name = "validate_device_claim"
    if not claim or not claim.strip():
        return _err(tool_name, "claim must not be empty")
    if not metrics:
        return _err(tool_name, "metrics must not be empty")

    evidence_strength = 0.0
    missing: list[str] = []
    reasons: list[str] = []

    pce = metrics.get("pce", 0)
    device_count = statistics.get("n_devices", 1) if statistics else 1

    if pce > 25:
        evidence_strength += 0.1
        reasons.append(f"PCE {pce}% is exceptionally high — requires independent verification")
    elif pce > 20:
        evidence_strength += 0.4
        reasons.append(f"PCE {pce}% is competitive")
    elif pce > 10:
        evidence_strength += 0.3
        reasons.append(f"PCE {pce}% is moderate — approaching competitive range")
    else:
        evidence_strength += 0.1
        reasons.append(f"PCE {pce}% is below state-of-art")

    if device_count >= 20:
        evidence_strength += 0.3
        reasons.append(f"Good statistics: {device_count} devices")
    elif device_count >= 5:
        evidence_strength += 0.15
        reasons.append(f"Adequate statistics: {device_count} devices")
    else:
        missing.append("Device statistics (n ≥ 20 recommended)")
        reasons.append(f"Low device count ({device_count}) — statistical significance uncertain")

    if statistics:
        if statistics.get("n_devices", 0) < 5:
            overclaiming_warning = "Low sample size — results may not be reproducible"
        else:
            overclaiming_warning = None
    else:
        overclaiming_warning = "No statistical data provided — cannot assess reproducibility"

    if stability:
        t80 = stability.get("T80_h")
        if t80 and t80 >= 1000:
            evidence_strength += 0.2
            reasons.append(f"Good stability: T80 = {t80} h")
        elif t80:
            evidence_strength += 0.05
            reasons.append(f"Moderate stability: T80 = {t80} h")
        else:
            missing.append("Long-term stability data (T80/T90)")
    else:
        missing.append("Stability data (T80/T90)")

    # Check for extraordinary claims
    claim_lower = claim.lower()
    extraordinary = any(kw in claim_lower for kw in ["record", "highest", "unprecedented", "breakthrough", "world record"])
    if extraordinary and pce < 25:
        overclaiming_warning = (overclaiming_warning or "") + " Claim uses superlative language but PCE is not record-level."

    claim_supported = evidence_strength >= 0.5
    if evidence_strength >= 0.7:
        evidence_level = "strong"
    elif evidence_strength >= 0.4:
        evidence_level = "moderate"
    elif evidence_strength >= 0.2:
        evidence_level = "weak"
    else:
        evidence_level = "insufficient"

    return _ok(tool_name, {
        "claim_supported": claim_supported,
        "evidence_strength": evidence_level,
        "evidence_score": round(evidence_strength, 2),
        "missing_evidence": missing,
        "reasons": reasons,
        "overclaiming_warning": overclaiming_warning,
    }, warnings=([overclaiming_warning] if overclaiming_warning else []), next_actions=[
        "Address missing evidence before publication.",
        "build_mechanism_evidence_table() for comprehensive evidence aggregation.",
    ])
