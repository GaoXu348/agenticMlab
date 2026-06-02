# Perovskite Agent Lab MCP — 工作文档

> 生成日期: 2026-05-22
> 项目版本: 0.1.0 (Phase 1 MVP)
> 工具总数: 58 (5 class-based + 53 async-function)
> 模块数: 3 (materials_design, mechanism, characterization_prediction)
> 适配器: 25 个外部工具/数据库适配器 stub
> 测试: 379 tests, 全部通过

---

## 1. 项目整体目标

Perovskite Agent Lab MCP 是一个面向钙钛矿材料研究的模块化 MCP (Model Context Protocol) 工具封装 pipeline，
为 Agent Lab OS 提供标准化的科学计算接口。

### 当前阶段（Phase 1 MVP）

- **接口齐全**: 58 个 MCP 工具覆盖材料设计、机理分析、表征预测三大科学域
- **可单独测试**: 每个工具都有独立的 pytest 异步测试用例覆盖
- **可后续接入真实工具**: 25 个适配器 stub 预留在 `adapters/` 目录中，每个适配器定义清晰的外部工具接口约定

### 当前阶段不要求

- 所有工具链端到端贯通（允许 mock 工具间数据流断裂）
- 真实调用外部计算软件（MACE、VASP、IonMonger 等不会在本阶段真正执行）
- 真实数据库查询（Materials Project、OQMD、NOMAD、OPTIMADE 等不会在本阶段发出 HTTP 请求）
- 真实实验设备控制（Opentrons、Bluesky、PyVISA 等未封装入 MCP）

### 当前阶段要求

- 每个工具返回标准的 Unified Result 格式 (`{success, tool, data, warnings, next_actions}`)
- Mock 工具在 `data.status` 中明确标记 `"mock_only"`
- Mock 工具在 `warnings` 中说明 mock 原因和替代方案
- 真实计算工具执行确定性数学运算，不依赖外部库/API key/HPC
- 所有测试可在无 GPU、无 API key、无 SMACT/pymatgen 环境下通过

---

## 2. 已完成工作摘要

### 2.1 框架核心

| 组件 | 文件 | 说明 |
|------|------|------|
| MCPBaseTool | `src/perovskite_mcp/base_tool.py` | 类基工具抽象基类，定义 `run(input_data: MCPToolInput)` 接口 |
| ToolRegistry | `src/perovskite_mcp/registry.py` | 类基工具单例注册表，负责工具的注册/发现/获取 |
| UnifiedToolAdapter | `src/perovskite_mcp/web/unified_adapter.py` | 统一适配器，将 class-based 和 async-function 两种架构归一化为 `UnifiedTool` 接口 |
| Config | `src/perovskite_mcp/config.py` | YAML 配置加载，将 `config/tools.yaml` 中的工具定义加载到注册表 |
| Schemas | `src/perovskite_mcp/schemas.py` | MCPToolInput/MCPToolOutput 数据模型 |
| MCP Server | `src/perovskite_mcp/server.py` | FastMCP 服务器入口 |
| Web Console | `src/perovskite_mcp/web/api.py` + `static/console.html` | FastAPI + 单文件前端，动态工具发现，13 条工作流链 |
| Parameter Schema | `src/perovskite_mcp/web/parameter_schema.py` | 从类/函数的 signature + type hints + docstring 自动推断参数 schema |

### 2.2 MCP 工具模块

| Module | 文件 | 工具数 | 架构 |
|--------|------|--------|------|
| Materials Design (class-based) | `tools/materials_design/` (5 个文件) | 5 | MCPBaseTool 子类 |
| Materials Design (async) | `src/perovskite_mcp/tools/materials_design.py` | 20 | async function |
| Mechanism Analysis | `src/perovskite_mcp/tools/mechanism.py` | 14 | async function |
| Characterization & Prediction | `src/perovskite_mcp/tools/characterization_prediction.py` | 19 | async function |

**总计: 58 个 MCP 工具**

### 2.3 适配器

| 适配器文件 | 适配器数 | 目标外部工具 |
|-----------|---------|-------------|
| `adapters/mechanism_adapters.py` | 7 | MACE, PDynA, AiiDA, IonMonger, gpvdm, VASP Parser, QE Parser |
| `adapters/characterization_adapters.py` | 7 | PerovskiteXAI, PerovSegNet, scikit-image, OpenCV, scipy, SHAP/LIME, scikit-learn |
| `adapters/materials_design_adapters.py` | 11 | LCMGM, SMACT, pymatgen, Materials Project, OPTIMADE, OQMD, NOMAD, QE, VASP, AiiDA, atomate2 |

**总计: 25 个适配器 stub**

### 2.4 测试

| 测试文件 | 测试数 | 覆盖内容 |
|----------|--------|----------|
| `tests/test_base_tool.py` | 13 | MCPBaseTool 框架基类 |
| `tests/test_mechanism_tools.py` | 80 | 14 个 mechanism 工具 |
| `tests/test_characterization_prediction_tools.py` | 112 | 19 个 characterization_prediction 工具 |
| `tests/test_materials_design_tools.py` | 30 | 4 个 class-based materials_design 工具 |
| `tests/test_materials_design_async_tools.py` | 144 | 20 个 async materials_design 工具 + 11 个适配器 |

**总计: 379 tests, 全部通过 (0 failures)**

### 2.5 文档与配置

| 文件 | 状态 |
|------|------|
| `README.md` | 完整 — 包含三大模块说明、工作流表、Real vs Mock 区分、适配器列表 |
| `config/tools.yaml` | 完整 — 58 个工具条目, 13 条 pipeline_templates |
| `pyproject.toml` | 完整 — 依赖声明、可选依赖分组 |
| `.claude/skills/perovskite-mcp-doc-writer/` | 完整 — 自定义文档生成 Skill |

---

## 3. 工具接口总表

### Table 2. Tool Interface Inventory

#### 3.1 Materials Design — 25 工具

**A. Class-based 工具 (5)**

