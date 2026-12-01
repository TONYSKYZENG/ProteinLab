"""Scenario 1: GHz Electro-Oxidative Water Hydrolysis & Biomimetic OEC Catalyst.

Standard scientific exploration benchmark:
Design a colloidally stable heavy-metal / oxo-cluster chelating metalloprotein
that folds cleanly into a compact monomer, weakens water O-H bonds under GHz
square-wave electric pulses, sustains high O2/H2 evolution, and evacuates
singlet oxygen radicals (O*) before oxidative chain scission destroys the scaffold.
"""

from __future__ import annotations

HYDROLYSIS_TEMPLATE_CODE = '''"""关卡一：吉赫兹电脉冲辅助电氧水解与仿生放氧催化剂 (Hydrolysis Catalyst)
设计目标：
1. 构建稳定折叠的亲/疏水两亲性多肽骨架，避免疏水暴露或空间碰撞导致的不可逆团聚沉淀。
2. 合理排布 Os/Ir/W（或 Mn/Ca）重金属催化簇与螯合位点（H/C/D/E + 硫代加固）。
3. 配置氧原子排杂通道（oxygen_exhaust_channel），及时排出 O-H 断键产生的单线态氧自由基 O*。
4. 调节吉赫兹（GHz）方波脉冲频率与局域电场强度，最大化 O2/H2 催化析出速率。
提示：尝试修改频率、电场强度、疏水序列（如全换成 LLLLL...）或关闭排杂通道，观察不可逆失效！
"""

from core.schema import (
    BufferConditions,
    MetalCluster,
    PeptideDomain,
    PulseProtocol,
    SupramolecularAssembly,
)


class HelixChelatorNorth(PeptideDomain):
    name = "HelixChelatorNorth"
    # 两亲性 alpha-螺旋，富含 His/Cys/Asp/Glu 金属螯合残基与带电亲水外表面
    sequence = "MDEELKKHCAKDLHEELKKHCEKDLKKAA"
    position = (0.0, 5.2, 0.0)
    euler_angles = (0.0, 90.0, 0.0)
    thio_sites = [9, 21]
    calcification_sites = [4, 15, 26]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 2.1,
        "conductance": 0.88,
        "hydrophobic_lining": True,
        "direction": (0.0, 1.0, 0.4),
    }
    secondary_structure_hint = "helix"
    role = "catalytic_pocket"


class HelixChelatorSouth(PeptideDomain):
    name = "HelixChelatorSouth"
    sequence = "MKEELRDHCEKDLHKELKKHCDKELEKAA"
    position = (0.0, -5.2, 0.0)
    euler_angles = (0.0, 90.0, 180.0)
    thio_sites = [9, 21]
    calcification_sites = [5, 16, 25]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 2.0,
        "conductance": 0.72,
        "hydrophobic_lining": True,
        "direction": (0.0, -1.0, 0.4),
    }
    secondary_structure_hint = "helix"
    role = "scaffold"


class OsIrWCatalyticCluster(MetalCluster):
    name = "OsIrW_OxoCore"
    elements = ["Os", "Ir", "W", "Mn"]
    coordination_radius = 2.35
    position = (0.0, 0.0, 0.0)
    euler_angles = (0.0, 0.0, 0.0)
    geometry = "cubane"
    stage = 1
    oxidation_state = 3.5


class GHzHydrolysisPulse(PulseProtocol):
    waveform = "square"
    frequency_ghz = 24.0
    electric_field_v_per_angstrom = 0.85
    duty_cycle = 0.55
    stage_phase_delay_fs = 0.0
    spin_frustration_bias_t = 0.5
    self_repair_rate = 0.35


class HydrolysisBuffer(BufferConditions):
    temperature_c = 28.0
    ph = 7.4
    pressure_atm = 1.0
    ionic_strength_m = 0.15
    substrate_type = "H2O"


class BiomimeticOECDesign(SupramolecularAssembly):
    name = "BiomimeticOEC_OsIrW_v1"
    scenario_id = "hydrolysis"
    domains = [HelixChelatorNorth, HelixChelatorSouth]
    clusters = [OsIrWCatalyticCluster]
    pulse_protocol = GHzHydrolysisPulse
    buffer = HydrolysisBuffer
'''


SCENARIO_HYDROLYSIS = {
    "id": "hydrolysis",
    "title": "关卡一：电氧水解与仿生放氧催化剂 (GHz Hydrolysis)",
    "description": (
        "常规科研探索关卡：利用 Os/Ir/W/Mn 重元素金属簇与两亲性多肽配体，"
        "在吉赫兹方波电脉冲辅助下削弱水分子 O-H 键级，实现高活性放氧/产氢催化，"
        "同时通过氧排杂通道防止单线态氧自由基 O* 氧化解体。"
    ),
    "template_code": HYDROLYSIS_TEMPLATE_CODE,
    "default_dt_hint": "+10 ns",
}
