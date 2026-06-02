# Perovskite MCP 工具链分类体系

> 面向钙钛矿材料研究的端到端 MCP 工具链分类。
> 每个分类包含：外部工具/库/数据库 → MCP 封装 → Agent Lab 集成。

---

## 1. 文献解析与逆向配方工程

**目标**: 从已发表文献中自动提取钙钛矿组成、制备条件、器件性能，构建结构化配方知识图谱。

### 外部工具链

| 工具 | 类型 | 用途 | MCP 状态 |
|------|------|------|----------|
| **Docling** (IBM) | PDF 解析 | 深度文档结构理解，表格/图文提取 | 待封装 |
| **ChemDataExtractor** | NLP + NER | 从文本中提取化学实体 (材料、数值、单位) | 待封装 |
| **RDKit** | 化学信息学 | 分子指纹、结构标准化、相似度搜索 | 待封装 |
| **LangGraph** | Agent 编排 | 多步文献解析 Agent 工作流 | 待封装 |
| **Neo4j** | 图数据库 | 配方知识图谱存储与查询 | 待封装 |
| **OPTIMADE** | 数据库 API | 跨数据库材料搜索 | query_materials_database_mock |
| **Perovskite Database** | 领域数据库 | 钙钛矿器件性能数据库 | 待封装 |
| **NOMAD PSC** | 领域数据库 | 钙钛矿太阳能电池原始/处理数据 | query_materials_database_mock |

### 期望 MCP 工具

- `parse_literature_pdf` — Docling → 结构化 JSON
- `extract_recipe_entities` — ChemDataExtractor → 组成/条件/性能三元组
- `build_recipe_knowledge_graph` — LangGraph + Neo4j
- `query_recipe_database` — Cypher/Neo4j 查询配方图谱
- `reverse_engineer_recipe` — 从性能目标反推候选配方

---

## 2. 材料设计与热力学筛选

**目标**: 高通量生成候选钙钛矿组成、结构，通过容忍因子/形成能/凸包距离等热力学筛选缩小搜索空间。

### 外部工具链

| 工具 | 类型 | 用途 | MCP 状态 |
|------|------|------|----------|
| **LCMGM** | 生成模型 | 晶格约束 latent space → 候选组成 | generate_lcmgm_candidates_mock |
| **SMACT** | 筛选规则 | 电荷中性、电负性、几何筛选 | smact_filter_candidates |
| **pymatgen** | 材料学库 | 结构生成、对称性分析、CIF I/O、相图 | build_initial_structure_mock, write_cif_with_pymatgen_mock |
| **Materials Project** | DFT 数据库 | 结构、形成能、带隙、相图 | query_materials_database_mock, materials_project_query |
| **OPTIMADE** | 联合查询 API | 跨 MP/OQMD/NOMAD/COD/ICSD 统一搜索 | query_materials_database_mock |
| **OQMD** | DFT 数据库 | 热力学数据、形成能 (1M+ 化合物) | query_materials_database_mock |
| **AiiDA** | 工作流管理 | 计算 provenance 追踪、高通量自动化 | prepare_aiida_hhpm_workflow_mock |
| **atomate2** | 工作流库 | 预定义 VASP/QE 工作流 (relax, band, NEB) | 适配器 stub |
| **Quantum ESPRESSO** | DFT 代码 | 平面波 DFT (开源, 适合 HPC) | prepare_qe_relax_input |
| **VASP** | DFT 代码 | 平面波 PAW DFT (商业, Materials Project 标准) | prepare_mp_like_vasp_input |

### 已实现 MCP 工具

20 个 async-function 工具 + 5 个 class-based 工具。

核心计算:
- Goldschmidt tolerance factor: `t = (rA + rX) / (√2 * (rB + rX))`
- Octahedral factor: `μ = rB / rX`
- Formation energy: `ΔH_f = E_total - Σ(n_i * μ_i)`
- Multi-objective ranking: min-max normalization + weighted sum

---

## 3. 机理分析

**目标**: 从 DFT 缺陷计算、NEB 迁移势垒、MD 动力学模拟、漂移扩散模拟中提取钙钛矿器件退化机理。

### 外部工具链

| 工具 | 类型 | 用途 | MCP 状态 |
|------|------|------|----------|
| **MACE / MACE-MP0** | MLFF | 通用机器学习力场分子动力学 | run_mace_md_mock |
| **ASE** | 原子模拟 | 结构操作、MD 引擎接口 | 间接使用 |
| **PDynA** | 结构分析 | 八面体倾斜、A 位取向、局域晶格 | analyze_pdyna_descriptors_mock |
| **DFT defect workflow** | DFT | 缺陷形成能、转变能级 | compute_defect_formation_energy |
| **NEB** | 过渡态 | 离子迁移路径与活化能 | compute_migration_barrier |
| **IonMonger** | 漂移扩散 | MATLAB 离子-电子耦合模拟 | run_ionmonger_simulation_mock |
| **gpvdm / OghmaNano** | 漂移扩散 | 开源 (Python/C) 替代 IonMonger | GpvdmAdapter stub |
| **SIMsalabim** | 漂移扩散 | 另一开源选项 | 待评估 |
| **SHAP / LIME** | XAI | 模型解释、特征归因 | explain_prediction_mock |

### 已实现 MCP 工具

14 个 mechanism 工具，覆盖 3 大工作流:
1. MLFF-MD → 结构动力学 → 不稳定性推断
2. DFT 缺陷/迁移 → 漂移扩散模拟 → J-V 迟滞
3. 带阶对齐 → 界面复合机理推断 → 证据表

