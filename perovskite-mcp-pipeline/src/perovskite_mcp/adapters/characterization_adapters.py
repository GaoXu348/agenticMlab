"""
Characterization & Prediction — External Tool Adapters
======================================================
Reserved interfaces for real external scientific software and ML libraries.
These adapters are stubs in Phase 1 — they define the contract but do NOT
load real deep learning models or call external executables.

Each adapter follows the same pattern:
  1. __init__ checks if the external tool is available (import, path, license).
  2. A status property reports availability.
  3. Methods raise NotImplementedError with guidance on what to install/configure.

When the infrastructure layer (GPU access, model weights, Python packages) is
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
# Base adapter (same pattern as mechanism_adapters.BaseAdapter)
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
                f"See adapters/characterization_adapters.py for setup instructions."
            )


# =============================================================================
# 1. PerovskiteXAIAdapter — Explainable AI for PL-based Predictions
# =============================================================================

class PerovskiteXAIAdapter(BaseAdapter):
    """Adapter for Perovskite-XAI model interpretation.

    Perovskite-XAI provides SHAP/Grad-CAM/Integrated Gradients attribution
    for deep learning models trained on in-situ PL video data.

    Setup (for Phase 2+):
        1. pip install perovskite-xai
        2. Download model weights to models/ directory.
        3. Set PEROVSKITE_XAI_MODEL_PATH env var.

    Usage:
        adapter = PerovskiteXAIAdapter(model_path="/path/to/model.pt")
        attribution = adapter.explain(video_features, model_id="pl-pce-v1")
    """

    tool_name = "PerovskiteXAI"
    required_executables: list[str] = []
    required_env_vars: list[str] = ["PEROVSKITE_XAI_MODEL_PATH"]

    def __init__(self, model_path: str | None = None) -> None:
        super().__init__()
        self.model_path = model_path or os.environ.get("PEROVSKITE_XAI_MODEL_PATH", "")

    def explain(
        self,
        features: dict[str, Any],
        model_id: str = "pl-pce-v1",
    ) -> dict[str, Any]:
        """Run XAI attribution on PL features. Stub."""
        self._require()
        raise NotImplementedError(
            "PerovskiteXAI not yet implemented. "
            "Install perovskite-xai and set PEROVSKITE_XAI_MODEL_PATH. "
            "Use compute_xai_attribution_mock() for mock attribution."
        )


# =============================================================================
# 2. PerovSegNetAdapter — SEM Image Semantic Segmentation
# =============================================================================

class PerovSegNetAdapter(BaseAdapter):
    """Adapter for PerovSegNet semantic segmentation of perovskite SEM images.

    PerovSegNet is a U-Net-based model trained to segment perovskite films
    into perovskite grains, PbI₂ secondary phase, pinholes, and background.

    Setup (for Phase 2+):
        1. pip install perov-segnet
        2. Download model weights (perov-segnet-v2.h5 or .pt).
        3. Set PEROVSEGNET_MODEL_PATH env var.

    Usage:
        adapter = PerovSegNetAdapter()
        seg = adapter.segment("sem_image_001.tif", classes=["perovskite","PbI2","pinhole"])
    """

    tool_name = "PerovSegNet"
    required_executables: list[str] = []
    required_env_vars: list[str] = ["PEROVSEGNET_MODEL_PATH"]

    def __init__(self, model_path: str | None = None) -> None:
        super().__init__()
        self.model_path = model_path or os.environ.get("PEROVSEGNET_MODEL_PATH", "")

    def segment(
        self,
        image_path: str,
        classes: list[str] | None = None,
    ) -> dict[str, Any]:
        """Run PerovSegNet semantic segmentation. Stub."""
        self._require()
        raise NotImplementedError(
            "PerovSegNet not yet implemented. "
            "Install perov-segnet and set PEROVSEGNET_MODEL_PATH. "
            "Use segment_sem_image_mock() for mock segmentation."
        )


# =============================================================================
# 3. SkimageAdapter — scikit-image Grain Analysis
# =============================================================================

class SkimageAdapter(BaseAdapter):
    """Adapter for scikit-image based grain size and morphology analysis.

    Uses skimage.measure, skimage.morphology, and skimage.filters for
    grain boundary detection, watershed segmentation, and size distribution.

    Setup (for Phase 2+):
        1. pip install scikit-image
        2. No additional configuration needed — pure Python.

    Usage:
        adapter = SkimageAdapter()
        stats = adapter.compute_grain_statistics(segmentation_mask)
    """

    tool_name = "scikit-image"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self) -> None:
        super().__init__()
        self._skimage_available = False
        try:
            import skimage  # noqa: F401
            self._skimage_available = True
        except ImportError:
            pass

    def _check_availability(self) -> bool:
        return self._skimage_available

    def compute_grain_statistics(
        self,
        segmentation_mask: Any,
        pixel_size_nm: float = 15.0,
    ) -> dict[str, Any]:
        """Compute grain size distribution from binary mask. Stub."""
        self._require()
        raise NotImplementedError(
            "scikit-image grain analysis not yet implemented. "
            "Install scikit-image: pip install scikit-image. "
            "Use compute_grain_size_distribution_mock() for mock statistics."
        )

    def detect_grain_boundaries(
        self,
        image: Any,
        method: str = "canny",
    ) -> Any:
        """Detect grain boundaries. Stub."""
        self._require()
        raise NotImplementedError(
            "Grain boundary detection not yet implemented."
        )


# =============================================================================
# 4. OpenCVAdapter — Video/Image I/O and Processing
# =============================================================================

class OpenCVAdapter(BaseAdapter):
    """Adapter for OpenCV-based PL video I/O and image processing.

    Provides real video frame extraction, optical flow analysis, and
    image preprocessing for the PL video workflow.

    Setup (for Phase 2+):
        1. pip install opencv-python
        2. No additional configuration needed.

    Usage:
        adapter = OpenCVAdapter()
        frames = adapter.extract_frames("pl_video_001.avi", fps=2.0)
    """

    tool_name = "OpenCV"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self) -> None:
        super().__init__()
        self._cv2_available = False
        try:
            import cv2  # noqa: F401
            self._cv2_available = True
        except ImportError:
            pass

    def _check_availability(self) -> bool:
        return self._cv2_available

    def extract_frames(
        self,
        video_path: str,
        fps: float | None = None,
        start_time_s: float = 0.0,
        end_time_s: float | None = None,
    ) -> list[Any]:
        """Extract frames from PL video. Stub."""
        self._require()
        raise NotImplementedError(
            "OpenCV video I/O not yet implemented. "
            "Install opencv-python: pip install opencv-python. "
            "Use load_pl_video_metadata() for mock metadata."
        )

    def compute_optical_flow(
        self,
        frame1: Any,
        frame2: Any,
        method: str = "farneback",
    ) -> Any:
        """Compute optical flow between two frames. Stub."""
        self._require()
        raise NotImplementedError(
            "Optical flow computation not yet implemented."
        )


# =============================================================================
# 5. ScipySignalAdapter — Signal Processing for JV/EQE/Stability
# =============================================================================

class ScipySignalAdapter(BaseAdapter):
    """Adapter for scipy-based signal processing of device characterization data.

    Provides smoothing, peak detection, baseline correction, and interpolation
    for J-V curves, EQE spectra, and stability time series.

    Setup (for Phase 2+):
        1. pip install scipy
        2. No additional configuration needed.

    Usage:
        adapter = ScipySignalAdapter()
        smoothed_jv = adapter.smooth_jv_curve(voltage, current, method="savgol")
    """

    tool_name = "scipy.signal"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self) -> None:
        super().__init__()
        self._scipy_available = False
        try:
            import scipy  # noqa: F401
            self._scipy_available = True
        except ImportError:
            pass

    def _check_availability(self) -> bool:
        return self._scipy_available

    def smooth_jv_curve(
        self,
        voltage: list[float],
        current: list[float],
        method: str = "savgol",
        window_length: int = 5,
        polyorder: int = 2,
    ) -> tuple[list[float], list[float]]:
        """Smooth J-V curve data. Stub."""
        self._require()
        raise NotImplementedError(
            "scipy signal processing not yet implemented. "
            "Install scipy: pip install scipy. "
            "Use parse_jv_curve() for basic J-V parsing."
        )

    def interpolate_eqe(
        self,
        wavelength: list[float],
        eqe: list[float],
        target_wavelengths: list[float],
    ) -> list[float]:
        """Interpolate EQE spectrum to target wavelengths. Stub."""
        self._require()
        raise NotImplementedError(
            "EQE interpolation not yet implemented."
        )


# =============================================================================
# 6. SHAPAdapter — SHAP/LIME Model Interpretation
# =============================================================================

class SHAPAdapter(BaseAdapter):
    """Adapter for SHAP and LIME model interpretation.

    Provides feature-level explanation of ML model predictions for
    device property prediction models (RF, XGBoost, etc.).

    Setup (for Phase 2+):
        1. pip install shap lime
        2. No additional configuration needed.

    Usage:
        adapter = SHAPAdapter()
        explanation = adapter.explain(model, device_features, method="shap")
    """

    tool_name = "SHAP/LIME"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self) -> None:
        super().__init__()
        self._shap_available = False
        try:
            import shap  # noqa: F401
            self._shap_available = True
        except ImportError:
            pass

    def _check_availability(self) -> bool:
        return self._shap_available

    def explain(
        self,
        model: Any,
        features: dict[str, Any],
        method: str = "shap",
        background: Any = None,
    ) -> dict[str, Any]:
        """Compute SHAP/LIME feature attributions. Stub."""
        self._require()
        raise NotImplementedError(
            "SHAP/LIME not yet implemented. "
            "Install shap: pip install shap. "
            "Use explain_prediction_mock() for mock explanation."
        )


# =============================================================================
# 7. SklearnAdapter — Machine Learning Training & Prediction
# =============================================================================

class SklearnAdapter(BaseAdapter):
    """Adapter for scikit-learn model training and prediction.

    Provides real RandomForest, XGBoost, and GaussianProcess model training
    for device property prediction.

    Setup (for Phase 2+):
        1. pip install scikit-learn xgboost
        2. No additional configuration needed.

    Usage:
        adapter = SklearnAdapter()
        model = adapter.train(features, targets, model_type="random_forest")
        pred = adapter.predict(model, new_features)
    """

    tool_name = "scikit-learn"
    required_executables: list[str] = []
    required_env_vars: list[str] = []

    def __init__(self) -> None:
        super().__init__()
        self._sklearn_available = False
        try:
            import sklearn  # noqa: F401
            self._sklearn_available = True
        except ImportError:
            pass

    def _check_availability(self) -> bool:
        return self._sklearn_available

    def train(
        self,
        features: list[dict[str, float]],
        targets: list[float],
        model_type: str = "random_forest",
        hyperparameters: dict[str, Any] | None = None,
    ) -> Any:
        """Train an ML model on device features. Stub."""
        self._require()
        raise NotImplementedError(
            "scikit-learn training not yet implemented. "
            "Install scikit-learn: pip install scikit-learn. "
            "Use train_property_model_mock() for mock training."
        )

    def predict(
        self,
        model: Any,
        features: dict[str, float],
    ) -> dict[str, Any]:
        """Predict device properties using a trained model. Stub."""
        self._require()
        raise NotImplementedError(
            "scikit-learn prediction not yet implemented."
        )

    def cross_validate(
        self,
        features: list[dict[str, float]],
        targets: list[float],
        model_type: str = "random_forest",
        n_folds: int = 5,
    ) -> dict[str, Any]:
        """Cross-validate model performance. Stub."""
        self._require()
        raise NotImplementedError(
            "Cross-validation not yet implemented."
        )


# =============================================================================
# Adapter registry
# =============================================================================

_ADAPTER_REGISTRY: dict[str, type[BaseAdapter]] = {
    "perovskite_xai": PerovskiteXAIAdapter,
    "perov_segnet": PerovSegNetAdapter,
    "skimage": SkimageAdapter,
    "opencv": OpenCVAdapter,
    "scipy_signal": ScipySignalAdapter,
    "shap": SHAPAdapter,
    "sklearn": SklearnAdapter,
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