| Tool Name | Scientific Purpose | Inputs | Outputs | Implementation | Backend |
|-----------|-------------------|--------|---------|---------------|---------|
| `goldschmidt_tolerance_factor` | 计算 Goldschmidt 容忍因子 t，预测钙钛矿结构稳定性 | A/B/X 离子半径 (Angstrom) | tolerance_factor, interpretation | 真实计算 | — |
| `octahedral_factor` | 计算八面体因子 μ = rB/rX | B/X 离子半径 | octahedral_factor, interpretation | 真实计算 | — |
| `abx3_candidate_generator` | 高通量 ABX₃ 候选生成，自动筛查容忍因子/八面体因子 | A/B/X site 离子列表 | candidates with tf/μ | 真实计算 | — |
| `structure_builder` | 构建钙钛矿晶体结构，支持超胞/位点替换/格式导出 | formula, structure_type | CIF, structure object | 真实计算 (需 pymatgen/ASE) | pymatgen, ASE |
| `materials_project_query` | 查询 Materials Project 数据库 | formula, material_id | formation_energy, band_gap, structure | Mock (Phase 1) | MP API key |

**B. Async-function 工具 (20)**

| Tool Name | Scientific Purpose | Inputs | Outputs | Implementation | Mock | Backend |
|-----------|-------------------|--------|---------|---------------|------|---------|
| `generate_lcmgm_candidates_mock` | Mock LCMGM latent space 候选生成 | target_family, constraints, max_candidates | candidates, latent_constraints_summary | Mock | **mock_only** | LCMGM model |
| `enumerate_abx3_candidates` | Cartesian product ABX₃ 候选枚举 + 电荷中性检查 | A/B/X_site_options, max_candidates | candidates with tf/μ/charge | 真实计算 | — | — |
| `enumerate_double_perovskites` | A₂BB'X₆ 双钙钛矿枚举 (B≠B') | A/B/B'/X_site_options | candidates with tf/μ/charge | 真实计算 | — | — |
| `enumerate_2d_perovskites` | 2D RP/DJ 钙钛矿枚举 + spacer 选择 | spacer_options, inorganic_layer_options, n_values, phase_type | candidates | 真实计算 | — | — |
| `smact_filter_candidates` | Mock SMACT 电荷中性/电负性规则过滤 | candidates, rule_set | passed/rejected candidates, filter_summary | Mock | **mock_only** | SMACT |
| `check_charge_neutrality` | 化学式解析 + 氧化态查表验证电荷中性 | formula, oxidation_states (optional) | is_neutral, total_charge, composition | 真实计算 | — | — |
| `compute_goldschmidt_tolerance_factor` | t = (rA+rX)/(√2·(rB+rX)) | r_A, r_B, r_X (Angstrom) | tolerance_factor, likely_perovskite, interpretation | 真实计算 | — | — |
| `compute_octahedral_factor` | μ = rB/rX | r_B, r_X (Angstrom) | octahedral_factor, likely_stable, interpretation | 真实计算 | — | — |
| `build_initial_structure_mock` | Mock CIF lattice template 填充 | formula, structure_type, lattice_constant | structure_id, cif_string, lattice_parameters | Mock | **mock_only** | pymatgen |
| `write_cif_with_pymatgen_mock` | Mock pymatgen CIF writer stub | structure_record | cif_string, formula | Mock | **mock_only** | pymatgen |
| `prepare_qe_relax_input` | Mock QE pw.x relax 输入卡生成 | structure_id, functional, spin_polarized | input_files, calculation_plan | Mock | **mock_only** | QE pw.x |
| `prepare_mp_like_vasp_input` | Mock VASP INCAR/KPOINTS 输入卡生成 | structure_id, workflow_type | incar_tags, kpoints_plan, potcar_suggestions | Mock | **mock_only** | VASP |
| `query_materials_database_mock` | Mock 跨数据库查询 (MP/OQMD/NOMAD/OPTIMADE) | formula, database | records with formula, bandgap, formation_energy | Mock | **mock_only** | MP/OQMD/NOMAD/OPTIMADE API |
| `deduplicate_known_materials` | 化学式匹配去重（对照已知材料列表） | candidates, database_records | novel_candidates, duplicate_candidates, novelty_summary | 真实计算 | — | — |
| `compute_formation_energy` | ΔH_f = E_total - Σ(n_i·μ_i) | total_energy_eV, reference_energies, composition | formation_energy_eV, formation_energy_eV_per_atom | 真实计算 | — | — |
| `compute_hull_distance_mock` | Mock 凸包距离（相稳定性） | formula, formation_energy_eV_per_atom | hull_distance_eV_per_atom, stable_flag, decomposition_products | Mock | **mock_only** | pymatgen PhaseDiagram |
| `rank_material_targets` | 多目标 min-max 归一化 + 加权求和排序 | candidates, weights | ranked_candidates, weights_used, scoring_explanation | 真实计算 | — | — |
| `build_hhpm_candidate` | HHPM 单层组成构建器 | organic_cation, metal, halide, layer_thickness | candidate formula, bandgap, octahedral_factor | 真实计算 | — | — |
| `reduce_cation_orientation_space_mock` | Mock 对称性约化有机阳离子取向空间 | candidate, symmetry_constraints | representative_configurations, reduction_ratio | Mock | **mock_only** | DFT/MD sampling |
| `prepare_aiida_hhpm_workflow_mock` | Mock AiiDA 高通量工作流准备 | candidate, code | workflow_id, workflow_steps, provenance_plan | Mock | **mock_only** | AiiDA |

#### 3.2 Mechanism Analysis — 14 工具

