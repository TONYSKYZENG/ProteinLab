"""Human Adult Hemoglobin (HbA, alpha2-beta2) & Heme-b Fe-Porphyrin IX preset.

Curated from real human UniProt & PDB structural biology records:
- Hemoglobin subunit alpha (HBA1, UniProt P69905, 141 aa, PDB: 1A3N / 2DN1):
  Distal His58 (E7) stabilizes bound O2 via H-bonding; Proximal His87 (F8)
  coordinates the Heme-b Fe(II) center directly.
- Hemoglobin subunit beta (HBB, UniProt P68871, 146 aa, PDB: 1A3N / 2DN1):
  Distal His63 (E7) & Proximal His92 (F8) coordinate the beta-subunit Heme-b Fe(II).
- Heme-b prosthetic group: Fe(II) coordinated by four pyrrole N atoms in a planar
  protoporphyrin IX ring.

This module can be loaded directly from the ProteinLab preset selector OR imported
into custom user designs via:
    from lib.hemoglobin import HemoglobinAlphaDomain, HemoglobinBetaDomain, HemeB_FeCluster
"""

from core.schema import (
    BufferConditions,
    MetalCluster,
    PeptideDomain,
    PulseProtocol,
    SupramolecularAssembly,
)

# Real mature Human Hemoglobin alpha-chain sequence (UniProt P69905, 141 aa, initiator Met cleaved)
HBA1_HUMAN_SEQUENCE = (
    "VLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSHGSAQVKGHGKKVADALTNAVAHVDDMPNALSALSDLHAHKLRVDPVNFKLLSHCLLVTLAAHLPAEFTPAVHASLDKFLASVSTVLTSKYR"
)

# Real mature Human Hemoglobin beta-chain sequence (UniProt P68871, 146 aa, initiator Met cleaved)
HBB_HUMAN_SEQUENCE = (
    "VHLTPEEKSAVTALWGKVNVDEVGGEALGRLLVVYPWTQRFFESFGDLSTPDAVMGNPKVKAHGKKVLGAFSDGLAHLDNLKGTFATLSELHCDKLHVDPENFRLLGNVLVCVLAHHFGKEFTPPVQAAYQKVVAGVANALAHKYH"
)

# Compact E/F-helix Heme-pocket core of HBA1 (res 50-95, includes distal His58 & proximal His87)
HBA1_HEME_POCKET_CORE = "SHGSAQVKGHGKKVADALTNAVAHVDDMPNALSALSDLHAHKLRVD"

# Compact E/F-helix Heme-pocket core of HBB (res 55-100, includes distal His63 & proximal His92)
HBB_HEME_POCKET_CORE = "MGNPKVKAHGKKVLGAFSDGLAHLDNLKGTFATLSELHCDKLHVDP"


class HemoglobinAlphaDomain(PeptideDomain):
    """Human Hemoglobin alpha-1 subunit (HBA1, 141 aa, UniProt P69905)."""

    name = "HbA_Alpha_Subunit"
    sequence = HBA1_HUMAN_SEQUENCE
    position = (0.0, 10.8, 0.0)
    euler_angles = (0.0, 90.0, 0.0)
    # Cys104 + structural proximal/distal stabilization markers
    thio_sites = [104]
    calcification_sites = [6, 47, 74, 85]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 2.05,
        "conductance": 0.86,
        "hydrophobic_lining": True,
        "direction": (0.0, 1.0, 0.3),
    }
    secondary_structure_hint = "helix"
    role = "catalytic_pocket"


class HemoglobinBetaDomain(PeptideDomain):
    """Human Hemoglobin beta-1 subunit (HBB, 146 aa, UniProt P68871)."""

    name = "HbA_Beta_Subunit"
    sequence = HBB_HUMAN_SEQUENCE
    position = (0.0, -10.8, 0.0)
    euler_angles = (0.0, 90.0, 180.0)
    # Real native Cys93 (beta-93 allosteric thiol) & Cys112
    thio_sites = [93, 112]
    calcification_sites = [21, 52, 73, 94]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 2.05,
        "conductance": 0.84,
        "hydrophobic_lining": True,
        "direction": (0.0, -1.0, 0.3),
    }
    secondary_structure_hint = "helix"
    role = "scaffold"


class HemeB_FeCluster(MetalCluster):
    """Planar Heme-b (Fe-Protoporphyrin IX) active site coordinated by His(F8)."""

    name = "HemeB_FeN4_Alpha"
    elements = ["Fe", "N", "N", "N", "N"]
    coordination_radius = 2.02
    position = (0.0, 4.2, 0.0)
    euler_angles = (0.0, 0.0, 0.0)
    geometry = "planar_clamp"
    stage = 1
    oxidation_state = 2.0


class HemeB_FeClusterBeta(MetalCluster):
    """Second Heme-b prosthetic center residing in the beta-subunit pocket."""

    name = "HemeB_FeN4_Beta"
    elements = ["Fe", "N", "N", "N", "N"]
    coordination_radius = 2.02
    position = (0.0, -4.2, 0.0)
    euler_angles = (0.0, 0.0, 180.0)
    geometry = "planar_clamp"
    stage = 1
    oxidation_state = 2.0


class HemoglobinPulseProtocol(PulseProtocol):
    """Gentle GHz electrochemical probe suitable for Fe(II)/Fe(III) heme redox."""

    waveform = "square"
    frequency_ghz = 18.0
    electric_field_v_per_angstrom = 0.65
    duty_cycle = 0.50
    stage_phase_delay_fs = 0.0
    spin_frustration_bias_t = 0.2
    self_repair_rate = 0.25


class BloodPlasmaBuffer(BufferConditions):
    """Human physiological arterial blood buffer (37.0 C, pH 7.40)."""

    temperature_c = 37.0
    ph = 7.4
    pressure_atm = 1.0
    ionic_strength_m = 0.15
    substrate_type = "H2O"


class HumanHemoglobinAssembly(SupramolecularAssembly):
    """Human Hemoglobin alpha-beta functional dimer with dual Heme-b FeN4 centers."""

    name = "Preset_Human_Hemoglobin_HbA_1A3N"
    scenario_id = "hydrolysis"
    domains = [HemoglobinAlphaDomain, HemoglobinBetaDomain]
    clusters = [HemeB_FeCluster, HemeB_FeClusterBeta]
    pulse_protocol = HemoglobinPulseProtocol
    buffer = BloodPlasmaBuffer
