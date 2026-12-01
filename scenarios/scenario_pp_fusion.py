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

PP_FUSION_TEMPLATE_CODE = '''"""Scenario 2: THz Dual-Stage Molecular Tweezer for Femtometer p-p Fusion (THz Dual-Stage Fusion Stress Test)
Extreme stress test: structural survival and 511 keV fusion signal require satisfying all four coupled physical conditions:
1. Clash-free nested topology: Stage-1 planar clamp (Os/Ir/W, stage=1) + Stage-2 vertical C3 three-jaw chuck (Th/Lu/Gd, stage=2).
2. Quantum spin frustration & THz phase locking: strong spin-orbit coupling + spin_frustration_bias_t to delay premature H2 bonding,
   paired with 2.5~5.5 THz carrier frequency and stage_phase_delay_fs (~18~36 fs) for femtometer wavepacket compression.
3. Singlet oxygen radical exhaust: high-conductance oxygen_exhaust_channel to evacuate O* in time, preventing irreversible oxidative disintegration.
4. Radiation-resistant self-repair armor: sufficient calcification_sites / thio_sites paired with self_repair_rate,
   otherwise 511 keV positron-annihilation gamma rays will cause instant irreversible radiation carbonization of the protein backbone!
Tip: Try lowering self_repair_rate to 0.05 or changing stage_phase_delay_fs to 120.0, then advance time to observe the physical consequences!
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
    "title": "Scenario 2: THz Dual-Stage Tweezer Femtometer p-p Fusion (Stress Test)",
    "description": (
        "Extreme stress test: coaxial Stage-1 Os/Ir/W planar clamp + Stage-2 vertical C3 "
        "Th/Lu/Gd chuck under THz phase-locked pulses, triplet spin frustration, heavy-Z "
        "electron screening, O* exhaust, and radiation self-repair via QuTiP evolution."
    ),
    "template_code": PP_FUSION_TEMPLATE_CODE,
    "default_dt_hint": "+10 fs / +10 ns",
}