| Tool Name | Scientific Purpose | Inputs | Outputs | Implementation | Mock | Backend |
|-----------|-------------------|--------|---------|---------------|------|---------|
| `run_mace_md_mock` | Mock MACE-MP0 MLFF 分子动力学 | structure_id, temperature_K, time_ps | trajectory_id, frame_count, metadata | Mock | **mock_only** | MACE-MP0 |
| `load_md_trajectory` | 加载/模拟 MD 轨迹数据 | trajectory_path, format | trajectory_id, frames, metadata | 真实 I/O 模拟 | — | MD codes |
| `analyze_pdyna_descriptors_mock` | Mock PDynA 结构动力学描述符分析 | trajectory_id, perovskite_type | octahedral_tilting, a_site_orientation, local_lattice | Mock | **mock_only** | PDynA |
| `compute_octahedral_tilting` | 计算八面体倾斜角 + Glazer notation | octahedral_angles | mean_tilt_angle, glazer_notation, classification | 真实计算 | — | PDynA |
| `compute_a_site_orientation` | 计算 A 位阳离子取向序参量 S₂ | dipole_vectors, temperature_K | S2_order_parameter, rotational_disorder | 真实计算 | — | PDynA |
| `compute_defect_formation_energy` | DFT 缺陷形成能 ΔH_f(D,q) + 缺陷能级 | total_energies, chemical_potentials, charge_state | formation_energy_eV, defect_level_category | 真实计算 | — | VASP/QE |
| `compute_migration_barrier` | NEB 离子迁移活化能 + 迁移性 | neb_energies, migration_path | migration_barrier_eV, mobility_assessment | 真实计算 | — | VASP NEB |
| `build_ionmonger_input` | 构建 IonMonger 漂移扩散输入 (n-i-p/p-i-n) | device_stack, cell_area, ion_properties | ionmonger_input, parameter_summary | 真实计算 | — | IonMonger |
| `run_ionmonger_simulation_mock` | Mock IonMonger J-V/迟滞/阻抗模拟 | ionmonger_input, mode, scan_rate | jv_curves, hysteresis_metrics, impedance_data | Mock | **mock_only** | IonMonger/gpvdm |
| `parse_hysteresis_curve` | 解析正反扫 J-V 曲线 + 迟滞指数 + 机理解释 | forward_jv, reverse_jv | hysteresis_index, classification, mechanism_hints | 真实计算 | — | — |
| `compute_band_alignment` | 钙钛矿/传输层带阶偏移 + ETL/HTL 评估 | perovskite_cbm_vbm, contact_cbm_vbm | band_offset_eV, favorable_extraction | 真实计算 | — | DFT |
| `infer_interface_recombination_mechanism` | Band alignment/TRPL/EIS/JV 证据链推断界面复合 | band_alignment, trpl_data, eis_data, jv_metrics | recombination_mechanism, confidence, evidence_table | 真实推理 | — | 多源数据 |
| `infer_dynamic_instability_mechanism` | PDynA + 离子迁移 → 不稳定性机理综合推断 | pdyna_descriptors, migration_barrier, device_metrics | instability_mechanism, risk_assessment | 真实推理 | — | 多源数据 |
| `build_mechanism_evidence_table` | 聚合 DFT/MD/device/char 结果为发表级证据表 | claims, evidence_sources | evidence_table, confidence_scores | 真实数据聚合 | — | — |

> 注: 所有 mechanism 工具的"真实计算"仅指数学运算（如公式计算、逻辑推理），实际输入数据来源于 mock/硬编码参考值。
> 在 Phase 1 中，不执行任何 DFT、MD、NEB 计算，不提交 HPC 作业。

#### 3.3 Characterization & Prediction — 19 工具

| Tool Name | Scientific Purpose | Inputs | Outputs | Implementation | Mock | Backend |
|-----------|-------------------|--------|---------|---------------|------|---------|
| `load_pl_video_metadata` | 加载/模拟 in-situ PL 视频元数据 | video_path, fps | video_id, fps, frame_count, wavelength_nm | Mock | **mock_only** | OpenCV |
| `extract_temporal_pl_features_mock` | Mock PL 动力学特征提取 | video_id | nucleation_rate, crystallization_rate, spatial_uniformity | Mock | **mock_only** | scipy |
| `predict_pce_from_pl_video_mock` | Mock PL 特征 → PCE 启发式公式预测 | pl_features | predicted_pce_percent, confidence | Mock | **mock_only** | ML model |
| `compute_xai_attribution_mock` | Mock XAI 归因分析 | sample_features | attribution_map, top_feature | Mock | **mock_only** | Perovskite-XAI |
| `recommend_process_window` | 规则基反溶剂/退火窗口推荐 | process_variables, characterization_summary | recommended_window, risk_level | **真实计算** | — | — |
| `segment_sem_image_mock` | Mock SEM 语义分割 (perovskite/PbI₂/pinhole) | image_path, classes | segmentation_id, class_area_fraction | Mock | **mock_only** | PerovSegNet |
| `quantify_phase_fraction` | 相面积分数 + 薄膜质量解读 | segmentation_result | phase_fractions, film_quality_interpretation | **真实计算** | — | — |
| `compute_grain_size_distribution_mock` | Mock 晶粒尺寸统计 | segmentation_id | mean_grain_size_nm, median_grain_size, grain_count | Mock | **mock_only** | scikit-image |
| `compute_pinhole_density` | 针孔密度 + 严重度分级 | class_area_fraction, image_area_um2 | pinhole_density_per_um2, severity | **真实计算** | — | — |
| `score_film_morphology` | 加权形貌评分 (相纯度/晶粒/针孔) | phase_fraction, grain_statistics, pinhole_metrics | morphology_score, component_scores, interpretation | **真实计算** | — | — |
| `parse_jv_curve` | J-V 曲线解析 (Voc 零交叉, Jsc V=0, FF MPP, PCE) | voltage_V, current_density_mA_cm2 | voc_V, jsc_mA_cm2, ff_percent, pce_percent | **真实计算** | — | scipy |
| `analyze_hysteresis` | 迟滞指数 HI = |PCE_rev−PCE_fwd|/max(PCE)×100% | forward_metrics, reverse_metrics | hysteresis_index_percent, severity, mechanism_hints | **真实计算** | — | — |
| `integrate_eqe_spectrum` | EQE 梯形积分 vs AM1.5G → Jsc | wavelength_nm, eqe_percent | integrated_jsc_mA_cm2, am15g_reference | **真实计算** | — | scipy |
| `analyze_stability_curve` | T80/T90 线性插值 + 降解速率 | time_h, normalized_pce, condition | t80_h, t90_h, degradation_rate_percent_per_1000h | **真实计算** | — | scipy |
| `featurize_device_record` | One-hot 编码 + 数值归一化 → ML 特征向量 | device_record | feature_vector, feature_names | **真实计算** | — | — |
| `train_property_model_mock` | Mock RF/XGBoost/GP 训练 | dataset, target, model_type | model_id, training_metrics | Mock | **mock_only** | scikit-learn/XGBoost |
| `predict_device_property_mock` | Mock 器件性能预测 | device_record, model_id | predicted_pce, predicted_voc, predicted_ff | Mock | **mock_only** | ML model |
| `explain_prediction_mock` | Mock SHAP/LIME 特征归因 | device_record, model_id | feature_contributions, top_feature | Mock | **mock_only** | SHAP/LIME |
| `validate_device_claim` | 规则基证据评分 (PCE/统计/稳定性/语言) | claim, statistics, metrics, stability | validity_score, evidence_gaps, recommendation | **真实计算** | — | — |