---

## 4. 表征预测

**目标**: 从 PL 视频、SEM 图像、J-V/EQE/稳定性曲线中提取钙钛矿薄膜和器件性能参数。

### 外部工具链

| 工具 | 类型 | 用途 | MCP 状态 |
|------|------|------|----------|
| **Perovskite-XAI** | XAI | SHAP/Grad-CAM 归因于 PL 视频特征 | compute_xai_attribution_mock |
| **PerovSegNet** | 语义分割 | U-Net 分割钙钛矿/PbI₂/pinhole | segment_sem_image_mock |
| **scipy** | 科学计算 | 信号处理、插值、拟合 | 11 个 real 计算工具使用 |
| **lmfit** | 曲线拟合 | 非线性最小二乘拟合 (TRPL 寿命等) | 待集成 |
| **scikit-image** | 图像分析 | 晶粒检测、分水岭分割 | compute_grain_size_distribution_mock |
| **OpenCV** | 图像/视频 | PL 视频帧提取、光流分析 | load_pl_video_metadata |
| **J-V parser** | 解析器 | Voc (零交叉), Jsc (V=0), FF (MPP), PCE | parse_jv_curve (real) |
| **EQE parser** | 解析器 | 梯形 EQE 积分 vs AM1.5G → Jsc | integrate_eqe_spectrum (real) |
| **stability parser** | 解析器 | T80/T90 线性插值, 降解速率 log-linear 拟合 | analyze_stability_curve (real) |

### 已实现 MCP 工具

19 个 characterization_prediction 工具，覆盖 4 大工作流:
1. PL Video → Features → PCE Prediction → Process Window
2. SEM → Segmentation → Grain/Pinhole → Morphology Score
3. J-V / EQE / Stability Curves
4. Device Records → Featurization → ML Prediction → Explanation

---

## 5. 自驱动实验

**目标**: 贝叶斯优化闭环实验设计，由 MCP 工具控制液体处理、旋涂、退火、表征设备。

### 外部工具链

| 工具 | 类型 | 用途 | MCP 状态 |
|------|------|------|----------|
| **Phoenics** | 贝叶斯优化 | 化学空间探索与实验建议 | 待封装 |
| **EDBO** | 贝叶斯优化 | 实验设计贝叶斯优化 | 待封装 |
| **BoTorch** | 贝叶斯优化 | PyTorch 原生贝叶斯优化框架 | 待封装 |
| **ChemOS 2.0** | 实验编排 | 模块化自驱动实验室框架 | 待封装 |
| **AlabOS** | 实验编排 | 材料加速平台操作系统 | 待封装 |
| **Opentrons** | 液体处理 | OT-2 协议 Python API | 待封装 |
| **Bluesky** | 数据采集 | 同步辐射/实验站数据采集框架 | 待封装 |
| **PyVISA** | 仪器控制 | GPIB/USB/VISA 仪器通信 | 待封装 |

### 期望 MCP 工具

- `suggest_next_experiment` — 贝叶斯优化建议下一组实验条件
- `submit_experiment_plan` — 向 ChemOS 提交实验计划
- `query_experiment_status` — 查询实验执行状态
- `collect_characterization_data` — 从仪器采集表征数据

### 安全等级

**全部工具标记为 mock-only at MVP stage**。
涉及:
- 有机溶剂 (DMF, DMSO, GBL, CB)
- 铅盐 (PbI₂, PbBr₂, PbCl₂)
- 退火 (100-150°C)
- 旋涂 (3000-6000 rpm)
- 激光激发 (PL)
- 电子束 (SEM)

**真实执行需要**: 人工审批、权限控制、操作日志、安全联锁。

---

## 6. 数据管理与论文证据链

**目标**: 端到端实验/计算数据追踪，provenance 管理，自动生成发表级证据表。

### 外部工具链

| 工具 | 类型 | 用途 | MCP 状态 |
|------|------|------|----------|
| **PostgreSQL** | 关系数据库 | 结构化实验/计算数据存储 | 待集成 |
| **MinIO** | 对象存储 | 大文件存储 (CIF, 轨迹, 图像) | 待集成 |
| **Neo4j** | 图数据库 | 材料-工艺-性能关系图谱 | 待集成 |
| **NOMAD** | 数据仓库 | 原始 DFT/实验数据上传与检索 | query_materials_database_mock |
| **AiiDA provenance** | 溯源 | 计算工作流完整溯源图 | prepare_aiida_hhpm_workflow_mock |
| **MLflow** | 实验追踪 | ML 模型训练/部署追踪 | 待集成 |
| **manuscript evidence table** | 输出 | build_mechanism_evidence_table | build_mechanism_evidence_table |

### 已实现 MCP 工具

- `build_mechanism_evidence_table` — 聚合 DFT/MD/device/characterization 结果为发表级证据表

---

## 工具统计

| 分类 | 外部工具/库数 | 已实现 MCP 工具 | 待封装 |
|------|-------------|----------------|--------|
| 1. 文献解析 | 8 | 0 | 8 |
| 2. 材料设计 | 10 | 25 | 0 |
| 3. 机理分析 | 10 | 14 | 0 |
| 4. 表征预测 | 9 | 19 | 0 |
| 5. 自驱动实验 | 8 | 0 | 8 |
| 6. 数据管理 | 7 | 2 | 5 |

**总计**: 52 个外部工具/库, 58 个已实现 MCP 工具, 21 个待封装。

---

*参考分类体系 — perovskite-mcp-doc-writer skill 使用*
