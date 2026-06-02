# Perovskite MCP Pipeline

MCP (Model Context Protocol) tool encapsulation pipeline for perovskite materials research, designed for Agent Lab OS integration.

## Overview

This project provides a modular framework for wrapping perovskite research tools as MCP-compatible services. Tools span 6 domains:

- **Literature** — literature search and analysis
- **Materials Design** — composition/structure design and screening
- **Characterization** — property prediction and characterization
- **Mechanism** — mechanism analysis and interpretation
- **Lab Automation** — experiment automation and data management
- **Database** — database query and integration

## Installation

```bash
pip install -e ".[dev]"
```

## Quick Start

```python
from perovskite_mcp.server import create_mcp_server

server = create_mcp_server()
server.run()
```

## Mechanism Analysis MCP

面向钙钛矿材料机理分析的 14 个 MCP 工具，封装三大工作流：

### Workflow 1: MLFF-MD → 结构动力学 → 不稳定性推断
| Tool | Description |
|------|-------------|
| `run_mace_md_mock` | 模拟 MACE-MP0 机器学习力场分子动力学 |
| `load_md_trajectory` | 加载/模拟 MD 轨迹数据 |
| `analyze_pdyna_descriptors_mock` | 模拟 PDynA 结构动力学描述符分析 |
| `compute_octahedral_tilting` | 计算八面体倾斜角 (Glazer notation) |
| `compute_a_site_orientation` | 计算 A 位阳离子取向序参量 S₂ |
| `infer_dynamic_instability_mechanism` | 综合推断动态不稳定性机理 |

### Workflow 2: DFT 缺陷/迁移 → 漂移扩散模拟 → J-V 迟滞
| Tool | Description |
|------|-------------|
| `compute_defect_formation_energy` | 计算缺陷形成能 ΔH_f(D,q) |
| `compute_migration_barrier` | 从 NEB 镜像能量计算离子迁移势垒 |
| `build_ionmonger_input` | 构建 IonMonger 漂移扩散模拟输入 |
| `run_ionmonger_simulation_mock` | 模拟 IonMonger J-V/迟滞模拟 |
| `parse_hysteresis_curve` | 解析正反扫 J-V 曲线，计算迟滞指数 |

### Workflow 3: 带阶对齐 → 界面复合机理推断 → 证据表
| Tool | Description |
|------|-------------|
| `compute_band_alignment` | 计算钙钛矿/传输层带阶偏移 |
| `infer_interface_recombination_mechanism` | 基于 TRPL/EIS/JV 推断界面复合机理 |
| `build_mechanism_evidence_table` | 构建发表级机理论据表 |

### 重要说明

- **Phase 1 (当前)**: 所有工具均为 mock/stub 实现，使用确定性模拟数据。不真实调用 MACE、VASP、IonMonger 等外部计算软件，不提交 HPC 作业，不消耗计算资源。
- **Phase 2+**: 真实外部工具接口已预留在 `src/perovskite_mcp/adapters/mechanism_adapters.py`，包含 7 个 adapter 类：
  - `MACEAdapter` — MACE-MP0 机器学习力场
  - `PDynAAdapter` — 钙钛矿动力学分析
  - `AiiDAAdapter` — 计算工作流管理
  - `IonMongerAdapter` — 漂移扩散求解器 (MATLAB)
  - `GpvdmAdapter` — 通用光伏器件模型
  - `VASPParserAdapter` — VASP 输出解析
  - `QuantumEspressoParserAdapter` — QE 输出解析
- 每个 adapter 遵循统一的 `BaseAdapter` 接口，包含 `is_available` 可用性检查和方法级 `NotImplementedError` 提示。

## Characterization & Prediction MCP

面向钙钛矿薄膜和器件的表征与预测，19 个 MCP 工具封装四大工作流：

### Workflow 1: PL Video → Features → PCE Prediction → Process Window
| Tool | Type | Description |
|------|------|-------------|
| `load_pl_video_metadata` | mock | Load in-situ PL video metadata (Phase 1 — no real I/O) |
| `extract_temporal_pl_features_mock` | mock | Mock PL kinetics features (nucleation, crystallization) |
| `predict_pce_from_pl_video_mock` | mock | Mock PCE prediction from PL features via heuristic formula |
| `compute_xai_attribution_mock` | mock | Mock XAI attribution for PL-based predictions |
| `recommend_process_window` | **real** | Rule-based antisolvent/annealing window recommendation |

### Workflow 2: SEM → Segmentation → Grain/Pinhole → Morphology Score
| Tool | Type | Description |
|------|------|-------------|
| `segment_sem_image_mock` | mock | Mock SEM semantic segmentation (perovskite/PbI₂/pinhole) |
| `quantify_phase_fraction` | **real** | Phase area fraction calculation + film quality interpretation |
| `compute_grain_size_distribution_mock` | mock | Mock grain size statistics (mean, median, count) |
| `compute_pinhole_density` | **real** | Pinhole density and severity classification |
| `score_film_morphology` | **real** | Weighted morphology scoring (phase/grain/pinhole) |