---

## 4. 工具链作用说明

### 4.1 文献解析与逆向配方工程

**科学问题**: 如何从已发表论文中自动提取钙钛矿组成、反溶剂窗口、退火条件、迟滞指数等结构化配方参数？

**当前状态**: MCP 工具层尚未实现文献解析工具。相关外部工具 (Docling, ChemDataExtractor, RDKit, LangGraph, Neo4j) 已在 `.claude/skills/perovskite-mcp-doc-writer/references/perovskite_toolchain_taxonomy.md` 中分类整理，但尚未封装为 MCP 工具。

**依赖的外部工具链**:
```
Docling (PDF 解析) → ChemDataExtractor (NER 化学实体提取) → RDKit (结构标准化)
    → LangGraph (多步 Agent 编排) → Neo4j (配方知识图谱) → OPTIMADE/NOMAD (数据库交叉验证)
```

**当前可用的间接支持工具**:
- `query_materials_database_mock` — 模拟跨数据库检索已知材料
- `deduplicate_known_materials` — 化学式匹配去重（可作为文献对比基础）
- `check_charge_neutrality` — 验证文献中化学式是否电荷平衡
- `validate_device_claim` — 规则基证据评分（评估文献声称的合理性）

**待封装 MCP 工具** (Phase 2+):
- `parse_literature_pdf` — Docling 深度文档结构理解
- `extract_recipe_entities` — ChemDataExtractor 化学实体 NER
- `build_recipe_knowledge_graph` — LangGraph + Neo4j 构建配方图谱
- `query_recipe_database` — Cypher 查询配方图谱
- `reverse_engineer_recipe` — 从性能目标反推候选配方

### 4.2 材料设计与热力学稳定性筛选

**科学问题**: 如何从元素周期表出发，高通量生成候选钙钛矿组成，筛选无铅、稳定、带隙合适（1.0–2.0 eV）的候选材料？

**工具链 1: LCMGM → Enumerate → SMACT → Stability Screening**
```
generate_lcmgm_candidates_mock → enumerate_abx3_candidates → smact_filter_candidates
    → compute_goldschmidt_tolerance_factor → compute_octahedral_factor
    → compute_formation_energy → compute_hull_distance_mock → rank_material_targets
```

**工具链 2: Database Query → Dedup → Rank**
```
query_materials_database_mock → deduplicate_known_materials → rank_material_targets
    → build_initial_structure_mock → write_cif_with_pymatgen_mock
```

**工具链 3: DFT Preparation**
```
build_initial_structure_mock → prepare_qe_relax_input / prepare_mp_like_vasp_input
```

**工具链 4: HHPM → AiiDA Workflow**
```
build_hhpm_candidate → reduce_cation_orientation_space_mock → prepare_aiida_hhpm_workflow_mock
```

**已实现的科学计算能力**:
- Goldschmidt 容忍因子: `t = (rA + rX) / (√2·(rB + rX))` — 判断钙钛矿结构是否几何稳定
- 八面体因子: `μ = rB / rX` — 判断 BX₆ 八面体是否几何合理
- 形成能: `ΔH_f = E_total - Σ(n_i·μ_i)` — 判断热力学稳定性
- 多目标排序: min-max 归一化 + 加权求和 — bandgap、hull distance、toxicity、cost、novelty

### 4.3 机理分析与器件退化模拟

**科学问题**: 如何解释八面体倾斜、A 位阳离子旋转、离子迁移和器件 J-V 迟滞之间的关系？什么导致钙钛矿太阳能电池的性能衰减？

**工具链 1: MLFF-MD → 结构动力学 → 不稳定性推断**
```
run_mace_md_mock → load_md_trajectory → analyze_pdyna_descriptors_mock
    → compute_octahedral_tilting → compute_a_site_orientation
    → infer_dynamic_instability_mechanism
```

**工具链 2: DFT 缺陷/迁移 → 漂移扩散模拟 → J-V 迟滞**
```
compute_defect_formation_energy → compute_migration_barrier
    → build_ionmonger_input → run_ionmonger_simulation_mock
    → parse_hysteresis_curve → infer_dynamic_instability_mechanism
```

**工具链 3: 带阶对齐 → 界面复合机理 → 证据表**
```
compute_band_alignment → infer_interface_recombination_mechanism
    → build_mechanism_evidence_table
```

