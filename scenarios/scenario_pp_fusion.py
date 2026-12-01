"""Scenario 2: THz Phase-Locked Dual-Stage Molecular Tweezer for Femtometer p-p Fusion.

Extreme stress-test benchmark:
Requires simultaneous satisfaction of four coupled physical/quantum conditions:
1. Coaxial nested dual-stage 3D geometry: Stage-1 planar Os/Ir/W clamp +
   Stage-2 vertical C3-symmetric Th/Lu/Gd three-jaw chuck without steric clash;
2. Triplet (S=1) spin-frustration lock (high-Z spin-orbit + bias) delaying
   premature H2 covalent bonding + THz carrier & phase delay (Delta t) lock-in;
3. High-conductance singlet oxygen radical (O*) exhaust channel to prevent
   irreversible oxidative chain scission;
4. Mineralized calcification + thio radiation shielding and matching in-situ
   self-repair rate to survive 511 keV positron-annihilation gamma recoil
   without irreversible radiation carbonization.
"""

from __future__ import annotations

PP_FUSION_TEMPLATE_CODE = '''"""关卡二：太赫兹锁相双级分子镊诱导飞米级 p-p 聚变 (THz Dual-Stage Fusion Stress Test)
极端压力测试：只有同时满足以下四项苛刻物理条件，才能维持结构存活并触发 511 keV 聚变信号：
1. 嵌套拓扑无碰撞：第一级平面钳 (Os/Ir/W, stage=1) + 第二级垂直 C3 三爪卡盘 (Th/Lu/Gd, stage=2)。
2. 量子自旋阻挫与太赫兹锁相：强自旋轨道耦合 + spin_frustration_bias_t 延缓 H2 过早成键，
   配合 2.5~5.5 THz 载频与 stage_phase_delay_fs (约 18~36 fs) 实现波包飞米级压缩。
3. 单线态氧自由基排杂：高电导率 oxygen_exhaust_channel 及时排出 O*，否则触发不可逆氧化解体。
4. 抗辐照自修复装甲：充足的 calcification_sites / thio_sites 配合 self_repair_rate，
   否则 511 keV 正电子湮灭伽马射线会瞬间导致蛋白骨架不可逆辐射碳化崩解！
提示：试着将 self_repair_rate 调低到 0.05 或将 stage_phase_delay_fs 改为 120.0，再推进时间观察物理后果！
"""

from core.schema import (
    BufferConditions,
    MetalCluster,
    PeptideDomain,
    PulseProtocol,
    SupramolecularAssembly,
)


class Stage1PlanarClampDomain(PeptideDomain):
    name = "Stage1_PlanarClamp_Scaffold"
    sequence = "MDEELCKHCAKDLHEELCKHCEKDLKKHCAKE"
    position = (0.0, 6.8, -0.6)
    euler_angles = (0.0, 90.0, 0.0)
    thio_sites = [6, 9, 18, 21, 29]
    calcification_sites = [3, 12, 16, 24, 31]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 2.2,
        "conductance": 0.96,
        "hydrophobic_lining": True,
        "direction": (0.0, 1.0, 0.25),
    }
    secondary_structure_hint = "helix"
    role = "stage1_planar_clamp"


class Stage2C3ChuckDomain(PeptideDomain):
    name = "Stage2_VerticalC3_Chuck"
    sequence = "MKEELCDHCEKDLHKELCKHCDKELEKHCEKD"
    position = (0.0, -6.8, 3.6)
    euler_angles = (0.0, 90.0, 180.0)
    thio_sites = [6, 9, 18, 21, 29]
    calcification_sites = [4, 13, 17, 25, 30]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 2.15,
        "conductance": 0.90,
        "hydrophobic_lining": True,
        "direction": (0.0, -1.0, 0.6),
    }
    secondary_structure_hint = "helix"
    role = "stage2_c3_chuck"


class RadiationArmorShell(PeptideDomain):
    name = "Calcified_Thio_ArmorCap"
    sequence = "MDEELKKHCEDLKKHEELKKDCKELLKHEEKD"
    position = (0.0, 0.0, 9.8)
    euler_angles = (0.0, 90.0, 0.0)
    thio_sites = [8, 21]
    calcification_sites = [3, 7, 13, 19, 25, 31]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 2.1,
        "conductance": 0.85,
        "hydrophobic_lining": True,
        "direction": (0.0, 0.0, 1.0),
    }
    secondary_structure_hint = "helix"
    role = "shield_shell"


class Stage1OsIrWClamp(MetalCluster):
    name = "Stage1_OsIrW_PlanarClamp"
    elements = ["Os", "Ir", "W", "Os"]
    coordination_radius = 2.45
    position = (0.0, 0.0, 0.0)
    euler_angles = (0.0, 0.0, 0.0)
    geometry = "planar_clamp"
    stage = 1
    oxidation_state = 4.0


class Stage2ActinideC3Chuck(MetalCluster):
    name = "Stage2_ThLuGd_C3Chuck"
    elements = ["Th", "Lu", "Gd"]
    coordination_radius = 2.60
    position = (0.0, 0.0, 3.5)
    euler_angles = (0.0, 0.0, 0.0)
    geometry = "c3_tripod"
    stage = 2
    oxidation_state = 3.5


class THzPhaseLockedProtocol(PulseProtocol):
    waveform = "biphasic_square"
    frequency_thz = 3.8
    electric_field_v_per_angstrom = 1.65
    duty_cycle = 0.50
    stage_phase_delay_fs = 22.0
    spin_frustration_bias_t = 9.5
    self_repair_rate = 0.95


class CryoStabilizedBuffer(BufferConditions):
    temperature_c = 18.0
    ph = 7.2
    pressure_atm = 5.0
    ionic_strength_m = 0.20
    substrate_type = "H2O"


class DualStageTHzFusionTweezer(SupramolecularAssembly):
    name = "DualStage_THz_PPFusion_v1"
    scenario_id = "pp_fusion"
    domains = [Stage1PlanarClampDomain, Stage2C3ChuckDomain, RadiationArmorShell]
    clusters = [Stage1OsIrWClamp, Stage2ActinideC3Chuck]
    pulse_protocol = THzPhaseLockedProtocol
    buffer = CryoStabilizedBuffer
'''


SCENARIO_PP_FUSION = {
    "id": "pp_fusion",
    "title": "关卡二：太赫兹锁相双级镊飞米级 p-p 聚变 (THz Fusion Stress Test)",
    "description": (
        "极端压力测试关卡：第一级 Os/Ir/W 平面钳与第二级垂直 C3 对称 Th/Lu/Gd 三爪卡盘嵌套，"
        "在太赫兹锁相脉冲、三重态自旋阻挫、重元素电子屏蔽、O* 排杂与抗辐照自修复协同下，"
        "通过 QuTiP 含时量子演化推演飞米级 p-p 隧穿聚变及 511 keV 伽马能谱特征。"
    ),
    "template_code": PP_FUSION_TEMPLATE_CODE,
    "default_dt_hint": "+10 fs / +10 ns",
}