### Workflow 3: J–V / EQE / Stability Curves
| Tool | Type | Description |
|------|------|-------------|
| `parse_jv_curve` | **real** | Extract Voc (zero-crossing), Jsc (V=0), FF (MPP), PCE |
| `analyze_hysteresis` | **real** | Hysteresis index HI = \|PCE_rev−PCE_fwd\|/max(PCE) × 100% |
| `integrate_eqe_spectrum` | **real** | Trapezoidal EQE integration against AM1.5G → Jsc |
| `analyze_stability_curve` | **real** | T80/T90 via linear interpolation, degradation rate via log-linear fit |

### Workflow 4: Device Records → Featurization → ML Prediction → Explanation
| Tool | Type | Description |
|------|------|-------------|
| `featurize_device_record` | **real** | One-hot encoding + numeric normalization → ML feature vector |
| `train_property_model_mock` | mock | Mock RF/XGBoost/GP training with plausible metrics |
| `predict_device_property_mock` | mock | Mock device property prediction (PCE, Jsc, Voc, FF) |
| `explain_prediction_mock` | mock | Mock SHAP/LIME feature attribution explanation |
| `validate_device_claim` | **real** | Rule-based evidence scoring (PCE, statistics, stability, language) |

### Real vs Mock

- **Real calculation (11 tools)**: `recommend_process_window`, `quantify_phase_fraction`, `compute_pinhole_density`, `score_film_morphology`, `parse_jv_curve`, `analyze_hysteresis`, `integrate_eqe_spectrum`, `analyze_stability_curve`, `featurize_device_record`, `validate_device_claim` — perform deterministic calculations (zero-crossing interpolation, trapezoidal integration, one-hot encoding, weighted scoring, rule-based assessment).
- **Mock (8 tools)**: `load_pl_video_metadata`, `extract_temporal_pl_features_mock`, `predict_pce_from_pl_video_mock`, `compute_xai_attribution_mock`, `segment_sem_image_mock`, `compute_grain_size_distribution_mock`, `train_property_model_mock`, `predict_device_property_mock`, `explain_prediction_mock` — return deterministic mock data marked `status: "mock_only"`.

### Future Adapter Locations

Real external tool interfaces are reserved in `src/perovskite_mcp/adapters/characterization_adapters.py`:

| Adapter | Target Library/Tool | Replaces |
|---------|-------------------|----------|
| `PerovskiteXAIAdapter` | Perovskite-XAI (SHAP/Grad-CAM) | `compute_xai_attribution_mock` |
| `PerovSegNetAdapter` | PerovSegNet (U-Net segmentation) | `segment_sem_image_mock` |
| `SkimageAdapter` | scikit-image (grain analysis) | `compute_grain_size_distribution_mock` |
| `OpenCVAdapter` | OpenCV (video I/O, optical flow) | `load_pl_video_metadata` |
| `ScipySignalAdapter` | scipy.signal (JV/EQE processing) | augments `parse_jv_curve`, `integrate_eqe_spectrum` |
| `SHAPAdapter` | SHAP/LIME (model interpretation) | `explain_prediction_mock` |
| `SklearnAdapter` | scikit-learn/xgboost (ML training) | `train_property_model_mock`, `predict_device_property_mock` |

Each adapter follows the unified `BaseAdapter` interface with `is_available` probing and method-level `NotImplementedError` guidance.

## Materials Design MCP

面向钙钛矿材料逆向设计和高通量筛选，20 个 MCP 工具封装五大工作流：

### Workflow 1: LCMGM/Enumeration
| Tool | Type | Description |
|------|------|-------------|
| `generate_lcmgm_candidates_mock` | mock | Mock LCMGM latent-space perovskite candidate generation |
| `enumerate_abx3_candidates` | **real** | Cartesian product ABX3 enumeration with charge neutrality check |
| `enumerate_double_perovskites` | **real** | A2BB'X6 double perovskite enumeration (B≠B' enforced) |
| `enumerate_2d_perovskites` | **real** | 2D RP/DJ perovskite enumeration with spacer selection |

### Workflow 2: SMACT Filtering
| Tool | Type | Description |
|------|------|-------------|
| `smact_filter_candidates` | mock | Mock SMACT filtering (charge neutrality + electronegativity rules) |
| `check_charge_neutrality` | **real** | Formula parsing + oxidation state lookup for charge neutrality |