**已实现的推理能力**:
- 八面体倾斜角计算 + Glazer notation 分类 (a⁰a⁰a⁰, a⁰a⁰c⁻, a⁻a⁻c⁺, a⁻b⁺c⁻ 等)
- A 位取向序参量 S₂ (0 = 完全无序, 1 = 完全有序)
- 缺陷形成能分级 (shallow donor/acceptor, deep trap, compensating center)
- 离子迁移势垒 + 迁移性评估 (immobile/slow/fast/ultra-fast)
- 迟滞指数 HI + 严重度分级 (negligible/low/moderate/severe)
- 带阶偏移 + 载流子提取方向判断
- 多源证据链融合 + 置信度评分

> 注: Phase 1 中所有机理分析工具的输入数据均为确定性 mock/hard-coded 值。
> 例如 `compute_defect_formation_energy` 不会提交 VASP 作业，而是对用户提供的 DFT 总能量和化学势进行数学运算。

### 4.4 表征预测与形貌/性能分析

**科学问题**: 如何从 SEM 图像、PL 视频、J-V 曲线、EQE 谱、稳定性数据中提取钙钛矿薄膜和器件性能指标？

**工具链 1: PL Video → Features → PCE Prediction → Process Window**
```
load_pl_video_metadata → extract_temporal_pl_features_mock
    → predict_pce_from_pl_video_mock → compute_xai_attribution_mock
    → recommend_process_window
```

**工具链 2: SEM → Segmentation → Grain/Pinhole → Morphology Score**
```
segment_sem_image_mock → quantify_phase_fraction
    → compute_grain_size_distribution_mock → compute_pinhole_density
    → score_film_morphology
```

**工具链 3: JV → Hysteresis → EQE → Stability → Validation**
```
parse_jv_curve → analyze_hysteresis → integrate_eqe_spectrum
    → analyze_stability_curve → validate_device_claim
```

**工具链 4: Device Record → Featurization → ML → Explanation**
```
featurize_device_record → train_property_model_mock
    → predict_device_property_mock → explain_prediction_mock
```

**真实计算能力 (11 个工具)**:
- J-V 解析: Voc (零交叉线性插值), Jsc (V=0 外推), FF (最大功率点), PCE
- 迟滞分析: HI = |PCE_rev - PCE_fwd| / max(PCE) × 100%
- EQE 积分: 梯形积分 vs AM1.5G 参考光谱
- 稳定性: T80/T90 线性插值, 降解速率 log-linear 拟合
- 薄膜形貌: 加权评分 (相纯度 0.35 + 晶粒尺寸 0.30 + 针孔覆盖 0.35)
- 器件 featurization: One-hot 编码 + Min-Max 归一化
- 声称验证: 规则基多维度证据评分

### 4.5 自驱动实验优化闭环

**科学问题**: 如何实现贝叶斯优化驱动的闭环实验 — 从实验建议到液体处理、到表征、到下一轮建议？

**当前状态**: 尚未实现任何实验设备控制 MCP 工具。相关外部工具 (Phoenics, EDBO, BoTorch, ChemOS 2.0, AlabOS, Opentrons, Bluesky, PyVISA) 已在 taxonomy 文档中分类整理。

**安全标注**: 所有涉及液体处理 (DMF/DMSO/GBL/CB 有机溶剂)、铅盐 (PbI₂/PbBr₂)、退火 (100-150°C)、旋涂 (3000-6000 rpm)、激光激发 (PL)、电子束 (SEM) 的工具均标记为：
> "mock-only at MVP stage; real execution requires human approval, permission control, logging, and safety interlocks."

### 4.6 数据管理、溯源和论文证据链

**科学问题**: 如何保证论文声称 (claim) 能从实验/计算原始数据完整追溯到证据表？

**已实现**:
- `build_mechanism_evidence_table` — 将多个证据源 (DFT, MD, EIS, TRPL, JV, PDynA) 聚合为发表级证据表，包含 claim、evidence、source、reliability、confidence 字段
- `prepare_aiida_hhpm_workflow_mock` — Mock AiiDA provenance 计划

**待实现** (Phase 2+):
- PostgreSQL 关系数据库存储结构化实验/计算数据
- MinIO 对象存储大文件 (CIF, 轨迹, 图像)
- Neo4j 图数据库存储材料-工艺-性能关系
- NOMAD 数据仓库上传/检索
- MLflow 实验追踪
- AiiDA provenance 完整计算溯源图

---

## 5. Mock-only 工具清单

### Table 4. Mock vs Real Computation

**Mock 工具总计: 22 个** (占全部 58 个工具的 38%)

#### 5.1 Materials Design Mock 工具 (10)

| Tool | Why Mock | What Needed for Real | Risk Level |
|------|---------|---------------------|------------|
| `generate_lcmgm_candidates_mock` | LCMGM 需要预训练模型权重 + PyTorch 环境 | LCMGM model weights, GPU | 低 (纯计算) |
| `smact_filter_candidates` | SMACT 需要 pip install smact (可选依赖) | SMACT Python 包 | 低 (纯计算) |
| `build_initial_structure_mock` | 需要 pymatgen 生成真实 CIF | pymatgen ≥2022 | 低 (纯计算) |
| `write_cif_with_pymatgen_mock` | 需要 pymatgen CifWriter | pymatgen ≥2022 | 低 (纯计算) |
| `prepare_qe_relax_input` | 需要 QE pseudopotential 库 + pw.x PATH | QE pw.x, pseudopotential 库 | 中 (HPC 作业) |
| `prepare_mp_like_vasp_input` | 需要 VASP license + POTCAR 库 | VASP license, POTCAR | 中 (商业软件) |
| `query_materials_database_mock` | 需要 MP/OQMD/NOMAD API keys + internet | API keys, mp-api, nomad-lab 等 | 低 (REST API) |
| `compute_hull_distance_mock` | 需要 pymatgen PhaseDiagram 构建凸包 | pymatgen, competing phases 数据 | 低 (纯计算) |
| `reduce_cation_orientation_space_mock` | 需要 DFT/MD 采样有机阳离子旋转自由度 | VASP/QE + 后处理脚本 | 高 (DFT 计算) |
| `prepare_aiida_hhpm_workflow_mock` | 需要 AiiDA profile + daemon + code node | AiiDA ≥2.0, verdi setup | 高 (HPC 编排) |

