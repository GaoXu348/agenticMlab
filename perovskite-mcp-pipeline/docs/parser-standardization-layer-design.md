# 钙钛矿MCP工具链 — 结果解析标准化层设计文档

**版本**: 1.0  
**日期**: 2026-05-19  
**目标**: 为全部86个MCP工具定义统一的输出数据结构，使工具实现与数据来源解耦

---

## 目录

1. [架构概览](#1-架构概览)
2. [标准化输出模型设计](#2-标准化输出模型设计)
3. [解析器接口与基类](#3-解析器接口与基类)
4. [DFT/计算化学解析器](#4-dft计算化学解析器)
5. [实验表征解析器](#5-实验表征解析器)
6. [文献/数据库解析器](#6-文献数据库解析器)
7. [图像/显微解析器](#7-图像显微解析器)
8. [器件性能解析器](#8-器件性能解析器)
9. [解析器注册与调度](#9-解析器注册与调度)
10. [实现路线图](#10-实现路线图)

---

## 1. 架构概览

### 1.1 核心问题

当前Excel清单中的86个工具，每个都需要消费特定软件/仪器的原始输出。如果不建立标准化层，每个MCP工具都将包含大量重复的解析代码，且新支持一种DFT代码或表征格式就需要修改所有相关工具。

### 1.2 分层架构

```
┌──────────────────────────────────────────────────────────────────┐
│                    Layer 3: MCP 工具层                            │
│  BandGapTool  EffectiveMass  DOSAnalyzer  JVAnalyzer  ...       │
│  (只消费 Layer 2 的 Pydantic 模型，薄薄一层)                       │
└────────────────────────────┬─────────────────────────────────────┘
                             │
┌────────────────────────────▼─────────────────────────────────────┐
│                  Layer 2: 标准化输出模型 (Pydantic)                │
│                                                                   │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌───────────────────┐  │
│  │ScfResult │ │BandData  │ │DosData   │ │DielectricTensor   │  │
│  │(总能/力) │ │(能带结构) │ │(态密度)   │ │(介电性质)         │  │
│  └──────────┘ └──────────┘ └──────────┘ └───────────────────┘  │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌───────────────────┐  │
│  │XrdPattern│ │UvvisSpec │ │JvCurve   │ │StabilityCurve     │  │
│  │(XRD图谱) │ │(吸收光谱) │ │(JV曲线)   │ │(稳定性时序)       │  │
│  └──────────┘ └──────────┘ └──────────┘ └───────────────────┘  │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌───────────────────┐  │
│  │PlSpectrum│ │XpsSpectrum││EisData   │ │LiteratureRecord   │  │
│  │(PL光谱)  │ │(XPS谱)   │ │(EIS阻抗)  │ │(文献元数据)       │  │
│  └──────────┘ └──────────┘ └──────────┘ └───────────────────┘  │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌───────────────────┐  │
│  │AfmImage  │ │SemImage  │ │DeviceStack││FormationEnergy    │  │
│  │(AFM高度图)│ │(SEM图像) │ │(器件结构) │ │(形成能)          │  │
│  └──────────┘ └──────────┘ └──────────┘ └───────────────────┘  │
│  ┌──────────┐ ┌──────────┐                                      │
│  │DbRecord  │ │DefectResult│                                     │
│  │(标准化库记录)│ │(缺陷计算结果)│                                    │
│  └──────────┘ └──────────┘                                      │
└────────────────────────────┬─────────────────────────────────────┘
                             │
┌────────────────────────────▼─────────────────────────────────────┐
│                  Layer 1: 解析器层 (per DFT code/per instrument)   │
│                                                                   │
│  ┌─────────────┐ ┌──────────────┐ ┌──────────────┐               │
│  │VaspParser   │ │QeParser      │ │Cp2kParser    │  ← DFT代码    │
│  │OUTCAR       │ │pwscf.out     │ │cp2k.out/log  │               │
│  │vasprun.xml  │ │bands.dat     │ │.cif/.xyz     │               │
│  │EIGENVAL     │ │data-file.xml │ │               │               │
│  │DOSCAR       │ │              │ │               │               │
│  └─────────────┘ └──────────────┘ └──────────────┘               │
│  ┌─────────────┐ ┌──────────────┐ ┌──────────────┐               │
│  │XrdParser    │ │UvvisParser   │ │JvParser      │  ← 实验仪器   │
│  │.xy/.xrdml   │ │.csv/.spc     │ │.csv/.dat     │               │
│  └─────────────┘ └──────────────┘ └──────────────┘               │
│  ┌─────────────┐ ┌──────────────┐ ┌──────────────┐               │
│  │SemParser    │ │XpsParser     │ │EisParser     │               │
│  │.tif/.png    │ │.vms/.csv     │ │.z/.csv       │               │
│  └─────────────┘ └──────────────┘ └──────────────┘               │
│  ┌─────────────┐ ┌──────────────┐                                │
│  │MpApiParser  │ │NomadParser   │  ← 数据库API                   │
│  │JSON response│ │JSON/Archive  │                                │
│  └─────────────┘ └──────────────┘                                │
└──────────────────────────────────────────────────────────────────┘
```

### 1.3 设计原则

1. **工具不碰原始文件** — 每个MCP工具只消费Layer 2的Pydantic模型，永远不直接读OUTCAR/EIGENVAL/.csv
2. **一个解析器 → 一个软件/仪器** — VaspParser只处理VASP输出，不混入QE逻辑
3. **标准化模型跨源通用** — `BandStructure` 可以来自VASP、QE或Wannier90，下游工具无感知
4. **解析器可插拔** — 通过注册表发现可用解析器，新增一种DFT代码只需加一个解析器
5. **容错优先** — 解析器必须处理计算失败、文件不完整、版本差异等边界情况

---

## 2. 标准化输出模型设计

### 2.1 模型分类总览

基于Excel工具清单分析，86个工具的输出数据可归纳为以下标准化模型：

| 模型类 | 来源工具数 | 来源领域 |
|---|---|---|
| `ScfResult` | 8 | DFT I/O, 形成能, 缺陷, NEB, 电荷差分 |
| `BandStructure` | 5 | 能带计算, 有效质量, 能级匹配 |
| `DosData` | 4 | DOS分析, 能级匹配, 特征工程 |
| `FormationEnergy` | 3 | 形成能/相稳定性, 缺陷形成能 |
| `DefectResult` | 3 | 缺陷结构, 缺陷能级分类 |
| `MigrationBarrier` | 2 | 离子迁移NEB |
| `XrdPattern` | 3 | XRD峰识别, 精修, Scherrer晶粒尺寸 |
| `UvvisSpectrum` | 2 | UV-vis吸收, Tauc plot |
| `PlSpectrum` | 2 | PL光谱, TRPL寿命 |
| `XpsSpectrum` | 2 | XPS峰拟合, 化学位移 |
| `EisData` | 1 | EIS阻抗谱 |
| `JvCurve` | 3 | J-V曲线, EQE, MPP追踪 |
| `StabilityCurve` | 1 | 稳定性时序, t80/t90 |
| `AfmImage` | 1 | AFM粗糙度 |
| `SemImage` | 2 | SEM晶粒分割, 针孔检测 |
| `DeviceStack` | 2 | 器件堆栈, 合成协议 |
| `LiteratureRecord` | 8 | 论文检索, 元数据, 化学实体, 引用 |
| `DbRecord` | 5 | MP/OQMD/PerovskiteDB/NOMAD查询 |
| `DoeMatrix` | 2 | 实验设计DOE |
| `ProvenanceGraph` | 2 | 数据血缘 |

### 2.2 DFT/计算化学输出模型

```python
from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum

# =============================================================================
# 2.2.1 SCF / 几何优化结果
# =============================================================================

class ConvergenceStatus(str, Enum):
    CONVERGED = "converged"
    NOT_CONVERGED = "not_converged"
    FORCE_CONVERGED_ONLY = "force_converged_only"
    ELECTRONIC_ONLY = "electronic_only"

class ScfResult(BaseModel):
    """一次DFT SCF/几何优化计算的完整输出。

    对应工具: parse_vasp_output, parse_qe_output, parse_cp2k_output,
             compute_formation_energy, generate_defects, compute_migration_barrier
    """
    # 基本信息
    code: str = Field(..., description="DFT代码: vasp/qe/cp2k")
    code_version: str = Field("unknown", description="软件版本号")
    functional: str = Field("PBE", description="交换关联泛函")
    pseudopotential_type: str = Field("PAW", description="赝势类型: PAW/USPP/NCPP")

    # 结构和组成
    formula: str
    natoms: int
    nelectrons: float
    nkpoints: int
    nbands: int
    spin_polarized: bool = False

    # 能量（全部统一为 eV）
    total_energy_ev: float
    energy_per_atom_ev: float
    fermi_level_ev: float
    band_gap_ev: Optional[float] = None

    # 力与应力
    forces_ev_per_ang: list[list[float]] = Field(
        default_factory=list,
        description="N_atoms × 3 force matrix"
    )
    max_force_ev_per_ang: Optional[float] = None
    stress_kbar: Optional[list[float]] = Field(
        default=None,
        description="6 Voigt components: xx, yy, zz, yz, xz, xy"
    )
    pressure_kbar: Optional[float] = None

    # 收敛状态
    convergence: ConvergenceStatus
    scf_steps: int
    ionic_steps: int = 1

    # 资源消耗
    cpu_time_sec: float
    wall_time_sec: Optional[float] = None
    memory_mb: Optional[float] = None

    # 警告与元数据
    warnings: list[str] = Field(default_factory=list)
    raw_output_files: list[str] = Field(
        default_factory=list,
        description="原始输出文件清单（用于溯源）"
    )

# =============================================================================
# 2.2.2 能带结构
# =============================================================================

class KPointData(BaseModel):
    """单个k点的能带信息"""
    kpoint_index: int
    kpoint_coords: list[float]  # [kx, ky, kz] 倒空间分数坐标
    kpoint_label: Optional[str] = None  # 高对称点标签: "Γ", "X", "M", "R"
    eigenvalues_up: list[float]  # 自旋上各能带能量 (eV)
    eigenvalues_down: Optional[list[float]] = None  # 自旋下（非自旋极化时为None）
    occupations: Optional[list[float]] = None

class BandGapInfo(BaseModel):
    """带隙详细信息"""
    vbm_ev: float
    cbm_ev: float
    gap_ev: float
    is_direct: bool
    vbm_kpoint: list[float]  # VBM所在k点
    cbm_kpoint: list[float]  # CBM所在k点
    vbm_label: Optional[str] = None  # "Γ", "R", etc.
    cbm_label: Optional[str] = None
    gap_type: str = Field(
        ...,
        description="direct-Γ, indirect-R→Γ, etc."
    )

class BandStructure(BaseModel):
    """完整能带结构。

    对应工具: parse_vasp_output, parse_dos_band, compute_band_alignment
    """
    formula: str
    code: str
    spin_polarized: bool = False
    nbands: int
    nkpoints: int
    kpoints: list[KPointData]
    fermi_level_ev: float
    band_gap: BandGapInfo
    # 原始高对称路径信息（用于绘图标注）
    high_symmetry_path: Optional[list[dict]] = None

# =============================================================================
# 2.2.3 态密度 (DOS)
# =============================================================================

class DosProjection(BaseModel):
    """投影态密度 (PDOS)"""
    atom_index: int
    atom_symbol: str
    orbitals: dict[str, list[float]]  # {"s": [...], "p": [...], "d": [...]}

class DosData(BaseModel):
    """完整态密度数据。

    对应工具: parse_dos_band, featurize_dos
    """
    formula: str
    code: str
    spin_polarized: bool = False
    energy_grid: list[float]  # 能量网格 (eV)
    total_dos_up: list[float]
    total_dos_down: Optional[list[float]] = None
    integrated_dos_up: Optional[list[float]] = None
    integrated_dos_down: Optional[list[float]] = None
    projections: Optional[list[DosProjection]] = None
    fermi_level_ev: float

# =============================================================================
# 2.2.4 形成能 / 相稳定性
# =============================================================================

class DecompositionProduct(BaseModel):
    """分解产物"""
    formula: str
    material_id: Optional[str] = None
    amount: float  # 摩尔分数
    formation_energy_ev_per_atom: float

class FormationEnergy(BaseModel):
    """形成能与相稳定性分析。

    对应工具: compute_formation_energy, compute_phase_stability,
             get_decomposition_products, query_materials_project,
             compute_defect_formation_energy
    """
    formula: str
    formation_energy_ev_per_atom: float
    energy_above_hull_ev_per_atom: float
    is_stable: bool  # energy_above_hull == 0
    decomposition_products: list[DecompositionProduct] = Field(default_factory=list)
    competing_phases: list[dict] = Field(default_factory=list)
    reference_entries: list[str] = Field(default_factory=list)

# =============================================================================
# 2.2.5 缺陷计算
# =============================================================================

class DefectLevelType(str, Enum):
    SHALLOW_DONOR = "shallow_donor"
    SHALLOW_ACCEPTOR = "shallow_acceptor"
    DEEP_DONOR = "deep_donor"
    DEEP_ACCEPTOR = "deep_acceptor"
    MIDGAP = "midgap"

class DefectEntry(BaseModel):
    """单个缺陷计算结果"""
    defect_name: str  # "V_Pb^{2-}", "I_i^{1-}"
    defect_type: str  # "vacancy", "interstitial", "antisite"
    charge_state: int
    formation_energy_ev: list[float]  # vs Fermi level grid
    transition_level_ev: list[float]
    defect_level_type: DefectLevelType
    supercell_size: list[int]  # [2,2,2]

class DefectResult(BaseModel):
    """完整缺陷计算结果。

    对应工具: generate_defects, compute_defect_formation_energy,
             classify_defect_level, infer_nonradiative_recombination_mechanism
    """
    host_formula: str
    supercell_formula: str
    chemical_potentials: dict[str, float]  # 原子化学势 (eV)
    fermi_level_range: list[float]  # [E_min, E_max]
    defects: list[DefectEntry]
    # 汇总
    dominant_donors: list[str] = Field(default_factory=list)
    dominant_acceptors: list[str] = Field(default_factory=list)
    deep_trap_states: list[str] = Field(default_factory=list)

# =============================================================================
# 2.2.6 离子迁移势垒
# =============================================================================

class NebImage(BaseModel):
    """NEB路径上的一个image"""
    index: int
    energy_relative_ev: float  # 相对于初态
    force_max_ev_per_ang: float
    structure_cif: Optional[str] = None  # 可选：该image的结构

class MigrationBarrier(BaseModel):
    """NEB离子迁移势垒。

    对应工具: generate_neb_images, compute_migration_barrier
    """
    migrating_species: str
    initial_site: list[float]
    final_site: list[float]
    n_images: int
    images: list[NebImage]
    barrier_ev: float  # 正向势垒
    reverse_barrier_ev: float  # 反向势垒
    reaction_coordinate: Optional[list[float]] = None
    attempt_frequency_hz: Optional[float] = None  # 可选：跳跃频率

# =============================================================================
# 2.2.7 电荷密度差分
# =============================================================================

class ChargeTransfer(BaseModel):
    """电荷转移摘要"""
    donor_species: str
    acceptor_species: str
    electrons_transferred: float  # Bader电荷转移
    net_dipole_debye: Optional[float] = None

class ChargeDensityDifference(BaseModel):
    """电荷密度差分。

    对应工具: compute_charge_density_difference, summarize_charge_transfer
    """
    formula: str
    reference_densities: list[str] = Field(
        default_factory=list,
        description="参与差分的子系统描述"
    )
    charge_transfers: list[ChargeTransfer] = Field(default_factory=list)
    max_density_difference_e_per_ang3: float
    integration_net_electrons: float
    # 3D网格数据 (通常太大不适合放JSON, 存放路径)
    grid_file_path: Optional[str] = None
    grid_shape: Optional[list[int]] = None
```

### 2.3 光谱/表征输出模型

```python
from datetime import datetime
from typing import Literal

# =============================================================================
# 2.3.1 通用一维光谱基类
# =============================================================================

class Spectrum1D(BaseModel):
    """XRD / UV-vis / PL / XPS 等各种一维光谱的通用容器。

    所有光谱工具共享此模型，通过 spectrum_type 区分类型。
    """
    spectrum_type: str = Field(
        ...,
        description="xrd / uvvis / pl / trpl / xps / eqe / tauc"
    )
    # 数据
    x: list[float]
    y: list[float]
    x_label: str = ""  # "2θ (°)", "Wavelength (nm)", "Energy (eV)"
    y_label: str = ""  # "Intensity", "Absorbance", "PL Intensity"
    x_unit: str = ""
    y_unit: str = ""
    # 元数据
    sample_id: Optional[str] = None
    measurement_date: Optional[datetime] = None
    instrument: Optional[str] = None
    measurement_params: dict = Field(default_factory=dict)

# =============================================================================
# 2.3.2 XRD 专用分析结果
# =============================================================================

class XrdPeak(BaseModel):
    """XRD衍射峰"""
    two_theta_deg: float
    d_spacing_ang: float
    intensity: float
    fwhm_deg: float
    hkl: Optional[list[int]] = None
    phase: Optional[str] = None  # 归属相

class XrdAnalysis(BaseModel):
    """XRD完整分析结果。

    对应工具: parse_xrd_pattern, detect_xrd_peaks,
             run_rietveld_refinement, match_xrd_phase,
             compute_crystallite_size_scherrer
    """
    raw_spectrum: Spectrum1D
    peaks: list[XrdPeak]
    # Scherrer晶粒尺寸
    crystallite_size_nm: Optional[dict[str, float]] = Field(
        default=None,
        description='{"(100)": 45.3, "(110)": 42.1, ...}'
    )
    # 物相分析
    matched_phases: list[dict] = Field(default_factory=list)
    dominant_phase: Optional[str] = None
    # Rietveld精修
    rietveld_rwp: Optional[float] = None
    lattice_parameters_refined: Optional[dict] = None
    # 2D-GIWAXS
    orientation_analysis: Optional[dict] = None

# =============================================================================
# 2.3.3 UV-vis / Tauc plot
# =============================================================================

class TaucResult(BaseModel):
    """Tauc plot分析结果。

    对应工具: analyze_uvvis_spectrum, estimate_absorption_edge,
             compute_tauc_bandgap, fit_linear_region
    """
    raw_spectrum: Spectrum1D
    absorption_edge_ev: float
    absorption_edge_nm: float
    # Tauc plot
    tauc_gap_direct_ev: Optional[float] = None  # (αhν)²
    tauc_gap_indirect_ev: Optional[float] = None  # (αhν)^(1/2)
    tauc_fit_r2: Optional[float] = None
    # Urbach energy
    urbach_energy_mev: Optional[float] = None

# =============================================================================
# 2.3.4 PL / TRPL
# =============================================================================

class PlAnalysis(BaseModel):
    """PL光谱分析结果。

    对应工具: analyze_pl_spectrum, extract_pl_peak_shift
    """
    raw_spectrum: Spectrum1D
    peak_wavelength_nm: float
    peak_energy_ev: float
    fwhm_nm: float
    fwhm_mev: float
    integrated_intensity: float
    # 多峰分解
    deconvolved_peaks: Optional[list[dict]] = None

class TrplAnalysis(BaseModel):
    """TRPL寿命分析。

    对应工具: fit_trpl_decay, compute_average_lifetime
    """
    raw_decay: Spectrum1D  # x=time, y=intensity
    fit_model: str  # "mono-exponential", "bi-exponential", "stretched"
    # 双指数拟合参数
    tau1_ns: Optional[float] = None
    tau2_ns: Optional[float] = None
    a1: Optional[float] = None
    a2: Optional[float] = None
    # 平均寿命
    average_lifetime_ns: float
    amplitude_weighted_lifetime_ns: Optional[float] = None
    fit_r2: float

# =============================================================================
# 2.3.5 XPS
# =============================================================================

class XpsPeak(BaseModel):
    """XPS拟合峰"""
    binding_energy_ev: float
    intensity: float
    fwhm_ev: float
    area: float
    assignment: str  # "Pb 4f7/2", "I 3d5/2", ...
    chemical_state: Optional[str] = None  # "Pb²⁺", "Pb⁰", ...

class XpsAnalysis(BaseModel):
    """XPS分析结果。

    对应工具: fit_xps_peaks, detect_chemical_shift
    """
    raw_spectrum: Spectrum1D
    region: str  # "Pb 4f", "I 3d", "C 1s"
    peaks: list[XpsPeak]
    # 化学位移
    chemical_shifts: dict[str, float] = Field(
        default_factory=dict,
        description="{'Pb²⁺→Pb⁰': 1.2} 化学位移值(eV)"
    )
    # 定量
    atomic_percent: Optional[dict[str, float]] = None

# =============================================================================
# 2.3.6 EIS 阻抗谱
# =============================================================================

class EquivalentCircuit(BaseModel):
    """等效电路模型"""
    circuit_code: str  # "R1-(CPE1//R2)-(CPE2//R3)"
    elements: list[dict]  # [{"type": "R", "name": "Rs", "value": 15.2}, ...]
    fit_chi_squared: float

class EisAnalysis(BaseModel):
    """EIS阻抗谱分析。

    对应工具: fit_eis_equivalent_circuit, extract_recombination_resistance
    """
    raw_data: Spectrum1D  # x=Z', y=-Z" (Nyquist)
    frequency_hz: list[float]
    z_real_ohm: list[float]
    z_imag_ohm: list[float]
    # 拟合
    equivalent_circuit: EquivalentCircuit
    # 提取参数
    series_resistance_ohm: float
    recombination_resistance_ohm: float
    chemical_capacitance_f: Optional[float] = None
    # 可选: Bode plot参数
    characteristic_frequency_hz: Optional[float] = None
```

### 2.4 器件性能输出模型

```python
# =============================================================================
# 2.4.1 J-V 曲线
# =============================================================================

class JvMetrics(BaseModel):
    """J-V曲线提取的光伏参数"""
    jsc_ma_cm2: float       # 短路电流密度
    voc_v: float            # 开路电压
    ff_percent: float       # 填充因子
    pce_percent: float      # 光电转换效率
    rseries_ohm_cm2: Optional[float] = None
    rshunt_ohm_cm2: Optional[float] = None

class JvCurve(BaseModel):
    """完整J-V曲线分析。

    对应工具: parse_jv_curve, compute_voc_jsc_ff_pce
    """
    raw_curve: Spectrum1D  # x=voltage(V), y=current_density(mA/cm²)
    # 正反扫
    forward: JvMetrics
    reverse: JvMetrics
    hysteresis_index_percent: Optional[float] = None  # (PCE_rev-PCE_fwd)/PCE_rev
    # 稳态
    stabilized_pce_percent: Optional[float] = None
    mpp_voltage_v: Optional[float] = None
    mpp_current_ma_cm2: Optional[float] = None
    # 器件信息
    device_area_cm2: float
    scan_rate_v_per_s: Optional[float] = None
    measurement_conditions: dict = Field(default_factory=dict)

# =============================================================================
# 2.4.2 EQE 光谱
# =============================================================================

class EqeAnalysis(BaseModel):
    """EQE光谱分析。

    对应工具: integrate_eqe_spectrum, compare_jsc_jv_eqe
    """
    raw_spectrum: Spectrum1D  # x=wavelength(nm), y=EQE(%)
    integrated_jsc_ma_cm2: float  # 积分得到的Jsc
    jv_jsc_ma_cm2: Optional[float] = None  # J-V测量的Jsc
    jsc_mismatch_percent: Optional[float] = None  # (JV_EQE - Jsc_EQE)/Jsc_EQE
    bandgap_from_eqe_ev: Optional[float] = None  # 从EQE下降沿提取

# =============================================================================
# 2.4.3 稳定性曲线
# =============================================================================

class StabilityMetrics(BaseModel):
    """稳定性老化指标"""
    initial_pce_percent: float
    final_pce_percent: float
    t80_hours: Optional[float] = None  # 降至80%初始PCE的时间
    t90_hours: Optional[float] = None  # 降至90%初始PCE的时间
    degradation_rate_percent_per_hour: float
    total_test_hours: float

class StabilityCurve(BaseModel):
    """稳定性老化曲线。

    对应工具: analyze_stability_curve, compute_t80_t90
    """
    raw_curve: Spectrum1D  # x=time(hours), y=PCE(%)
    metrics: StabilityMetrics
    test_condition: str  # "MPP tracking, N2, 85°C", "ISOS-D-1", etc.
    pv_parameters_over_time: Optional[list[dict]] = None  # 逐时间点的Jsc/Voc/FF/PCE

# =============================================================================
# 2.4.4 MPP 追踪
# =============================================================================

class MppAnalysis(BaseModel):
    """MPP追踪分析。

    对应工具: analyze_mpp_tracking, extract_stabilized_pce
    """
    time_seconds: list[float]
    pce_percent: list[float]
    current_density_ma_cm2: list[float]
    voltage_v: list[float]
    stabilized_pce_percent: float
    stabilization_time_sec: float  # 达到稳态所需时间
```

### 2.5 图像/显微分析输出模型

```python
# =============================================================================
# 2.5.1 通用图像分析
# =============================================================================

class ImageMetadata(BaseModel):
    """图像元数据"""
    width_px: int
    height_px: int
    pixel_size_nm: Optional[float] = None
    scale_bar_nm: Optional[float] = None
    instrument: Optional[str] = None
    acquisition_params: dict = Field(default_factory=dict)

class ImageAnalysis(BaseModel):
    """图像分析基类"""
    image_path: str
    metadata: ImageMetadata
    analysis_type: str  # "sem", "afm", "giwaxs"

# =============================================================================
# 2.5.2 AFM 分析
# =============================================================================

class AfmAnalysis(ImageAnalysis):
    """AFM高度图分析。

    对应工具: analyze_afm_roughness, compute_rms_roughness
    """
    analysis_type: Literal["afm"] = "afm"
    rms_roughness_nm: float
    average_roughness_nm: float
    max_height_nm: float
    surface_area_ratio: Optional[float] = None  # 实际表面积/投影面积
    grain_count: Optional[int] = None
    average_grain_diameter_nm: Optional[float] = None
    height_histogram: Optional[list[dict]] = None  # [{height_bin, count}, ...]

# =============================================================================
# 2.5.3 SEM 分析
# =============================================================================

class SemAnalysis(ImageAnalysis):
    """SEM图像分析。

    对应工具: analyze_sem_image, segment_grains, detect_pinholes,
             segment_microstructure, quantify_grain_distribution
    """
    analysis_type: Literal["sem"] = "sem"
    # 晶粒分割
    grain_count: int
    average_grain_size_nm: float
    grain_size_distribution: Optional[list[dict]] = None
    grain_size_std_nm: Optional[float] = None
    # 缺陷检测
    pinhole_count: Optional[int] = None
    pinhole_density_per_mm2: Optional[float] = None
    pinhole_area_fraction_percent: Optional[float] = None
    # 覆盖度
    surface_coverage_percent: Optional[float] = None
```

### 2.6 文献/知识图谱输出模型

```python
# =============================================================================
# 2.6.1 论文元数据
# =============================================================================

class Author(BaseModel):
    name: str
    affiliation: Optional[str] = None
    orcid: Optional[str] = None

class LiteratureRecord(BaseModel):
    """标准化论文记录。

    对应工具: search_papers, fetch_paper_metadata, get_citation_graph,
             search_openalex_works, search_arxiv, fetch_crossref_metadata
    """
    # 标识符
    doi: Optional[str] = None
    title: str
    authors: list[Author]
    year: int
    journal: Optional[str] = None
    # 摘要与关键词
    abstract: Optional[str] = None
    keywords: list[str] = Field(default_factory=list)
    # 引用
    citation_count: Optional[int] = None
    references: list[str] = Field(default_factory=list)  # DOI列表
    # 分类
    paper_type: Optional[str] = None  # "original_research", "review", "preprint"
    # 来源
    source_api: str  # "semantic_scholar", "openalex", "crossref", "arxiv"

# =============================================================================
# 2.6.2 化学实体抽取
# =============================================================================

class ExtractedMaterial(BaseModel):
    """从文献抽取的材料信息"""
    material_name: str
    formula: Optional[str] = None
    role: str  # "perovskite_absorber", "etl", "htl", "electrode", "additive"
    precursor: Optional[str] = None
    concentration: Optional[str] = None

class ExtractedProperty(BaseModel):
    """从文献抽取的性质"""
    property_name: str  # "pce", "band_gap", "stability"
    value: float
    unit: str
    condition: Optional[str] = None
    context_sentence: Optional[str] = None  # 原文出处句子

class ChemicalExtractionResult(BaseModel):
    """文献化学信息抽取完整结果。

    对应工具: extract_chemical_entities, extract_composition,
             extract_property_table, extract_device_stack,
             extract_synthesis_protocol, extract_pce_metrics
    """
    source_paper: LiteratureRecord
    materials: list[ExtractedMaterial]
    properties: list[ExtractedProperty]
    device_stack: Optional[dict] = None  # {substrate, etl, perovskite, htl, electrode, ...}
    synthesis_protocol: Optional[str] = None
    # 原始实体spans
    entity_spans: Optional[list[dict]] = None

# =============================================================================
# 2.6.3 器件堆栈
# =============================================================================

class DeviceLayer(BaseModel):
    """器件中的一层"""
    layer_name: str  # "ETL", "HTL", "Perovskite", "Electrode"
    material: str
    thickness_nm: Optional[float] = None
    deposition_method: Optional[str] = None  # "spin-coating", "thermal evaporation"
    processing_params: dict = Field(default_factory=dict)

class DeviceStack(BaseModel):
    """完整器件结构。

    对应工具: extract_device_stack, build_material_process_property_graph
    """
    architecture: str  # "n-i-p", "p-i-n"
    layers: list[DeviceLayer]
    substrate: str
    device_area_cm2: float
    encapsulation: Optional[str] = None
```

### 2.7 数据库标准化记录

```python
# =============================================================================
# 2.7.1 跨数据库统一记录
# =============================================================================

class DbMaterialRecord(BaseModel):
    """跨数据库标准化的材料记录。

    对应工具: query_materials_project, query_oqmd, query_optimade,
             query_perovskite_database, query_nomad_api
    """
    # 来源
    source_database: str  # "materials_project", "oqmd", "nomad", "perovskite_db"
    source_id: str  # "mp-540839", "oqmd-12345", ...

    # 基本组成
    formula: str
    elements: list[str]

    # 结构（可选，不是所有数据库都提供）
    space_group: Optional[str] = None
    lattice_parameters: Optional[dict] = None
    volume: Optional[float] = None
    cif_string: Optional[str] = None

    # 能量（统一单位: eV/atom）
    formation_energy_ev_per_atom: Optional[float] = None
    energy_above_hull_ev_per_atom: Optional[float] = None
    is_stable: Optional[bool] = None

    # 电子性质
    band_gap_ev: Optional[float] = None
    is_direct_gap: Optional[bool] = None
    dos_ef: Optional[float] = None  # Fermi能级处的DOS

    # 钙钛矿特定字段（来自Perovskite Database）
    pce_percent: Optional[float] = None
    voc_v: Optional[float] = None
    jsc_ma_cm2: Optional[float] = None
    ff_percent: Optional[float] = None
    device_stack: Optional[DeviceStack] = None

    # 其他元数据
    tags: list[str] = Field(default_factory=list)
    raw_record: dict = Field(default_factory=dict)  # 保留原始JSON
```

### 2.8 实验设计与数据管理

```python
# =============================================================================
# 2.8.1 DOE 实验设计矩阵
# =============================================================================

class ExperimentRun(BaseModel):
    """DOE矩阵中的一个实验点"""
    run_id: int
    factors: dict[str, float]  # {factor_name: level_value}
    response: Optional[dict[str, float]] = None  # 实验结果（未执行时为None）
    status: str = "pending"  # pending / running / completed / failed

class DoeMatrix(BaseModel):
    """实验设计矩阵。

    对应工具: plan_batch_experiments, generate_doe_matrix
    """
    design_type: str  # "full_factorial", "fractional_factorial", "box_behnken", "ccd"
    factors: dict[str, list[float]]  # {factor_name: [level1, level2, ...]}
    runs: list[ExperimentRun]
    n_runs: int
    blocking: Optional[dict] = None

# =============================================================================
# 2.8.2 数据血缘
# =============================================================================

class ProvenanceNode(BaseModel):
    """数据血缘图节点"""
    node_id: str
    node_type: str  # "raw_data", "processed_data", "analysis_result", "claim"
    description: str
    created_at: datetime
    created_by: str  # tool name or user
    inputs: list[str] = Field(default_factory=list)  # parent node IDs
    file_paths: list[str] = Field(default_factory=list)
    parameters: dict = Field(default_factory=dict)

class ProvenanceGraph(BaseModel):
    """数据血缘图。

    对应工具: create_provenance_graph, trace_claim_to_raw_data
    """
    nodes: list[ProvenanceNode]
    root_raw_data: list[str] = Field(default_factory=list)
    leaf_claims: list[str] = Field(default_factory=list)
```

---

## 3. 解析器接口与基类

```python
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional, TypeVar
from enum import Enum

T = TypeVar('T', bound=BaseModel)

# =============================================================================
# 3.1 解析器基类
# =============================================================================

class ParserStatus(str, Enum):
    SUCCESS = "success"
    PARTIAL = "partial"       # 部分解析成功（非致命警告）
    FILE_NOT_FOUND = "file_not_found"
    PARSE_ERROR = "parse_error"
    CALC_FAILED = "calc_failed"  # DFT计算未收敛/失败

class ParseResult(BaseModel, Generic[T]):
    """解析器返回的统一结果包装。

    Generic[T] 让每个解析器返回不同类型:
      VaspScfParser  → ParseResult[ScfResult]
      VaspBandParser → ParseResult[BandStructure]
    """
    status: ParserStatus
    data: Optional[T] = None
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    # 溯源信息
    source_files: list[str] = Field(default_factory=list)
    parse_time_ms: float = 0.0

class BaseParser(ABC, Generic[T]):
    """所有解析器的抽象基类。

    设计要点:
    - 每个子类对应一种 软件/仪器输出 → 一种标准化模型 的映射
    - 一个parser实例可以解析一个计算目录/文件集合
    - parse() 返回 ParseResult[T]，永远不抛异常
    """

    # 子类必须定义
    software_name: str         # "vasp", "qe", "uvvis_csv"
    software_version: Optional[str] = None  # "5.4.4", "6.3.0"（自动检测）
    output_model: type[T]      # ScfResult, BandStructure, ...

    def __init__(self, source_path: str | Path):
        self.source_path = Path(source_path)
        self._warnings: list[str] = []
        self._errors: list[str] = []

    @abstractmethod
    def parse(self) -> ParseResult[T]:
        """执行解析，返回标准化结果。永远不抛异常。"""
        ...

    def _warn(self, msg: str) -> None:
        self._warnings.append(msg)

    def _error(self, msg: str) -> None:
        self._errors.append(msg)

    def _check_files_exist(self, *filenames: str) -> bool:
        """检查必要文件是否都存在。"""
        missing = [f for f in filenames if not (self.source_path / f).exists()]
        if missing:
            self._error(f"Missing files: {missing}")
            return False
        return True

    def _build_result(self, data: Optional[T] = None) -> ParseResult[T]:
        """根据收集的warnings/errors构建ParseResult。"""
        if self._errors:
            # 区分: 计算失败 vs 解析失败
            if any("not converged" in e.lower() for e in self._errors):
                status = ParserStatus.CALC_FAILED
            else:
                status = ParserStatus.PARSE_ERROR
        elif self._warnings:
            status = ParserStatus.PARTIAL
        else:
            status = ParserStatus.SUCCESS
        return ParseResult(
            status=status,
            data=data,
            warnings=list(self._warnings),
            errors=list(self._errors),
        )

class DirectoryParser(BaseParser[T]):
    """针对以目录为单位的解析器（DFT计算、实验批次）。

    与单文件解析器不同，DirectoryParser的source_path是一个目录。
    """

    def list_output_files(self) -> list[str]:
        """列出目录中所有可能的输出文件。"""
        return [str(p.name) for p in self.source_path.iterdir()]

class FileParser(BaseParser[T]):
    """针对以单文件为单位的解析器（光谱.csv、XRD.xy）。"""

    def _read_text(self, filename: Optional[str] = None) -> str:
        path = self.source_path if filename is None else self.source_path / filename
        return path.read_text()

    def _read_lines(self, filename: Optional[str] = None) -> list[str]:
        path = self.source_path if filename is None else self.source_path / filename
        return path.read_text().splitlines()
```

---

## 4. DFT/计算化学解析器

### 4.1 VASP 解析器族

VASP是整个清单中最重要的DFT代码。一个VASP计算目录通常包含:

```
calc_directory/
├── INCAR          ← 输入参数
├── POSCAR         ← 初始结构
├── POTCAR         ← 赝势信息
├── KPOINTS        ← k点网格
├── OUTCAR         ← 主输出（人类可读，5000+行）
├── vasprun.xml    ← 主输出（机器可读XML，常数百MB）
├── EIGENVAL       ← 能带本征值
├── DOSCAR         ← 态密度
├── CHGCAR         ← 电荷密度
├── WAVECAR        ← 波函数（二进制）
├── CONTCAR        ← 最终结构
├── OSZICAR        ← SCF收敛过程
├── XDATCAR        ← 分子动力学轨迹（可选）
├── PROCAR         ← 轨道投影（可选，LORBIT=11/12）
└── LOCPOT         ← 局域势（可选）
```

```python
# =============================================================================
# 4.1.1 VASP 基础解析器 — 共享 VASP 目录结构理解
# =============================================================================

import re
import xml.etree.ElementTree as ET
from datetime import datetime

class VaspBaseParser(DirectoryParser[T]):
    """VASP解析器基类 — 处理所有VASP版本共通的目录结构。
    子类: VaspScfParser, VaspBandParser, VaspDosParser, VaspDefectParser
    """

    software_name = "vasp"

    def __init__(self, calc_dir: str | Path):
        super().__init__(calc_dir)
        self._vasprun_tree: Optional[ET.ElementTree] = None
        self._vasprun_root: Optional[ET.Element] = None
        self._ns = {'v': 'http://www.xml.su/vasp/vasprun.x'}
        self._outcar_lines: Optional[list[str]] = None

    # ---- 工具方法 ----

    def _load_vasprun(self) -> bool:
        """加载并解析vasprun.xml。

        vasprun.xml是VASP最可靠的输出文件，是XML格式。
        优先从此文件读取数据，仅在必要时回退到OUTCAR。
        """
        path = self.source_path / "vasprun.xml"
        if not path.exists():
            self._error("vasprun.xml not found")
            return False
        try:
            self._vasprun_tree = ET.parse(str(path))
            self._vasprun_root = self._vasprun_tree.getroot()
            return True
        except ET.ParseError as e:
            self._error(f"Failed to parse vasprun.xml: {e}")
            return False

    def _load_outcar(self) -> bool:
        """加载OUTCAR为行列表（用于vasprun.xml不可用时的回退）。"""
        path = self.source_path / "OUTCAR"
        if not path.exists():
            self._error("OUTCAR not found")
            return False
        self._outcar_lines = path.read_text(errors='replace').splitlines()
        return True

    def _get_vasp_version(self) -> Optional[str]:
        """从OUTCAR/vasprun.xml检测VASP版本。"""
        if self._vasprun_root is not None:
            gen_info = self._vasprun_root.find('.//v:generator', self._ns)
            if gen_info is not None:
                # "VASP 5.4.4" → "5.4.4"
                match = re.search(r'(\d+\.\d+\.\d+)', gen_info.text or '')
                if match:
                    return match.group(1)
        if self._outcar_lines:
            for line in self._outcar_lines[:200]:
                if 'VASP' in line:
                    match = re.search(r'(\d+\.\d+\.\d+)', line)
                    if match:
                        return match.group(1)
        return None

    def _detect_calculation_type(self) -> str:
        """检测计算类型: scf, relax, band, dos, neb, hse, md"""
        incar = self.source_path / "INCAR"
        if not incar.exists():
            return "unknown"
        text = incar.read_text().upper()
        if "NEB" in text or "SPRING" in text:
            return "neb"
        if "IBRION=0" in text and "NSW" not in text:
            return "scf"  # 静态计算
        if "LORBIT" in text:
            return "dos" if "NEDOS" in text else "scf"
        if "ICHARG=11" in text:
            return "dos" if "LORBIT" in text else "band"
        # 检查k点路径标志
        kpoints = self.source_path / "KPOINTS"
        if kpoints.exists():
            kp_text = kpoints.read_text()
            if any(x in kp_text for x in ['Γ', 'GAMMA', 'Reciprocal']):
                lines = kp_text.splitlines()
                if len(lines) > 4 and len(lines[3].split()) > 3:
                    return "band"  # 线性k点路径 → 能带计算
        return "relax" if "NSW=0" not in text else "scf"

    def _check_calc_converged(self) -> tuple[bool, str]:
        """检查计算是否成功收敛。

        检查要点:
        1. OUTCAR末尾是否有 'Voluntary context switches'
        2. vasprun.xml中是否有completed的calculation
        3. SCF是否收敛
        """
        # 方法1: 检查OUTCAR末尾
        if self._outcar_lines:
            tail = self._outcar_lines[-20:]
            tail_text = '\n'.join(tail)
            if 'Voluntary context switches' not in tail_text:
                return False, "Calculation did not finish (no end marker in OUTCAR)"
            # 查找收敛信息
            for line in reversed(self._outcar_lines):
                if 'reached required accuracy' in line:
                    return True, "SCF converged"
                if 'aborting loop' in line and 'EDIFF' in line:
                    return False, f"SCF not converged: {line.strip()}"

        # 方法2: 检查vasprun.xml
        if self._vasprun_root is not None:
            calcs = self._vasprun_root.findall('.//v:calculation', self._ns)
            if not calcs:
                return False, "No calculations found in vasprun.xml"
            last = calcs[-1]
            scf_loops = last.findall('.//v:scstep', self._ns)
            if not scf_loops:
                return False, "No SCF steps found"

        return True, "Converged (assumed from file existence)"

# =============================================================================
# 4.1.2 VASP SCF 解析器
# =============================================================================

class VaspScfParser(VaspBaseParser):
    """解析VASP SCF/几何优化计算 → ScfResult"""

    output_model = ScfResult

    def parse(self) -> ParseResult[ScfResult]:
        # 1. 检查必要文件
        if not self._check_files_exist('OUTCAR', 'vasprun.xml', 'INCAR'):
            return self._build_result()

        # 2. 加载数据
        if not self._load_vasprun():
            self._warn("vasprun.xml parse failed, falling back to OUTCAR")
        if self._outcar_lines is None:
            self._load_outcar()

        # 3. 提取数据
        try:
            energy = self._extract_total_energy()
            forces = self._extract_forces()
            fermi = self._extract_fermi_level()
            stress = self._extract_stress()
            converged, conv_msg = self._check_calc_converged()
            if not converged:
                self._warn(f"Convergence: {conv_msg}")

            natoms = self._extract_natoms()
            nelect = self._extract_nelect()
            nkpts = self._extract_nkpoints()
            nbands = self._extract_nbands()
            nionic = self._extract_n_ionic_steps()

            result = ScfResult(
                code="vasp",
                code_version=self._get_vasp_version() or "unknown",
                functional=self._extract_functional(),
                formula=self._extract_formula(),
                natoms=natoms,
                nelectrons=nelect,
                nkpoints=nkpts,
                nbands=nbands,
                spin_polarized=self._is_spin_polarized(),
                total_energy_ev=energy,
                energy_per_atom_ev=round(energy / natoms, 6) if natoms else 0,
                fermi_level_ev=fermi,
                forces_ev_per_ang=forces,
                max_force_ev_per_ang=max(abs(f) for row in forces for f in row) if forces else None,
                stress_kbar=stress,
                convergence=(
                    ConvergenceStatus.CONVERGED if converged
                    else ConvergenceStatus.NOT_CONVERGED
                ),
                scf_steps=self._extract_scf_steps(),
                ionic_steps=nionic,
                cpu_time_sec=self._extract_cpu_time(),
                warnings=list(self._warnings),
            )
            return self._build_result(data=result)

        except Exception as e:
            self._error(f"Parse exception: {e}")
            return self._build_result()

    # ---- 各数据项从 vasprun.xml / OUTCAR 的提取方法 ----

    def _extract_total_energy(self) -> float:
        """提取最终总能量 (eV)。

        优先从vasprun.xml的e_0_energy读取（最可靠），
        回退到OUTCAR的 'FREE ENERGIE OF THE ION-ELECTRON SYSTEM'。
        """
        # 方法1: vasprun.xml
        if self._vasprun_root is not None:
            energies = self._vasprun_root.findall(
                './/v:energy/v:i[@name="e_0_energy"]', self._ns
            )
            if energies:
                return float(energies[-1].text.strip())

        # 方法2: OUTCAR（需要处理自由能/F0=的区别）
        if self._outcar_lines:
            for line in reversed(self._outcar_lines):
                # "FREE ENERGIE OF THE ION-ELECTRON SYSTEM (eV)"
                # 然后几行后有具体值
                if 'FREE ENERGIE' in line.upper():
                    idx = self._outcar_lines.index(line)
                    for subsequent in self._outcar_lines[idx:idx+20]:
                        match = re.search(
                            r'energy\s+without\s+entropy.*?=\s*([-\d.]+)',
                            subsequent
                        )
                        if match:
                            return float(match.group(1))

        raise ValueError("Could not extract total energy")

    def _extract_forces(self) -> list[list[float]]:
        """从OUTCAR或vasprun.xml提取最终的力矩阵。

        VASP OUTCAR中力的格式:
          POSITION                                       TOTAL-FORCE (eV/Angst)
          -----------------------------------------------------
              0.0000     0.0000     0.0000           0.001234   0.000056  -0.000012
              ...
        每轮离子步之后更新一次，需要取最后出现的。
        """
        if self._vasprun_root is not None:
            forces_elem = self._vasprun_root.findall('.//v:forces//v:varray[@name="forces"]', self._ns)
            if forces_elem:
                last = forces_elem[-1]
                result = []
                for v_elem in last.findall('v:v', self._ns):
                    result.append([float(x) for x in v_elem.text.split()])
                return result

        # OUTCAR回退
        if self._outcar_lines:
            forces = []
            total_forces_section = False
            force_block = []
            for line in reversed(self._outcar_lines):
                if 'TOTAL-FORCE' in line:
                    total_forces_section = True
                    force_block = []
                    continue
                if total_forces_section:
                    if '--------' in line:
                        if force_block:
                            forces = force_block[::-1]
                            total_forces_section = False
                        continue
                    parts = line.split()
                    if len(parts) == 6:
                        force_block.append([float(x) for x in parts[3:6]])
            if forces:
                return forces

        return []

    def _extract_natoms(self) -> int:
        """从POSCAR读取原子数。"""
        poscar = self.source_path / "POSCAR"
        if poscar.exists():
            lines = poscar.read_text().splitlines()
            if len(lines) >= 7:
                line6 = lines[6].strip()
                nums = [int(x) for x in line6.split()]
                return sum(nums)
        return 0

    def _extract_scf_steps(self) -> int:
        """统计SCF步数。

        优先OSZICAR行数（每个SCF步一行），
        回退OUTCAR中 'DAV:' / 'RMM:' 出现次数。
        """
        oszicar = self.source_path / "OSZICAR"
        if oszicar.exists():
            scf_lines = [
                l for l in oszicar.read_text().splitlines()
                if l.strip() and not l.startswith('#')
            ]
            return len(scf_lines)
        return 0

    # ... 以下方法实现思路相同，为节省篇幅列出提取来源:
    # _extract_fermi_level     → vasprun.xml //efermi 或 OUTCAR "E-fermi"
    # _extract_stress          → OUTCAR "in kB" 块最后出现
    # _extract_n_ionic_steps   → OSZICAR中 "-----" 分隔符数
    # _extract_nelect          → OUTCAR "NELECT" 或 vasprun.xml
    # _extract_nkpoints        → KPOINTS文件 或 OUTCAR
    # _extract_nbands          → OUTCAR "NBANDS"
    # _extract_formula         → POSCAR原子种类+数量 → pymatgen Composition
    # _extract_functional      → INCAR "GGA" tag 或 POTCAR
    # _extract_cpu_time        → OUTCAR末尾 "Total CPU time"
    # _is_spin_polarized       → INCAR "ISPIN=2" 或 vasprun.xml
```

### 4.2 VASP 能带解析器

```python
class VaspBandParser(VaspBaseParser):
    """解析VASP能带计算 → BandStructure。

    能带计算的特征: KPOINTS中定义高对称点路径。
    输出: EIGENVAL (本征值) + OUTCAR (费米能级)
    """

    output_model = BandStructure

    def parse(self) -> ParseResult[BandStructure]:
        # 1. 检查必要文件
        if not self._check_files_exist('EIGENVAL', 'OUTCAR'):
            return self._build_result()
        self._load_outcar()

        try:
            # 2. 解析EIGENVAL
            eigenval = self.source_path / "EIGENVAL"
            eig_data = self._parse_eigenval(eigenval)

            # 3. 提取费米能级
            fermi = self._extract_fermi_from_outcar()

            # 4. 解析KPOINTS获取高对称点标签
            hs_path = self._parse_kpoints_labels()

            # 5. 构建结构化数据
            kpoints = []
            for ik, (coords, eigvals_up) in enumerate(zip(
                eig_data['kpoint_coords'], eig_data['eigenvalues_up']
            )):
                label = self._find_label_for_kpoint(ik, hs_path)
                kpoints.append(KPointData(
                    kpoint_index=ik,
                    kpoint_coords=coords,
                    kpoint_label=label,
                    eigenvalues_up=eigvals_up,
                    eigenvalues_down=(
                        eig_data['eigenvalues_down'][ik]
                        if eig_data['spin_polarized'] else None
                    ),
                ))

            # 6. 确定VBM/CBM
            occupied = [
                e for kp in kpoints
                for e in kp.eigenvalues_up if e <= fermi
            ]
            unoccupied = [
                e for kp in kpoints
                for e in kp.eigenvalues_up if e > fermi
            ]
            vbm = max(occupied) if occupied else 0.0
            cbm = min(unoccupied) if unoccupied else 0.0

            vbm_kp = next(
                kp for kp in kpoints
                if any(abs(e - vbm) < 0.001 for e in kp.eigenvalues_up)
            )
            cbm_kp = next(
                kp for kp in kpoints
                if any(abs(e - cbm) < 0.001 for e in kp.eigenvalues_up)
            )

            gap = BandGapInfo(
                vbm_ev=vbm,
                cbm_ev=cbm,
                gap_ev=round(cbm - vbm, 6),
                is_direct=self._check_direct(vbm_kp, cbm_kp),
                vbm_kpoint=vbm_kp.kpoint_coords,
                cbm_kpoint=cbm_kp.kpoint_coords,
                vbm_label=vbm_kp.kpoint_label,
                cbm_label=cbm_kp.kpoint_label,
                gap_type=f"{'direct' if vbm_kp.kpoint_index == cbm_kp.kpoint_index else 'indirect'}"
                         f"-{cbm_kp.kpoint_label or '?'}",
            )

            result = BandStructure(
                formula=self._extract_formula(),
                code="vasp",
                spin_polarized=eig_data['spin_polarized'],
                nbands=eig_data['nbands'],
                nkpoints=eig_data['nkpoints'],
                kpoints=kpoints,
                fermi_level_ev=fermi,
                band_gap=gap,
                high_symmetry_path=hs_path,
            )
            return self._build_result(data=result)

        except Exception as e:
            self._error(f"Band parsing failed: {e}")
            return self._build_result()

    def _parse_eigenval(self, path: Path) -> dict:
        """解析EIGENVAL文件。

        EIGENVAL格式（VASP 5.x/6.x 通用）:
          第1-5行: 头部注释
          第6行: (电子数) (k点数) (能带数)
          之后按k点分块，每块:
            k点坐标行 (空行)
            每个能带一行: (band_index) (energy) ...
        """
        lines = path.read_text().splitlines()
        if len(lines) < 6:
            raise ValueError("EIGENVAL too short")

        header = lines[5].split()
        n_electrons = int(header[0])
        nkpoints = int(header[1])
        nbands = int(header[2])

        kpoint_coords = []
        eigenvalues_up = []
        spin_polarized = False

        idx = 6
        for ik in range(nkpoints):
            # 跳过空行
            while idx < len(lines) and not lines[idx].strip():
                idx += 1
            if idx >= len(lines):
                break

            # k点坐标行
            coords = [float(x) for x in lines[idx].split()[:3]]
            kpoint_coords.append(coords)
            idx += 1

            # 能带值
            band_vals = []
            for ib in range(nbands):
                if idx >= len(lines):
                    break
                parts = lines[idx].split()
                band_vals.append(float(parts[1]))  # 第2列是能量
                idx += 1
            eigenvalues_up.append(band_vals)

        return {
            'nkpoints': nkpoints,
            'nbands': nbands,
            'kpoint_coords': kpoint_coords,
            'eigenvalues_up': eigenvalues_up,
            'eigenvalues_down': None,
            'spin_polarized': spin_polarized,
        }

    # ... 省略具体实现细节
    # _parse_kpoints_labels: 从KPOINTS文件解析高对称点路径
    # _find_label_for_kpoint: 将k点索引映射到高对称点标签
    # _extract_fermi_from_outcar: 从OUTCAR读"E-fermi"
    # _check_direct: 判断VBM和CBM是否在同一k点
```

### 4.3 Quantum ESPRESSO 解析器

```python
class QeScfParser(DirectoryParser):
    """解析Quantum ESPRESSO pw.x输出 → ScfResult。

    QE输出文件通常是单个文本文件（如 pwscf.out），
    但也可能包含 data-file.xml, bands.dat, 等。
    """

    software_name = "qe"
    output_model = ScfResult

    def parse(self) -> ParseResult[ScfResult]:
        # QE的核心输出文件
        outfile = self.source_path / "pwscf.out"
        if not outfile.exists():
            # 也可能有其他命名
            out_candidates = list(self.source_path.glob("*.out")) + \
                             list(self.source_path.glob("*.output"))
            if out_candidates:
                outfile = out_candidates[0]
            else:
                self._error("No QE output file found")
                return self._build_result()

        lines = outfile.read_text().splitlines()

        try:
            # QE总能量格式:
            # "!    total energy              =    -123.45678900 Ry"
            total_energy_ry = None
            for line in reversed(lines):
                if 'total energy' in line and '!' in line:
                    total_energy_ry = float(line.split('=')[1].strip().split()[0])
                    break
            if total_energy_ry is None:
                raise ValueError("Could not find total energy")

            # Ry → eV
            energy_ev = total_energy_ry * 13.605703976

            # 力矩阵
            # QE输出力的格式:
            # "     Forces acting on atoms (cartesian axes, Ry/au):"
            # 后面跟每行一个原子的 [Fx Fy Fz]
            forces = self._parse_forces_qe(lines)

            # 费米能级
            fermi = self._extract_fermi_qe(lines)

            # 收敛检查
            converged = 'JOB DONE' in lines[-5:] or \
                        'End of self-consistent calculation' in '\n'.join(lines[-50:])

            result = ScfResult(
                code="qe",
                code_version=self._detect_qe_version(lines),
                functional=self._detect_qe_functional(),
                formula=self._extract_formula_qe(),
                natoms=self._count_atoms_qe(lines),
                nelectrons=self._count_electrons_qe(lines),
                nkpoints=self._count_kpoints_qe(),
                spin_polarized=self._is_spin_polarized_qe(),
                total_energy_ev=round(energy_ev, 6),
                energy_per_atom_ev=0,  # calculated below
                fermi_level_ev=fermi,
                forces_ev_per_ang=forces,
                convergence=(
                    ConvergenceStatus.CONVERGED if converged
                    else ConvergenceStatus.NOT_CONVERGED
                ),
                scf_steps=self._count_scf_steps_qe(lines),
                cpu_time_sec=self._extract_cpu_time_qe(lines),
            )
            # 计算per-atom能量
            if result.natoms > 0:
                result.energy_per_atom_ev = round(energy_ev / result.natoms, 6)
            return self._build_result(data=result)

        except Exception as e:
            self._error(f"QE parse failed: {e}")
            return self._build_result()

    # ... QE特有解析方法
    # _parse_forces_qe:   提取 "Forces acting on atoms" 块
    # _extract_fermi_qe:  提取 "Fermi energy" 行
    # _detect_qe_version: 从头部 "Program PWSCF v.7.2" 提取
    # _count_atoms_qe:    从 "number of atoms/cell" 提取
    # _count_scf_steps_qe: 统计 "estimated scf accuracy" 出现次数
```

### 4.4 CP2K 解析器

```python
class Cp2kScfParser(DirectoryParser):
    """解析CP2K输出 → ScfResult。

    CP2K输出文件通常为 .out 或 .log 格式，
    能量以Hartree为单位。
    """

    software_name = "cp2k"
    output_model = ScfResult

    def parse(self) -> ParseResult[ScfResult]:
        # 寻找输出文件
        out_candidates = list(self.source_path.glob("*.out")) + \
                         list(self.source_path.glob("*.log")) + \
                         list(self.source_path.glob("cp2k-*.out"))
        if not out_candidates:
            self._error("No CP2K output file found")
            return self._build_result()

        lines = out_candidates[0].read_text().splitlines()
        # ... CP2K特定的能量、力、收敛解析逻辑
```

---

## 5. 实验表征解析器

### 5.1 通用二维数据解析器

大多数实验仪器导出的是两列或多列文本文件（.csv, .xy, .dat, .txt）。先建一个通用解析器处理90%的情况。

```python
class GenericTwoColumnParser(FileParser):
    """通用两列数据解析器 → Spectrum1D。

    处理格式:
      # comment lines starting with # or //
      2theta     intensity
      10.000     1234.5
      ...

    自动跳过注释行、表头行，检测分隔符（逗号/制表符/空格）。
    """

    software_name = "generic_2col"
    output_model = Spectrum1D

    def parse(self) -> ParseResult[Spectrum1D]:
        try:
            text = self.source_path.read_text()
            lines = text.strip().splitlines()
        except Exception as e:
            self._error(f"Cannot read file: {e}")
            return self._build_result()

        # 自动检测分隔符
        delimiter = self._detect_delimiter(lines)

        # 跳过注释行和表头
        data_lines = []
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith('#') or stripped.startswith('//'):
                continue
            # 尝试按分隔符拆分并转换为浮点数
            parts = [p.strip() for p in stripped.split(delimiter) if p.strip()]
            if len(parts) >= 2:
                try:
                    float(parts[0])
                    float(parts[1])
                    data_lines.append(parts)
                except ValueError:
                    continue  # 可能是表头行

        if len(data_lines) < 2:
            self._error("No valid numeric data found")
            return self._build_result()

        x = [float(d[0]) for d in data_lines]
        y = [float(d[1]) for d in data_lines]

        result = Spectrum1D(
            spectrum_type="unknown",  # 调用者通过metadata指定
            x=x,
            y=y,
        )
        return self._build_result(data=result)

    @staticmethod
    def _detect_delimiter(lines: list[str]) -> str:
        """自动检测分隔符。"""
        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith('#'):
                if '\t' in stripped:
                    return '\t'
                if ',' in stripped:
                    return ','
                if ';' in stripped:
                    return ';'
        return None  # 默认空格分隔
```

### 5.2 XRD 解析器

```python
class XrdParser(GenericTwoColumnParser):
    """XRD数据解析器 → XrdAnalysis。

    输入: .xy, .xrdml, .csv (two columns: 2θ, intensity)
    """

    software_name = "xrd_csv"
    output_model = XrdAnalysis

    def parse(self) -> ParseResult[XrdAnalysis]:
        # 1. 先解析两列数据
        raw_parse = super().parse()
        if raw_parse.status == ParserStatus.PARSE_ERROR:
            return self._build_result()
        spectrum = raw_parse.data

        # 2. 标注光谱类型
        spectrum.spectrum_type = "xrd"
        spectrum.x_label = "2θ (°)"
        spectrum.y_label = "Intensity"
        spectrum.x_unit = "deg"
        spectrum.y_unit = "a.u."

        # 3. 寻峰
        peaks = self._find_peaks(spectrum.x, spectrum.y)

        # 4. 计算晶粒尺寸 (Scherrer公式)
        # d = Kλ / (β cosθ)
        # 波长需要从元数据获取，默认Cu Kα: 1.5406 Å
        wavelength = 1.5406  # Cu Kα
        crystallite_sizes = {}
        for peak in peaks:
            # β = FWHM (弧度)
            beta_rad = peak.fwhm_deg * 3.14159 / 180.0
            theta_rad = peak.two_theta_deg / 2 * 3.14159 / 180.0
            if beta_rad > 0 and math.cos(theta_rad) > 0:
                d_nm = 0.9 * wavelength / (beta_rad * math.cos(theta_rad))
                d_nm = d_nm / 10  # Å → nm
                hkl_str = ''.join(str(h) for h in peak.hkl) if peak.hkl else f'peak_{peak.two_theta_deg:.1f}'
                crystallite_sizes[hkl_str] = round(d_nm, 2)

        result = XrdAnalysis(
            raw_spectrum=spectrum,
            peaks=peaks,
            crystallite_size_nm=crystallite_sizes if crystallite_sizes else None,
        )
        return self._build_result(data=result)

    def _find_peaks(self, x: list[float], y: list[float]) -> list[XrdPeak]:
        """基于SciPy find_peaks的XRD自动寻峰。

        关键参数:
        - height: 峰高的最小阈值（相对最大强度的2%）
        - prominence: 峰的突出度（排除噪声）
        - distance: 峰间最小间隔（避免重复检测同一峰）
        """
        from scipy.signal import find_peaks
        import numpy as np

        y_arr = np.array(y)
        max_y = y_arr.max()

        peaks_idx, properties = find_peaks(
            y_arr,
            height=max_y * 0.02,       # 至少最大强度的2%
            prominence=max_y * 0.01,   # 突出度
            distance=3,                # 至少相隔3个数据点
        )

        peaks = []
        for i, idx in enumerate(peaks_idx):
            peaks.append(XrdPeak(
                two_theta_deg=round(x[idx], 4),
                d_spacing_ang=round(
                    (1.5406 / 2) / math.sin(math.radians(x[idx] / 2)), 4
                ) if x[idx] > 0 else 0,
                intensity=round(y[idx], 1),
                fwhm_deg=round(properties['widths'][i] * (x[1] - x[0]) if x[1] > x[0] else 0.1, 4),
            ))
        return peaks
```

### 5.3 UV-vis / PL / XPS 解析器

这些本质上都是 `Spectrum1D` 的特化。每个解析器的核心差异仅在于 x_labels、peak寻找策略和后处理。

```python
class UvvisParser(GenericTwoColumnParser):
    """UV-vis吸收谱 → TaucResult"""
    output_model = TaucResult

    def parse(self) -> ParseResult[TaucResult]:
        raw = super().parse()
        if raw.status == ParserStatus.PARSE_ERROR:
            return self._build_result()
        spec = raw.data
        spec.spectrum_type = "uvvis"
        spec.x_label = "Wavelength (nm)"
        spec.y_label = "Absorbance"
        spec.x_unit = "nm"
        spec.y_unit = "OD"

        # 转energy scale: E = 1240 / λ
        x_ev = [1240.0 / lam for lam in spec.x if lam > 0]
        # 吸光度 → 吸收系数 α ≈ 2.303 * A / d (假设d=1μm)
        # (实际d应从元数据获取)
        alpha = [2.303 * a / 1e-4 for a in spec.y[len(spec.y)-len(x_ev):]]

        # Tauc plot: (αhν)^(1/n) vs hν
        # n=1/2 for direct, n=2 for indirect
        from scipy import stats

        # 找线性区域（自动检测）
        y_tauc = [(a * e) ** 2 for a, e in zip(alpha, x_ev)]  # direct
        # 简单线性拟合下降沿
        gap_ev = self._fit_tauc_linear(x_ev, y_tauc)

        result = TaucResult(
            raw_spectrum=spec,
            absorption_edge_ev=gap_ev,
            absorption_edge_nm=round(1240.0 / gap_ev) if gap_ev > 0 else None,
            tauc_gap_direct_ev=gap_ev,
        )
        return self._build_result(data=result)

    def _fit_tauc_linear(self, x_ev, y_tauc):
        """Tauc plot线性区域拟合（简化版）。"""
        # 实际实现需要用统计学方法自动检测线性区
        # 这里展示接口设计思路
        from scipy import stats
        import numpy as np

        # 找(αhν)²最大斜率区域
        dy = np.diff(y_tauc)
        linear_start = np.argmax(dy)
        if linear_start < len(x_ev) - 10:
            fit_x = x_ev[linear_start:linear_start+10]
            fit_y = y_tauc[linear_start:linear_start+10]
            slope, intercept, r, _, _ = stats.linregress(fit_x, fit_y)
            if abs(slope) > 0:
                return round(-intercept / slope, 3)
        return 0.0


class PlParser(GenericTwoColumnParser):
    """PL光谱 → PlAnalysis"""
    output_model = PlAnalysis

    def parse(self) -> ParseResult[PlAnalysis]:
        raw = super().parse()
        if raw.status == ParserStatus.PARSE_ERROR:
            return self._build_result()
        spec = raw.data
        spec.spectrum_type = "pl"
        spec.x_label = "Wavelength (nm)"
        spec.y_label = "PL Intensity"
        spec.x_unit = "nm"
        spec.y_unit = "counts"

        # 找主峰
        peak_idx = max(range(len(spec.y)), key=lambda i: spec.y[i])
        peak_wl = spec.x[peak_idx]
        peak_energy = 1240.0 / peak_wl if peak_wl > 0 else 0

        # FWHM
        half_max = spec.y[peak_idx] / 2
        fwhm_nm = self._compute_fwhm(spec.x, spec.y, half_max, peak_idx)

        result = PlAnalysis(
            raw_spectrum=spec,
            peak_wavelength_nm=round(peak_wl, 1),
            peak_energy_ev=round(peak_energy, 3),
            fwhm_nm=round(fwhm_nm, 2),
            fwhm_mev=round(abs(peak_energy * fwhm_nm / peak_wl), 1) if peak_wl > 0 else 0,
            integrated_intensity=round(sum(spec.y), 1),
        )
        return self._build_result(data=result)


class XpsParser(GenericTwoColumnParser):
    """XPS谱 → XpsAnalysis"""
    output_model = XpsAnalysis

    # XPS的核心额外逻辑：峰去卷积（Gaussian-Lorentzian混合拟合）
    # 需要lmfit库支持，解析时自动拟合或返回原始谱供后续工具处理
```

### 5.4 J-V 曲线解析器

```python
class JvParser(GenericTwoColumnParser):
    """J-V曲线解析器 → JvCurve。

    J-V数据通常格式:
      Voltage (V)   Current Density (mA/cm²)
      0.000         0.001
      ...

    正反扫可能在同一文件（用分隔标记分开）或分别在两个文件。
    """

    software_name = "jv_csv"
    output_model = JvCurve

    def parse(self) -> ParseResult[JvCurve]:
        raw = super().parse()
        if raw.status == ParserStatus.PARSE_ERROR:
            return self._build_result()
        spec = raw.data
        spec.spectrum_type = "jv"
        spec.x_label = "Voltage (V)"
        spec.y_label = "Current Density (mA/cm²)"
        spec.x_unit = "V"
        spec.y_unit = "mA/cm²"

        # 查找分隔符检测正反扫
        if self._has_forward_reverse():
            fwd_x, fwd_y, rev_x, rev_y = self._split_forward_reverse()
            fwd_metrics = self._extract_jv_metrics(fwd_x, fwd_y)
            rev_metrics = self._extract_jv_metrics(rev_x, rev_y)
        else:
            fwd_metrics = self._extract_jv_metrics(spec.x, spec.y)
            rev_metrics = fwd_metrics  # 单扫

        # 滞回指数
        hyst = None
        if fwd_metrics.pce_percent > 0 and rev_metrics.pce_percent > 0:
            hyst = round(
                abs(rev_metrics.pce_percent - fwd_metrics.pce_percent)
                / max(fwd_metrics.pce_percent, rev_metrics.pce_percent) * 100, 2
            )

        result = JvCurve(
            raw_curve=spec,
            forward=fwd_metrics,
            reverse=rev_metrics,
            hysteresis_index_percent=hyst,
            device_area_cm2=0.1,  # 需从元数据获取
        )
        return self._build_result(data=result)

    @staticmethod
    def _extract_jv_metrics(voltage: list[float], current: list[float]) -> JvMetrics:
        """从J-V数据提取光伏参数。

        Jsc: V=0时的电流密度
        Voc: J=0时的电压
        FF: 最大功率点 / (Jsc × Voc)
        PCE: (Jsc × Voc × FF) / Pin  (Pin = 100 mW/cm² for AM1.5G)
        """
        import numpy as np

        v_arr = np.array(voltage)
        j_arr = np.array(current)  # mA/cm², 注意符号: 负值表示发电

        # Jsc: 在V≈0处的电流（取绝对值）
        zero_idx = np.argmin(np.abs(v_arr))
        jsc = abs(j_arr[zero_idx])

        # Voc: 在J≈0处的电压
        j_abs = np.abs(j_arr)
        zero_j_idx = np.argmin(j_abs)
        voc = v_arr[zero_j_idx]

        # Maximum Power Point
        power = j_arr * v_arr  # mA/cm² * V = mW/cm²（注意符号）
        # 取最小（最负）的power = 最大发电
        mpp_idx = np.argmin(power)
        p_mpp = abs(power[mpp_idx])
        v_mpp = v_arr[mpp_idx]
        j_mpp = abs(j_arr[mpp_idx])

        # Fill Factor
        ff = (p_mpp / (jsc * voc)) * 100 if jsc > 0 and voc > 0 else 0

        # PCE: 假设AM1.5G (100 mW/cm²)
        pce = jsc * voc * ff / 100.0 if ff > 0 else 0

        return JvMetrics(
            jsc_ma_cm2=round(jsc, 3),
            voc_v=round(voc, 4),
            ff_percent=round(ff, 2),
            pce_percent=round(pce, 3),
        )
```

---

## 6. 文献/数据库解析器

```python
# =============================================================================
# 6.1 Semantic Scholar API 响应 → LiteratureRecord
# =============================================================================

class SemanticScholarParser(BaseParser):
    """Semantic Scholar API JSON响应 → LiteratureRecord"""

    software_name = "semantic_scholar"
    output_model = LiteratureRecord

    def __init__(self, source_path: str | Path):
        # source_path可以是JSON文件路径或直接JSON字符串
        super().__init__(source_path)

    def parse(self) -> ParseResult[LiteratureRecord]:
        import json
        try:
            raw = json.loads(self.source_path.read_text())
        except (FileNotFoundError, json.JSONDecodeError) as e:
            self._error(str(e))
            return self._build_result()

        try:
            # 处理单个论文 vs 批量结果
            if isinstance(raw, dict):
                paper = raw.get('data', raw)
            else:
                paper = raw

            authors = [
                Author(
                    name=a.get('name', 'Unknown'),
                    orcid=a.get('orcidId'),
                    affiliation=a.get('affiliations', [''])[0] if a.get('affiliations') else None,
                )
                for a in paper.get('authors', [])
            ]

            result = LiteratureRecord(
                doi=paper.get('externalIds', {}).get('DOI'),
                title=paper.get('title', ''),
                authors=authors,
                year=paper.get('year', 0) or 0,
                journal=paper.get('journal', {}).get('name'),
                abstract=paper.get('abstract'),
                citation_count=paper.get('citationCount'),
                references=paper.get('references', []),
                source_api="semantic_scholar",
            )
            return self._build_result(data=result)

        except Exception as e:
            self._error(f"Parse error: {e}")
            return self._build_result()

# =============================================================================
# 6.2 Materials Project API → DbMaterialRecord
# =============================================================================

class MaterialsProjectApiParser(BaseParser):
    """Materials Project REST API JSON → DbMaterialRecord"""

    software_name = "materials_project_api"
    output_model = DbMaterialRecord

    def parse(self) -> ParseResult[DbMaterialRecord]:
        import json
        try:
            raw = json.loads(self.source_path.read_text())
        except (FileNotFoundError, json.JSONDecodeError) as e:
            self._error(str(e))
            return self._build_result()

        try:
            d = raw.get('data', raw)
            if isinstance(d, list):
                d = d[0]  # 取第一个结果

            result = DbMaterialRecord(
                source_database="materials_project",
                source_id=d.get('material_id', ''),
                formula=d.get('formula_pretty', d.get('formula', '')),
                elements=list(d.get('elements', [])),
                space_group=d.get('symmetry', {}).get('space_group'),
                lattice_parameters=self._extract_lattice(d),
                volume=d.get('volume'),
                formation_energy_ev_per_atom=d.get('formation_energy_per_atom'),
                energy_above_hull_ev_per_atom=d.get('energy_above_hull'),
                band_gap_ev=d.get('band_gap'),
                cif_string=d.get('cif'),
                tags=d.get('chemsys', '').split('-') if d.get('chemsys') else [],
                raw_record=d,
            )
            return self._build_result(data=result)

        except Exception as e:
            self._error(f"Parse error: {e}")
            return self._build_result()

    @staticmethod
    def _extract_lattice(data: dict) -> Optional[dict]:
        struct = data.get('structure', {})
        lattice = struct.get('lattice', {})
        if lattice:
            return {
                'a': lattice.get('a', 0),
                'b': lattice.get('b', 0),
                'c': lattice.get('c', 0),
                'alpha': lattice.get('alpha', 90),
                'beta': lattice.get('beta', 90),
                'gamma': lattice.get('gamma', 90),
            }
        return None

# =============================================================================
# 6.3 OPTIMADE 标准化 → DbMaterialRecord
# =============================================================================

class OptimadeParser(BaseParser):
    """OPTIMADE标准JSON → DbMaterialRecord。

    OPTIMADE (opTH) 是材料数据库的互操作标准API，
    统一的JSON:API格式。一个parser同时处理MP/OQMD/NOMAD等。
    """

    software_name = "optimade"
    output_model = DbMaterialRecord

    def parse(self) -> ParseResult[DbMaterialRecord]:
        import json
        try:
            raw = json.loads(self.source_path.read_text())
        except (FileNotFoundError, json.JSONDecodeError) as e:
            self._error(str(e))
            return self._build_result()

        try:
            entry = raw.get('data', {})
            attrs = entry.get('attributes', {})

            # OPTIMADE标准字段映射
            chem_formula = attrs.get('chemical_formula_reduced', '')
            elements = attrs.get('elements', [])
            lattice_params = {
                'a': attrs.get('lattice_parameters', {}).get('a'),
                'b': attrs.get('lattice_parameters', {}).get('b'),
                'c': attrs.get('lattice_parameters', {}).get('c'),
                'alpha': attrs.get('lattice_parameters', {}).get('alpha', 90),
                'beta': attrs.get('lattice_parameters', {}).get('beta', 90),
                'gamma': attrs.get('lattice_parameters', {}).get('gamma', 90),
            }

            result = DbMaterialRecord(
                source_database=raw.get('meta', {}).get('provider', {}).get('name', 'unknown'),
                source_id=entry.get('id', ''),
                formula=chem_formula,
                elements=[str(e) for e in elements],
                lattice_parameters=lattice_params if any(v for v in lattice_params.values()) else None,
                band_gap_ev=attrs.get('band_gap'),
                tags=[],
                raw_record=raw,
            )
            return self._build_result(data=result)

        except Exception as e:
            self._error(f"Parse error: {e}")
            return self._build_result()
```

---

## 7. 图像/显微解析器

```python
# =============================================================================
# 7.1 AFM 高度图解析器
# =============================================================================

class AfmParser(FileParser):
    """AFM高度图数据 → AfmAnalysis。

    输入: AFM原始数据文件（多种格式: .ibw, .spm, .gwy, .csv matrix）
    输出: AfmAnalysis（含粗糙度统计）
    """

    software_name = "afm"
    output_model = AfmAnalysis

    def parse(self) -> ParseResult[AfmAnalysis]:
        import numpy as np

        try:
            # 尝试读取为2D矩阵
            height_data = self._read_height_matrix()
        except Exception as e:
            self._error(f"Could not read AFM data: {e}")
            return self._build_result()

        h = np.array(height_data)
        h_flat = h.flatten()

        # RMS粗糙度: Rq = sqrt(Σ(z_i - z_mean)² / N)
        z_mean = h_flat.mean()
        rms = np.sqrt(np.mean((h_flat - z_mean) ** 2))

        # 平均粗糙度: Ra = Σ|z_i - z_mean| / N
        ra = np.mean(np.abs(h_flat - z_mean))

        # 峰谷高度
        pv = h_flat.max() - h_flat.min()

        # 表面面积比
        # 计算每个像素的实际面积: dA ≈ dx*dy*sqrt(1+(dz/dx)²+(dz/dy)²)
        dx = 1.0  # nm/pixel, 需从元数据获取
        dy = 1.0
        dz_dx, dz_dy = np.gradient(h, dx, dy)
        da = dx * dy * np.sqrt(1 + dz_dx**2 + dz_dy**2)
        surface_area = da.sum()
        projected_area = h.shape[0] * h.shape[1] * dx * dy
        area_ratio = surface_area / projected_area if projected_area > 0 else 1.0

        # 找晶粒 (简化: 基于高度的阈值分割)
        from scipy import ndimage
        grain_mask = h > z_mean  # 高于平均 = 晶粒
        labeled, n_grains = ndimage.label(grain_mask)

        result = AfmAnalysis(
            image_path=str(self.source_path),
            metadata=ImageMetadata(
                width_px=h.shape[1],
                height_px=h.shape[0],
            ),
            analysis_type="afm",
            rms_roughness_nm=round(rms, 2),
            average_roughness_nm=round(ra, 2),
            max_height_nm=round(pv, 2),
            surface_area_ratio=round(area_ratio, 3),
            grain_count=int(n_grains),
        )
        return self._build_result(data=result)

    def _read_height_matrix(self) -> list[list[float]]:
        """读取AFM高度矩阵。

        尝试多种格式:
        - .csv: 逗号分隔的矩阵
        - .txt: 空格/制表符分隔
        - .ibw: Igor Pro格式（需igorpy库）
        - .gwy: Gwyddion格式（需gwyfile库）
        """
        ext = self.source_path.suffix.lower()
        if ext in ('.csv', '.txt', '.dat'):
            # 通用矩阵读取
            lines = self._read_lines()
            data = []
            for line in lines:
                if line.strip() and not line.startswith('#'):
                    parts = line.replace(',', ' ').split()
                    try:
                        data.append([float(p) for p in parts])
                    except ValueError:
                        continue
            if len(data) > 1:
                return data
        elif ext == '.ibw':
            self._warn("IGOR Pro .ibw format requires igorpy library")
        elif ext == '.gwy':
            self._warn("Gwyddion .gwy format requires gwyfile library")
        return []

# =============================================================================
# 7.2 SEM 图像解析器
# =============================================================================

class SemParser(FileParser):
    """SEM图像分析 → SemAnalysis。

    输入: .tif, .png, .jpg 图像文件
    使用scikit-image进行晶粒分割和缺陷检测。
    """

    software_name = "sem_image"
    output_model = SemAnalysis

    def parse(self) -> ParseResult[SemAnalysis]:
        try:
            from skimage import io, filters, segmentation, measure, morphology
            import numpy as np
        except ImportError:
            self._error("scikit-image required for SEM analysis")
            return self._build_result()

        try:
            img = io.imread(str(self.source_path), as_gray=True)
        except Exception as e:
            self._error(f"Cannot read image: {e}")
            return self._build_result()

        # 二值化 / 阈值分割
        threshold = filters.threshold_otsu(img)
        binary = img > threshold

        # 形态学清理
        binary = morphology.remove_small_objects(binary, min_size=50)
        binary = morphology.remove_small_holes(binary, area_threshold=50)

        # 晶粒分割 (分水岭)
        distance = ndimage.distance_transform_edt(binary)
        coords = feature.peak_local_max(
            distance, min_distance=10, labels=binary
        )
        mask = np.zeros(distance.shape, dtype=bool)
        mask[tuple(coords.T)] = True
        markers = ndimage.label(mask)[0]
        labels = segmentation.watershed(-distance, markers, mask=binary)

        # 统计
        regions = measure.regionprops(labels)
        grain_sizes = [
            r.equivalent_diameter_area
            for r in regions
            if r.area > 10
        ]

        avg_size = np.mean(grain_sizes) if grain_sizes else 0

        # 针孔检测: 图像中的暗区（孔洞）
        inverted = ~binary
        inverted_clean = morphology.remove_small_objects(inverted, min_size=5)
        pin_labels = measure.label(inverted_clean)
        pin_regions = measure.regionprops(pin_labels)
        pinhole_count = len(pin_regions)
        pinhole_area = sum(r.area for r in pin_regions)
        total_area = binary.shape[0] * binary.shape[1]

        result = SemAnalysis(
            image_path=str(self.source_path),
            metadata=ImageMetadata(
                width_px=img.shape[1],
                height_px=img.shape[0],
            ),
            analysis_type="sem",
            grain_count=len(grain_sizes),
            average_grain_size_nm=round(float(avg_size), 1),
            pinhole_count=pinhole_count,
            pinhole_area_fraction_percent=round(
                pinhole_area / total_area * 100, 3
            ) if total_area > 0 else 0,
            surface_coverage_percent=round(
                binary.sum() / total_area * 100, 2
            ) if total_area > 0 else 0,
        )
        return self._build_result(data=result)
```

---

## 8. 器件性能解析器

```python
# =============================================================================
# 8.1 稳定性曲线解析器
# =============================================================================

class StabilityParser(GenericTwoColumnParser):
    """稳定性老化曲线 → StabilityCurve。

    输入: time(h) vs PCE(%) 两列数据。
    自动提取t80, t90, 降解速率。
    """

    software_name = "stability_csv"
    output_model = StabilityCurve

    def parse(self) -> ParseResult[StabilityCurve]:
        raw = super().parse()
        if raw.status == ParserStatus.PARSE_ERROR:
            return self._build_result()
        spec = raw.data
        spec.spectrum_type = "stability"
        spec.x_label = "Time (h)"
        spec.y_label = "PCE (%)"
        spec.x_unit = "h"
        spec.y_unit = "%"

        time = np.array(spec.x)
        pce = np.array(spec.y)

        initial_pce = pce[0]
        final_pce = pce[-1]

        # 找t80: 第一个PCE <= 0.8 * initial_pce 的时间点
        t80 = self._find_degradation_time(time, pce, 0.80)
        t90 = self._find_degradation_time(time, pce, 0.90)

        # 降解速率 (线性拟合)
        from scipy import stats
        slope, _, _, _, _ = stats.linregress(time, pce)

        metrics = StabilityMetrics(
            initial_pce_percent=round(initial_pce, 3),
            final_pce_percent=round(final_pce, 3),
            t80_hours=t80,
            t90_hours=t90,
            degradation_rate_percent_per_hour=round(abs(slope), 4),
            total_test_hours=round(time[-1] - time[0], 1),
        )

        result = StabilityCurve(
            raw_curve=spec,
            metrics=metrics,
            test_condition="unknown",  # 需从元数据获取
        )
        return self._build_result(data=result)

    @staticmethod
    def _find_degradation_time(
        time: np.ndarray, pce: np.ndarray, fraction: float
    ) -> Optional[float]:
        """找PCE降至初始值fraction倍的时间。"""
        if pce[0] <= 0:
            return None
        threshold = pce[0] * fraction
        below = pce <= threshold
        if below.any():
            idx = np.argmax(below)
            return round(time[idx], 1)
        return None

# =============================================================================
# 8.2 TRPL 衰减解析器
# =============================================================================

class TrplParser(GenericTwoColumnParser):
    """TRPL衰减曲线 → TrplAnalysis。

    输入: time(ns) vs intensity 两列
    拟合: 单指数/双指数/拉伸指数
    """

    software_name = "trpl_csv"
    output_model = TrplAnalysis

    def parse(self) -> ParseResult[TrplAnalysis]:
        raw = super().parse()
        if raw.status == ParserStatus.PARSE_ERROR:
            return self._build_result()
        spec = raw.data
        spec.spectrum_type = "trpl"

        time = np.array(spec.x)
        intensity = np.array(spec.y)

        # 归一化
        intensity = intensity / intensity.max()

        # 尝试双指数拟合: I(t) = A1*exp(-t/τ1) + A2*exp(-t/τ2)
        try:
            from scipy.optimize import curve_fit

            def bi_exp(t, a1, tau1, a2, tau2):
                return a1 * np.exp(-t / tau1) + a2 * np.exp(-t / tau2)

            # 初始猜测
            p0 = [0.5, 1.0, 0.5, 10.0]
            bounds = ([0, 0.01, 0, 0.01], [1, 100, 1, 1000])
            popt, _ = curve_fit(bi_exp, time, intensity, p0=p0, bounds=bounds, maxfev=5000)

            a1, tau1, a2, tau2 = popt
            # 归一化
            total = a1 + a2
            a1, a2 = a1/total, a2/total

            # 平均寿命
            tau_avg = (a1 * tau1**2 + a2 * tau2**2) / (a1 * tau1 + a2 * tau2)

            # 振幅加权寿命
            tau_amp = a1 * tau1 + a2 * tau2

            # R²
            y_pred = bi_exp(time, *popt)
            ss_res = np.sum((intensity - y_pred) ** 2)
            ss_tot = np.sum((intensity - intensity.mean()) ** 2)
            r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0

            result = TrplAnalysis(
                raw_decay=spec,
                fit_model="bi-exponential",
                tau1_ns=round(tau1, 3),
                tau2_ns=round(tau2, 3),
                a1=round(a1, 3),
                a2=round(a2, 3),
                average_lifetime_ns=round(tau_avg, 3),
                amplitude_weighted_lifetime_ns=round(tau_amp, 3),
                fit_r2=round(r2, 4),
            )
            return self._build_result(data=result)

        except Exception as e:
            self._warn(f"Bi-exponential fit failed: {e}, trying mono-exponential")
            # 回退到单指数
            # ...
            return self._build_result()
```

---

## 9. 解析器注册与调度

### 9.1 解析器注册表

```python
# parsers/registry.py

from typing import Type, Optional, Union
from pathlib import Path

class ParserRegistry:
    """解析器注册表 — 根据输入文件/目录自动选择正确的解析器。

    注册逻辑:
    1. 基于文件扩展名注册（.csv → GenericTwoColumnParser）
    2. 基于文件模式注册（*OUTCAR → VaspParser）
    3. 基于目录结构注册（含vasprun.xml → VaspParser）
    """

    _instance: Optional["ParserRegistry"] = None

    def __new__(cls) -> "ParserRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._parsers: list[tuple] = []
            cls._instance._init_defaults()
        return cls._instance

    def _init_defaults(self):
        """注册所有内置解析器。"""
        self.register_by_extension('.xy', XrdParser)
        self.register_by_extension('.xrdml', XrdParser)
        self.register_by_extension('.csv', GenericTwoColumnParser)  # fallback
        self.register_by_extension('.asc', GenericTwoColumnParser)
        self.register_by_extension('.spc', UvvisParser)
        self.register_by_extension('.txt', GenericTwoColumnParser)

        # DFT按目录结构识别
        self.register_by_directory_pattern('vasprun.xml', VaspScfParser)
        self.register_by_directory_pattern('OUTCAR', VaspBaseParser)  # 次优先
        self.register_by_directory_pattern('pwscf.out', QeScfParser)

        # API JSON
        self.register_by_content_hint('"material_id"', MaterialsProjectApiParser)
        self.register_by_content_hint('"paperId"', SemanticScholarParser)

    def register_by_extension(
        self, extension: str, parser_cls: Type[BaseParser]
    ):
        """按文件扩展名注册。"""
        self._parsers.append(('extension', extension.lower(), parser_cls))

    def register_by_directory_pattern(
        self, required_file: str, parser_cls: Type[BaseParser]
    ):
        """按目录中存在的文件模式注册。"""
        self._parsers.append(('directory_file', required_file, parser_cls))

    def register_by_content_hint(
        self, hint: str, parser_cls: Type[BaseParser]
    ):
        """按文件内容特征注册。"""
        self._parsers.append(('content_hint', hint, parser_cls))

    def find_parser(
        self, path: Union[str, Path]
    ) -> Optional[BaseParser]:
        """根据输入路径自动选择最合适的解析器。

        优先级: 目录模式 > 内容特征 > 扩展名
        """
        path = Path(path)

        if path.is_dir():
            # 按目录结构匹配
            for match_type, pattern, parser_cls in self._parsers:
                if match_type == 'directory_file':
                    if (path / pattern).exists():
                        return parser_cls(path)

        if path.is_file():
            # 先尝试内容特征
            try:
                head = path.read_text()[:500]
                for match_type, pattern, parser_cls in self._parsers:
                    if match_type == 'content_hint' and pattern in head:
                        return parser_cls(path)
            except Exception:
                pass

            # 按扩展名
            ext = path.suffix.lower()
            for match_type, pattern, parser_cls in self._parsers:
                if match_type == 'extension' and pattern == ext:
                    return parser_cls(path)

        return None
```

### 9.2 在 Config/tools.yaml 中配置解析器

```yaml
# config/tools.yaml 增加 parsers 节

parsers:
  # VASP系列
  - name: "vasp_scf"
    parser_class: "parsers.vasp_parser.VaspScfParser"
    source_pattern: "directory_contains:OUTCAR"
    output_schema: "ScfResult"
    supports_tools:
      - "parse_vasp_output"
      - "compute_formation_energy"
      - "prepare_vasp_input"
      - "submit_vasp_job_mock"

  - name: "vasp_band"
    parser_class: "parsers.vasp_band.VaspBandParser"
    source_pattern: "directory_contains:EIGENVAL"
    output_schema: "BandStructure"
    supports_tools:
      - "parse_dos_band"
      - "compute_band_alignment"

  - name: "vasp_dos"
    parser_class: "parsers.vasp_dos.VaspDosParser"
    source_pattern: "directory_contains:DOSCAR"
    output_schema: "DosData"
    supports_tools:
      - "parse_dos_band"
      - "featurize_dos"

  # QE系列
  - name: "qe_scf"
    parser_class: "parsers.qe_parser.QeScfParser"
    source_pattern: "directory_contains:pwscf.out"
    output_schema: "ScfResult"
    supports_tools:
      - "parse_qe_output"

  # 光谱系列
  - name: "xrd_csv"
    parser_class: "parsers.xrd_parser.XrdParser"
    source_pattern: "file_extension:.xy,.xrdml,.csv"
    output_schema: "XrdAnalysis"
    supports_tools:
      - "parse_xrd_pattern"
      - "detect_xrd_peaks"
      - "compute_crystallite_size_scherrer"

  - name: "uvvis_csv"
    parser_class: "parsers.uvvis_parser.UvvisParser"
    source_pattern: "file_extension:.csv,.spc,.asc"
    output_schema: "TaucResult"
    supports_tools:
      - "analyze_uvvis_spectrum"
      - "estimate_absorption_edge"
      - "compute_tauc_bandgap"

  - name: "jv_csv"
    parser_class: "parsers.jv_parser.JvParser"
    source_pattern: "file_extension:.csv,.dat,.txt"
    output_schema: "JvCurve"
    supports_tools:
      - "parse_jv_curve"
      - "compute_voc_jsc_ff_pce"

  # 文献API
  - name: "semantic_scholar"
    parser_class: "parsers.literature.SemanticScholarParser"
    source_pattern: "content_hint:paperId"
    output_schema: "LiteratureRecord"
    supports_tools:
      - "search_papers"
      - "fetch_paper_metadata"

  # 数据库
  - name: "materials_project"
    parser_class: "parsers.database.MaterialsProjectApiParser"
    source_pattern: "content_hint:material_id"
    output_schema: "DbMaterialRecord"
    supports_tools:
      - "query_materials_project"
      - "fetch_structure"
      - "fetch_formation_energy"

  - name: "optimade"
    parser_class: "parsers.database.OptimadeParser"
    source_pattern: "content_hint:optimade"
    output_schema: "DbMaterialRecord"
    supports_tools:
      - "query_optimade"
      - "normalize_database_record"
```

---

## 10. 实现路线图

### Phase 1: 基础架构 (1-2周)

```
parsers/
├── __init__.py          ← __version__
├── base.py              ← BaseParser, ParseResult, ParserRegistry
├── registry.py          ← 自动发现和注册
├── exceptions.py        ← ParserError, CalcFailedError
├── schemas/             ← 所有标准化模型
│   ├── __init__.py
│   ├── dft.py           ← ScfResult, BandStructure, DosData, FormationEnergy, DefectResult, MigrationBarrier
│   ├── spectra.py       ← Spectrum1D, XrdAnalysis, UvvisSpectrum, PlAnalysis, XpsAnalysis, EisAnalysis
│   ├── device.py        ← JvCurve, EqeAnalysis, StabilityCurve, MppAnalysis
│   ├── image.py         ← ImageMetadata, AfmAnalysis, SemAnalysis
│   ├── literature.py    ← LiteratureRecord, Author, ChemicalExtractionResult
│   ├── database.py      ← DbMaterialRecord, DeviceStack
│   └── experiment.py    ← DoeMatrix, ProvenanceGraph
└── tests/
    ├── test_schemas.py
    └── test_base.py
```

**对应Excel工具**: P0优先级的模型定义

### Phase 2: VASP解析器族 (2-3周)

```
parsers/vasp/
├── __init__.py
├── base.py              ← VaspBaseParser (目录结构、版本检测、收敛检查)
├── scf.py               ← VaspScfParser
├── band.py              ← VaspBandParser
├── dos.py               ← VaspDosParser
├── defect.py            ← VaspDefectParser (处理带电缺陷计算)
├── neb.py               ← VaspNebParser
├── charge_density.py    ← VaspChargeDensityParser
└── utils.py             ← 共享的OUTCAR/vasprun.xml正则/XML提取工具
```

**对应Excel工具**: DFT I/O处理, VASP计算, 形成能/相稳定性, 缺陷结构, 离子迁移, 电荷密度差分

### Phase 3: 实验表征解析器 (1-2周)

```
parsers/experiment/
├── __init__.py
├── generic_2col.py      ← GenericTwoColumnParser (90%实验数据的通用入口)
├── xrd.py               ← XrdParser (峰识别 + Scherrer)
├── uvvis.py             ← UvvisParser (Tauc plot)
├── pl.py                ← PlParser (峰分析)
├── trpl.py              ← TrplParser (指数拟合)
├── xps.py               ← XpsParser (峰去卷积)
├── eis.py               ← EisParser (等效电路)
├── jv.py                ← JvParser (光伏参数)
├── stability.py         ← StabilityParser (t80/t90)
└── image/
    ├── afm.py           ← AfmParser
    └── sem.py           ← SemParser
```

**对应Excel工具**: 全部17个预测/表征工具 + 部分其他领域工具

### Phase 4: 文献与数据库 (1周)

```
parsers/api/
├── __init__.py
├── semantic_scholar.py  ← SemanticScholarParser
├── crossref.py          ← CrossrefParser
├── openalex.py          ← OpenAlexParser
├── arxiv.py             ← ArxivParser
└── database/
    ├── materials_project.py ← MaterialsProjectApiParser
    ├── optimade.py          ← OptimadeParser (同时覆盖OQMD/NOMAD)
    ├── perovskite_db.py     ← PerovskiteDatabaseParser
    └── nomad.py             ← NomadParser
```

**对应Excel工具**: 全部12个文献搜集工具 + 5个数据库查询工具

### Phase 5: QE + CP2K (2周)

```
parsers/qe/
└── ... (对应VASP结构，但针对QE输出格式)

parsers/cp2k/
└── ...
```

### 各Phase与工具覆盖关系

```
Phase  产出              覆盖工具数   累计覆盖率
─────  ────────────────  ─────────   ────────
P1     schemas定义        86 (定义层)   100%
P2     VASP解析器         8            9%
P3     实验表征解析器      17 + 3       33%
P4     文献/数据库解析器   12 + 5       53%
P5     QE/CP2K            3 + 1        57%
P6+    仪器控制/实验管理   16           76%
P7+    自驱动/DOE/知识图谱 13           91%
P8+    图像分析/写作辅助   8            100%
```

### 每个解析器的实现检查清单

每个解析器在合并前需满足：

- [ ] `parse()` 返回 `ParseResult[T]`，不抛异常
- [ ] 处理文件不存在场景 → `ParserStatus.FILE_NOT_FOUND`
- [ ] 处理计算失败场景 → `ParserStatus.CALC_FAILED`
- [ ] 处理文件截断/格式不完整 → `ParserStatus.PARSE_ERROR`
- [ ] 自动检测软件版本（VASP 5.x vs 6.x, QE 6.x vs 7.x）
- [ ] 自动检测计算类型（SCF/relax/band/dos）
- [ ] 输出模型通过Pydantic验证
- [ ] 单元测试覆盖: 正常数据, 截断数据, 失败计算, 版本变体
- [ ] 集成测试: 从真实计算目录 → 解析 → MCP工具能直接消费
```

---

## 附录 A: 模型到Excel工具的映射表

| 标准化模型 | 消费该模型的MCP工具 |
|---|---|
| `ScfResult` | parse_vasp_output, parse_qe_output, parse_cp2k_output, prepare_vasp_input, compute_formation_energy, generate_defects, submit_vasp_job_mock, compute_migration_barrier |
| `BandStructure` | parse_dos_band, compute_band_alignment, 有效质量(新), 特征工程 |
| `DosData` | parse_dos_band, featurize_dos, compute_band_alignment |
| `FormationEnergy` | compute_formation_energy, compute_phase_stability, get_decomposition_products, query_materials_project |
| `DefectResult` | generate_defects, compute_defect_formation_energy, classify_defect_level, infer_nonradiative_recombination_mechanism |
| `MigrationBarrier` | compute_migration_barrier, generate_neb_images |
| `ChargeDensityDifference` | compute_charge_density_difference, summarize_charge_transfer |
| `XrdAnalysis` | parse_xrd_pattern, detect_xrd_peaks, run_rietveld_refinement, match_xrd_phase, compute_crystallite_size_scherrer |
| `TaucResult` | analyze_uvvis_spectrum, estimate_absorption_edge, compute_tauc_bandgap |
| `PlAnalysis` | analyze_pl_spectrum, extract_pl_peak_shift |
| `TrplAnalysis` | fit_trpl_decay, compute_average_lifetime |
| `XpsAnalysis` | fit_xps_peaks, detect_chemical_shift |
| `EisAnalysis` | fit_eis_equivalent_circuit, extract_recombination_resistance |
| `JvCurve` | parse_jv_curve, compute_voc_jsc_ff_pce |
| `EqeAnalysis` | integrate_eqe_spectrum, compare_jsc_jv_eqe |
| `StabilityCurve` | analyze_stability_curve, compute_t80_t90 |
| `AfmAnalysis` | analyze_afm_roughness, compute_rms_roughness |
| `SemAnalysis` | analyze_sem_image, segment_grains, detect_pinholes, segment_microstructure |
| `LiteratureRecord` | search_papers, fetch_paper_metadata, get_citation_graph, search_openalex_works, fetch_crossref_metadata, search_arxiv |
| `ChemicalExtractionResult` | extract_chemical_entities, extract_device_stack, extract_synthesis_protocol, extract_pce_metrics |
| `DbMaterialRecord` | query_materials_project, query_oqmd, query_optimade, query_perovskite_database, query_nomad_api, normalize_database_record |
| `DeviceStack` | extract_device_stack, build_material_process_property_graph |
| `DoeMatrix` | plan_batch_experiments, generate_doe_matrix |
| `ProvenanceGraph` | create_provenance_graph, trace_claim_to_raw_data |

## 附录 B: 项目目录布局

```
perovskite-mcp-pipeline/
├── src/perovskite_mcp/       ← MCP框架（已有）
│   ├── base_tool.py
│   ├── schemas.py
│   ├── registry.py
│   ├── server.py
│   └── config.py
├── tools/                    ← MCP工具（按领域分包）
│   ├── materials_design/     ← 5个工具（已实现）
│   ├── characterization/     ← 待实现
│   ├── literature/
│   ├── mechanism/
│   └── lab_automation/
├── parsers/                  ← 【新增】标准化解析层
│   ├── __init__.py
│   ├── base.py               ← BaseParser, ParseResult[T], ParserRegistry
│   ├── registry.py
│   ├── schemas/              ← 所有Pydantic标准化模型
│   │   ├── dft.py
│   │   ├── spectra.py
│   │   ├── device.py
│   │   ├── image.py
│   │   ├── literature.py
│   │   ├── database.py
│   │   └── experiment.py
│   ├── vasp/                 ← VASP系列解析器
│   │   ├── base.py
│   │   ├── scf.py
│   │   ├── band.py
│   │   ├── dos.py
│   │   └── defect.py
│   ├── qe/                   ← QE系列解析器
│   ├── experiment/           ← 实验仪器系列解析器
│   │   ├── xrd.py
│   │   ├── uvvis.py
│   │   ├── pl.py
│   │   ├── jv.py
│   │   └── image/
│   └── api/                  ← 文献/数据库API解析器
│       ├── literature/
│       └── database/
├── config/
│   └── tools.yaml            ← 需增加 parsers 节
└── tests/
    ├── test_base_tool.py
    ├── test_materials_design_tools.py
    └── parsers/              ← 解析器测试
        ├── test_schemas.py
        ├── test_vasp_scf.py
        └── test_xrd.py
```