### Workflow 3: Stability Screening
| Tool | Type | Description |
|------|------|-------------|
| `compute_goldschmidt_tolerance_factor` | **real** | Goldschmidt tolerance factor t = (rA+rX)/(√2·(rB+rX)) |
| `compute_octahedral_factor` | **real** | Octahedral factor μ = rB/rX |
| `build_initial_structure_mock` | mock | Mock CIF generation with lattice templates |
| `write_cif_with_pymatgen_mock` | mock | Mock pymatgen CIF writer stub |

### Workflow 4: DFT Preparation
| Tool | Type | Description |
|------|------|-------------|
| `prepare_qe_relax_input` | mock | Mock QE pwscf relax input cards |
| `prepare_mp_like_vasp_input` | mock | Mock VASP INCAR/KPOINTS per workflow_type |

### Workflow 5: Database & Ranking
| Tool | Type | Description |
|------|------|-------------|
| `query_materials_database_mock` | mock | Mock MP/OQMD/NOMAD/OPTIMADE cross-database queries |
| `deduplicate_known_materials` | **real** | Formula-matching deduplication against known materials |
| `compute_formation_energy` | **real** | ΔH_f = E_total - Σ(n_i·μ_i) from chemical potentials |
| `compute_hull_distance_mock` | mock | Mock convex hull distance for phase stability |
| `rank_material_targets` | **real** | Multi-objective min-max normalization + weighted sum ranking |
| `build_hhpm_candidate` | **real** | HHPM monolayer composition builder |
| `reduce_cation_orientation_space_mock` | mock | Mock symmetry-adapted orientation space reduction |
| `prepare_aiida_hhpm_workflow_mock` | mock | Mock AiiDA workflow for HHPM high-throughput screening |

### Real vs Mock

- **Real calculation (9 tools)**: `enumerate_abx3_candidates`, `enumerate_double_perovskites`, `enumerate_2d_perovskites`, `check_charge_neutrality`, `compute_goldschmidt_tolerance_factor`, `compute_octahedral_factor`, `deduplicate_known_materials`, `compute_formation_energy`, `rank_material_targets`, `build_hhpm_candidate` — perform deterministic calculations.
- **Mock (11 tools)**: `generate_lcmgm_candidates_mock`, `smact_filter_candidates`, `build_initial_structure_mock`, `write_cif_with_pymatgen_mock`, `prepare_qe_relax_input`, `prepare_mp_like_vasp_input`, `query_materials_database_mock`, `compute_hull_distance_mock`, `reduce_cation_orientation_space_mock`, `prepare_aiida_hhpm_workflow_mock` — return deterministic mock data marked `status: "mock_only"`.

### Future Adapter Locations

Real external tool interfaces are reserved in `src/perovskite_mcp/adapters/materials_design_adapters.py`:

| Adapter | Target Library/Tool | Replaces |
|---------|-------------------|----------|
| `LCMGMAdapter` | LCMGM latent space model | `generate_lcmgm_candidates_mock` |
| `SMACTAdapter` | SMACT filter rules | `smact_filter_candidates` |
| `PymatgenAdapter` | pymatgen structure/CIF I/O | `build_initial_structure_mock`, `write_cif_with_pymatgen_mock` |
| `MaterialsProjectAdapter` | Materials Project API | `query_materials_database_mock` |
| `OPTIMADEAdapter` | OPTIMADE REST API | `query_materials_database_mock` |
| `OQMDAdapter` | OQMD database | `query_materials_database_mock` |
| `NOMADAdapter` | NOMAD database | `query_materials_database_mock` |
| `QuantumEspressoAdapter` | QE pw.x input/output | `prepare_qe_relax_input` |
| `VASPAdapter` | VASP INCAR/KPOINTS/POTCAR | `prepare_mp_like_vasp_input` |
| `AiiDAAdapter` | AiiDA workflow management | `prepare_aiida_hhpm_workflow_mock` |
| `Atomate2Adapter` | atomate2 high-throughput workflows | augments DFT prep tools |

Each adapter follows the unified `BaseAdapter` interface with `is_available` probing and method-level `NotImplementedError` guidance.

## Web Testing Console

Start the interactive testing console:

```bash
perovskite-console
# Open http://localhost:8080
```

The console provides dynamic tool discovery, auto-generated parameter forms, JSON result viewer, and 13 pre-defined workflow chains spanning all three tool categories.

## Project Structure

```
perovskite-mcp-pipeline/
├── src/perovskite_mcp/      # Core framework + adapters
│   ├── adapters/            # External tool adapters (7 mechanism + 7 characterization)
│   ├── tools/               # Tool implementations
│   │   ├── characterization_prediction.py  # 19 characterization tools
│   │   └── mechanism.py     # 14 mechanism tools
│   └── web/                 # Web testing console (FastAPI + single-file frontend)
├── tools/                   # Class-based tool implementations
│   ├── materials_design/    # 5 materials design tools
├── config/                  # Configuration files (38 tools registered)
├── tests/                   # Test suite (235 tests)
└── docs/                    # Design documents
```