#### 5.2 Mechanism Mock 工具 (3)

| Tool | Why Mock | What Needed for Real | Risk Level |
|------|---------|---------------------|------------|
| `run_mace_md_mock` | 需要 MACE-MP0 模型 + GPU + ASE | MACE-MP0 model, GPU node, MACE_MODEL_PATH | 中 (GPU 计算) |
| `analyze_pdyna_descriptors_mock` | 需要 PDynA 包 + 真实 MD 轨迹 | PDynA clone, ASE, numpy, scipy | 中 (后处理) |
| `run_ionmonger_simulation_mock` | 需要 MATLAB + PDE Toolbox + IonMonger 源码 | MATLAB R2020a+, IONMONGER_PATH | 高 (MATLAB license) |

#### 5.3 Characterization Mock 工具 (9)

| Tool | Why Mock | What Needed for Real | Risk Level |
|------|---------|---------------------|------------|
| `load_pl_video_metadata` | 需要 OpenCV + 真实视频文件 | OpenCV, video files | 低 (I/O) |
| `extract_temporal_pl_features_mock` | 需要 scipy + 真实 PL 时间序列 | scipy, PL kinetics data | 低 (后处理) |
| `predict_pce_from_pl_video_mock` | 需要训练好的 ML 模型 (XGBoost/NN) | 模型权重, 训练数据 | 低 (推断) |
| `compute_xai_attribution_mock` | 需要 Perovskite-XAI 模型 + SHAP | Perovskite-XAI, SHAP | 低 (推断) |
| `segment_sem_image_mock` | 需要 PerovSegNet U-Net 模型 + 真实 SEM 图像 | PerovSegNet weights, GPU | 中 (GPU 推断) |
| `compute_grain_size_distribution_mock` | 需要 scikit-image + 真实分割 mask | scikit-image, SEM segmentation | 低 (后处理) |
| `train_property_model_mock` | 需要 scikit-learn + XGBoost + 真实数据集 | sklearn, xgboost, device dataset | 低 (ML 训练) |
| `predict_device_property_mock` | 需要训练好的 ML 模型 | 模型文件 | 低 (推断) |
| `explain_prediction_mock` | 需要 SHAP/LIME + 训练好的模型 | SHAP, lime | 低 (解释) |

---

## 6. 轻量真实计算工具清单

以下工具执行确定性数学运算，不依赖外部软件/API key/HPC/GPU。
所有测试可在无任何外部依赖的环境中通过。

### 6.1 Materials Design 真实计算 (10)

| Tool | 计算类型 | 数学公式/算法 |
|------|---------|-------------|
| `enumerate_abx3_candidates` | Cartesian product + 电荷中性评估 | Cartesian product of A×B×X, oxidation state sum |
| `enumerate_double_perovskites` | 条件排列组合 | B ≠ B' enforcement, oxidation state check |
| `enumerate_2d_perovskites` | 条件排列组合 | spacer × inorganic × n-values, RP vs DJ structure |
| `check_charge_neutrality` | 化学式解析 + 氧化态查表 | parse elements → lookup oxidation states → sum charge |
| `compute_goldschmidt_tolerance_factor` | 容忍因子 | t = (rA + rX) / (√2 × (rB + rX)) |
| `compute_octahedral_factor` | 八面体因子 | μ = rB / rX |
| `deduplicate_known_materials` | 字符匹配去重 | formula string matching against known database records |
| `compute_formation_energy` | 形成能 | ΔH_f = E_total - Σ(n_i × μ_i) |
| `rank_material_targets` | 多目标 min-max 归一化 + 加权求和 | score = Σ(w_k × (x_k - min)/(max - min)) |
| `build_hhpm_candidate` | HHPM 组成构建 | formula = (organic)₂(metal)(halide)₄_monolayer |

### 6.2 Mechanism 真实计算 (11)

| Tool | 计算类型 | 数学公式/算法 |
|------|---------|-------------|
| `compute_octahedral_tilting` | 八面体倾斜角 + Glazer 分类 | 从 B-X-B 键角推算 tilt angle, 查表匹配 Glazer notation |
| `compute_a_site_orientation` | 序参量 S₂ | S₂ = <3cos²θ - 1>/2, 从偶极向量统计 |
| `compute_defect_formation_energy` | 缺陷形成能 | ΔH_f(D,q) = E(D,q) - E(host) + Σ(n_i·μ_i) + q(E_VBM + E_F) |
| `compute_migration_barrier` | NEB 迁移活化能 | E_a = max(E[NEB]) - min(E[NEB]), 迁移性评估 |
| `build_ionmonger_input` | 器件堆栈参数汇总 | 从 device_stack 提取层厚/doping/mobility 参数 |
| `parse_hysteresis_curve` | 迟滞指数 | HI = |PCE_rev − PCE_fwd| / max(PCE) × 100% |
| `compute_band_alignment` | 带阶偏移 | 导带/价带偏移 = ΔCBM, ΔVBM, 方向性判断 |
| `infer_interface_recombination_mechanism` | 多源证据融合推理 | 规则基推理 (band alignment + TRPL + EIS + JV) |
| `infer_dynamic_instability_mechanism` | 多源证据融合推理 | 规则基推理 (PDynA + 离子迁移 + device) |
| `build_mechanism_evidence_table` | 证据聚合 | 多源数据 → 结构化 claim/evidence/confidence 表 |
| `load_md_trajectory` | 轨迹元数据管理 | trajectory_id 查表, 生成确定性 mock metadata |

### 6.3 Characterization 真实计算 (10)

