"""Scenario 1: GHz Electro-Oxidative Water Hydrolysis & Biomimetic OEC Catalyst.

Standard scientific exploration benchmark:
Design a colloidally stable heavy-metal / oxo-cluster chelating metalloprotein
that folds cleanly into a compact monomer, weakens water O-H bonds under GHz
square-wave electric pulses, sustains high O2/H2 evolution, and evacuates
singlet oxygen radicals (O*) before oxidative chain scission destroys the scaffold.
"""

from __future__ import annotations

HYDROLYSIS_TEMPLATE_CODE = '''"""Scenario 1: GHz Pulsed Electro-Oxidative Water Hydrolysis & Biomimetic OEC Catalyst
Design Goals:
1. Build a stably folded amphipathic polypeptide scaffold avoiding hydrophobic collapse or steric clashes.
2. Arrange Os/Ir/W (or Mn/Ca) catalytic metal clusters with chelating residues (H/C/D/E + thio_sites).
3. Configure an oxygen_exhaust_channel to evacuate singlet oxygen radicals (O*) from O-H cleavage.
4. Tune GHz square-wave frequency and local electric field to maximize O2/H2 catalytic evolution.
Tip: Try mutating the sequence to all-hydrophobic (e.g., LLLLL...) or disabling the exhaust channel to observe irreversible failure!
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
    # Amphipathic alpha-helix enriched in His/Cys/Asp/Glu chelators and charged exterior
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
    "title": "Scenario 1: GHz Electro-Oxidative Hydrolysis & Biomimetic OEC",
    "description": (
        "Standard research exploration: pair Os/Ir/W/Mn clusters with amphipathic peptide "
        "ligands under GHz square-wave pulses to weaken water O-H bonds, drive O2/H2 "
        "evolution, and evacuate singlet O* radicals via exhaust channels."
    ),
    "template_code": HYDROLYSIS_TEMPLATE_CODE,
    "default_dt_hint": "+10 ns",
}