| Tool | 计算类型 | 数学公式/算法 |
|------|---------|-------------|
| `recommend_process_window` | 规则基推荐 | 从 characterization_summary 推断 antisolvent/annealing 窗口 |
| `quantify_phase_fraction` | 面积分数计算 | 各相像素数 / 总像素数 × 100%, 薄膜质量解读 |
| `compute_pinhole_density` | 针孔密度 | N_pinholes / image_area_um², 严重度分级 |
| `score_film_morphology` | 加权形貌评分 | 0.35×phase_score + 0.30×grain_score + 0.35×pinhole_score |
| `parse_jv_curve` | J-V 解析 | Voc (零交叉插值), Jsc (V=0), FF (MPP U×I), PCE |
| `analyze_hysteresis` | 迟滞分析 | HI index + 严重度 + 可能机理 |
| `integrate_eqe_spectrum` | EQE 积分 | 梯形积分 ∫(EQE×AM1.5G×e×λ/(h×c)) dλ |
| `analyze_stability_curve` | 稳定性分析 | T80/T90 线性插值, 降解速率 log-linear 拟合 |
| `featurize_device_record` | 特征工程 | one-hot encoding + min-max normalization |
| `validate_device_claim` | 证据评分 | PCE/统计/稳定性/语言 4 维度规则基评分 |

---

## 7. 如何使用这些 MCP 工具

### 7.1 安装

```bash
cd perovskite-mcp-pipeline
pip install -e ".[dev]"
```

### 7.2 运行 MCP Server

```python
from perovskite_mcp.server import create_mcp_server

server = create_mcp_server()
server.run()
```

### 7.3 启动 Web 测试控制台

```bash
perovskite-console
# 打开 http://localhost:8080
```

Web 控制台特性:
- 动态工具发现（启动时扫描所有 class-based + async-function 工具）
- 自动生成参数表单（从 type hints + docstring 推断）
- JSON 结果查看器（语法高亮, 可折叠）
- 13 条预定义工作流链（一键执行整条链）
- 侧边栏按 category 分组显示 58 个工具

### 7.4 在 Claude Code / Cursor 中配置

在 Claude Code 的 MCP 配置中添加此项目作为 MCP server，即可在对话中直接调用工具。

具体配置方式参见 [MCP 官方文档](https://modelcontextprotocol.io/)。

### 7.5 运行测试

```bash
# 运行全部测试
python -m pytest tests/ -v

# 运行特定模块测试
python -m pytest tests/test_materials_design_async_tools.py -v
python -m pytest tests/test_mechanism_tools.py -v
python -m pytest tests/test_characterization_prediction_tools.py -v

# 快速检查 (quiet mode)
python -m pytest tests/ -q
```

期望输出: `379 passed`

### 7.6 单独测试某个工具

```python
import asyncio
from perovskite_mcp.tools.materials_design import compute_goldschmidt_tolerance_factor

result = asyncio.run(compute_goldschmidt_tolerance_factor(r_A=1.88, r_B=1.19, r_X=2.20))
print(result["data"]["tolerance_factor"])   # 0.8511
print(result["data"]["interpretation"])      # Slightly distorted perovskite
```

### 7.7 验证工具发现

```python
from perovskite_mcp.web.unified_adapter import UnifiedToolRegistry
r = UnifiedToolRegistry()
r.discover_all()
print(f"Total tools: {r.tool_count}")       # 58
print(f"Categories: {r.categories}")         # ['characterization_prediction', 'materials_design', 'mechanism']
```

---

## 8. 后续开发路线

### Table 5. Next Integration Priority

| Priority | Backend / Library | Target MCP Tools | Expected Value | Difficulty |
|----------|------------------|-----------------|----------------|------------|
| **P0** | Docling + ChemDataExtractor | 新建 `parse_literature_pdf`, `extract_recipe_entities` | 打通文献→结构化数据→配方推荐全链路 | 中 (需要 PDF 解析 + NER 模型) |
| **P0** | Perovskite Database (perovskitedatabase.com) | 新建 `query_perovskite_database` | 获取已有实验数据作为 baselines | 低 (REST API) |
| **P1** | SMACT | `smact_filter_candidates` → 真实 SMACT 规则 | 用真实化学规则替代启发式 mock | 低 (pip install smact) |
| **P1** | pymatgen | `build_initial_structure_mock`, `write_cif_with_pymatgen_mock`, `compute_hull_distance_mock` | 真实 CIF 生成 + 凸包相稳定性 | 低 (pip install pymatgen) |
| **P1** | Materials Project API | `query_materials_database_mock`, `materials_project_query` | 真实 DFT 数据查询 (带隙/形成能/相图) | 低 (API key) |
| **P1** | OQMD + NOMAD + OPTIMADE | `query_materials_database_mock` | 跨数据库交叉验证 | 中 (多 API) |
| **P2** | scikit-image + PerovSegNet | `segment_sem_image_mock`, `compute_grain_size_distribution_mock` | 真实 SEM 图像分割 + 晶粒统计 | 中 (GPU 推断) |
| **P2** | OpenCV + scipy.signal | `load_pl_video_metadata`, `extract_temporal_pl_features_mock` | 真实 PL 视频处理 | 低 (纯软件) |
| **P2** | SHAP/LIME + scikit-learn/XGBoost | `train_property_model_mock`, `explain_prediction_mock` | 真实 ML 训练 + 解释 | 低 (纯软件) |
| **P3** | PDynA | `analyze_pdyna_descriptors_mock` | 真实 MD 轨迹结构动力学分析 | 中 (安装配置) |
| **P3** | MACE-MP0 | `run_mace_md_mock` | 真实 MLFF 分子动力学 | 高 (GPU + 模型) |
| **P3** | IonMonger / gpvdm | `run_ionmonger_simulation_mock` | 真实漂移扩散模拟 | 高 (MATLAB 或 C) |
| **P4** | AiiDA + atomate2 | `prepare_aiida_hhpm_workflow_mock`, DFT 工具 | 真实 HPC 高通量 DFT 工作流 | 高 (HPC + 配置) |
| **P4** | Quantum ESPRESSO / VASP | `prepare_qe_relax_input`, `prepare_mp_like_vasp_input` | 真实 DFT 输入生成 + 作业提交 | 高 (HPC + license) |
| **P4** | Opentrons + Bluesky + ChemOS | 新建自驱动实验 MCP 模块 | 真实实验自动化闭环 | **最高** (硬件 + 安全) |

### 优先级原则

1. **先数据后计算**: 先接入文献数据库和实验数据库 (P0)，获取真实基线数据
2. **先 Python 后 HPC**: 先接入纯 Python 工具 (pymatgen, scikit-learn, SMACT) (P1-P2)，后接入需要编译/GPU/HPC 的工具
3. **先低风险后高风险**: 先接入无安全风险的软件工具，最后接入实验硬件控制（需安全审查）

---

## 9. Claude Code 后续任务建议

以下是可直接执行的 TODO 清单：

### 立即可做

- [ ] **创建文献解析 MCP 模块**: 在 `src/perovskite_mcp/tools/literature.py` 中实现 `parse_literature_pdf` (mock)、`extract_recipe_entities` (mock)、`query_recipe_database` (mock)
- [ ] **创建 Perovskite Database 工具**: 接入 https://perovskitedatabase.com REST API，实现 `query_perovskite_database` (real)
- [ ] **补齐 `smact_filter_candidates` 真实后端**: pip install smact，将 mock 实现替换为真实 SMACT 调用
- [ ] **补齐 `build_initial_structure_mock` pymatgen 真实后端**: 替换 lattice template 为真实 pymatgen Structure 对象
- [ ] **补齐 `write_cif_with_pymatgen_mock` 真实后端**: 使用 pymatgen CifWriter 生成真实 CIF
- [ ] **补齐 `compute_hull_distance_mock` 真实后端**: 使用 pymatgen PhaseDiagram 构建真实凸包
- [ ] **接入 Materials Project API**: 创建 MP_API_KEY 配置，实现真实 MP 查询
- [ ] **部分工具缺少 docstring**: `tools/materials_design/` 下 class-based 工具的 docstring 中英文不统一，需规范化

### 短期可做

- [ ] **为所有工具补充 Google-style docstring**: 确保参数和返回值在 docstring 中有明确描述
- [ ] **创建 `src/perovskite_mcp/adapters/literature_adapters.py`**: 包含 DoclingAdapter, ChemDataExtractorAdapter, RDKitAdapter, LangGraphAdapter, Neo4jAdapter
- [ ] **创建 `src/perovskite_mcp/adapters/experiment_adapters.py`**: 包含 PhoenicsAdapter, EDBOAdapter, ChemOSAdapter, OpentronsAdapter, BlueskyAdapter
- [ ] **更新 `config/tools.yaml`** 的工具数量注释（大标题目前写 "38 tools registered"）
- [ ] **统一 `_ok/_err` 辅助函数**: 当前三个工具模块各自复制了 `_ok`/`_err`，可提取到 `perovskite_mcp/utils.py` 共享
- [ ] **补充 Web 控制台错误处理**: `tools/materials_design/` class-based 工具的参数表单生成可能存在 enum 缺失

### 需外部条件就绪后做

- [ ] **MACE-MP0 真实 MD**: 需要 GPU node + MACE model weights
- [ ] **PDynA 真实分析**: 需要真实 MD 轨迹数据
- [ ] **IonMonger 真实模拟**: 需要 MATLAB license + IonMonger 源码
- [ ] **AiiDA 真实工作流**: 需要 AiiDA profile + HPC account + code nodes
- [ ] **量子化学代码真实输入生成**: 需要 VASP license / QE pseudopotential 库
- [ ] **自驱动实验 MCP 模块**: 需要 Opentrons OT-2 / 其他实验硬件

---

## 10. 附录: 文件清单

### 源代码文件

```
src/perovskite_mcp/
├── __init__.py
├── base_tool.py                  # MCPBaseTool 抽象基类
├── config.py                     # YAML 配置加载
├── registry.py                   # ToolRegistry 单例
├── schemas.py                    # MCPToolInput/MCPToolOutput
├── server.py                     # FastMCP 服务器入口
├── adapters/
│   ├── mechanism_adapters.py     # 7 个机理分析适配器
│   ├── characterization_adapters.py # 7 个表征预测适配器
│   └── materials_design_adapters.py # 11 个材料设计适配器
├── tools/
│   ├── mechanism.py              # 14 个机理分析工具 (1523 行)
│   ├── characterization_prediction.py # 19 个表征预测工具 (1273 行)
│   └── materials_design.py       # 20 个材料设计工具 (1622 行)
└── web/
    ├── __init__.py
    ├── api.py                    # FastAPI 路由
    ├── unified_adapter.py        # UnifiedToolRegistry 统一适配层
    ├── parameter_schema.py       # 参数自动推断
    └── static/
        └── console.html          # Web 控制台前端 (798 行)
```

### 类基工具文件

```
tools/materials_design/
├── __init__.py
├── tolerance_factor.py           # GoldschmidtToleranceFactor
├── octahedral_factor.py          # OctahedralFactor
├── candidate_generator.py        # ABX3CandidateGenerator
├── structure_builder.py          # StructureBuilder
└── materials_project_query.py    # MaterialsProjectQuery
```

### 测试文件

```
tests/
├── __init__.py
├── test_base_tool.py             # 13 tests
├── test_mechanism_tools.py       # 80 tests
├── test_characterization_prediction_tools.py # 112 tests
├── test_materials_design_tools.py # 30 tests
└── test_materials_design_async_tools.py # 144 tests
```

### 配置文件

```
config/
└── tools.yaml                    # 58 个工具注册 + 13 pipeline templates
pyproject.toml                    # 项目元数据 + 依赖
README.md                         # 项目文档
.claude/skills/perovskite-mcp-doc-writer/ # 文档生成 skill
```

---

*文档由 perovskite-mcp-doc-writer 扫描仓库后生成*
*最后更新: 2026-05-22*
*工具总数: 58 | 测试: 379 passed | 适配器: 25 stubs*
