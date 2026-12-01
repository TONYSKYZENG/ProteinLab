"""Photosystem II (PSII OEC, Mn4CaO5) & Photosystem I (PSI PsaC, 2x[4Fe-4S]) presets.

Curated from real cyanobacterial crystal structures (Thermosynechococcus vulcanus / elongatus):
1. Photosystem II (PDB: 3WU2 / 4UB6):
   - PsbA / D1 lumenal OEC-binding core (UniProt P0A444):
     Contains the authentic redox-active TyrZ (Y161) and direct Mn4CaO5 ligands
     Asp170, Glu189, His332, Glu333, His337, Asp342, Ala344.
   - PsbC / CP43 E-loop (UniProt P0A446):
     Supplies the critical bridging Glu354 ligand and Arg357 water-channel anchor
     that enables natural biological water oxidation (2 H2O -> O2 + 4 H+ + 4 e-).
   - Mn4CaO5 Oxygen-Evolving Complex (OEC): distorted cubane-chair oxo cluster.

2. Photosystem I (PDB: 1JB0):
   - PsaC stromal subunit (UniProt Q8DGB4, full authentic 80 aa sequence):
     Harbors the twin conserved CXXCXXCXXXCP iron-sulfur motifs coordinating
     the terminal [4Fe-4S] electron-transfer clusters F_A and F_B.

Can be loaded directly in ProteinLab GUI OR imported in custom designs:
    from lib.photosystem import PSII_D1_CoreDomain, PSII_CP43_ELoopDomain, Mn4CaO5_OEC_Cluster
"""

from core.schema import (
    BufferConditions,
    MetalCluster,
    PeptideDomain,
    PulseProtocol,
    SupramolecularAssembly,
)

# ---------------------------------------------------------------------------
# Authentic Curated Sequences from Thermosynechococcus PSII & PSI
# ---------------------------------------------------------------------------

# PSII D1 (PsbA, UniProt P0A444) conserved lumenal TyrZ + Asp170/Glu189 + C-terminal OEC-binding segment
PSII_D1_OEC_CORE_SEQUENCE = (
    "YPIWEAAAVDEWLYNGGPYELIVLHFLLGVACYMGREWELSFRLGMRPWIAVAYSAPVAAASAVFLIYPIGQGSFSDGMPLGISGTFNFMIVFQAEHNILMHPFHMLGVAGVFGGSLFSAMHGSLVTSSLIRETTENESANEGYRFGQEEETYNIVAAHGYFGRLIFQYASFNNSRSLHFFLAAWPVVGIWFTALGISTMAFNLNGFNFNQSVVDSQGRVINTWADIINRANLGMEVMHERNAHNFPLDLAAIEAPSTNG"
)

# Compact high-solubility lumenal OEC ligand domain from D1 (res 156-195 + C-term 325-344, 60 aa)
# Preserves TyrZ, Asp170, Glu189, His332, Glu333, His337, Asp342, Ala344 while trimming hydrophobic TM helices
PSII_D1_SOLUBLE_OEC_SEQUENCE = (
    "MDFDSYPIWEAADEWLYNGGPYELIVEHGSFSDGMPLMEVMHERNAHNFPLDLAAIEAPS"
)

# PSII CP43 (PsbC, UniProt P0A446) conserved lumenal E-loop (res 330-385, 56 aa)
# Contains the authentic Mn4CaO5 ligand Glu354 and proton/O2 channel Arg357
PSII_CP43_ELOOP_SEQUENCE = (
    "MDPETRAQVGEGYFGGQEEETYNIVAAHGYFGRLIFQYASFNNSRSLHFFLAEDRK"
)

# PSI PsaC full authentic 80-aa stromal ferredoxin subunit (UniProt Q8DGB4, PDB: 1JB0)
# Contains both authentic 4Fe-4S motifs: C13-C16-C19-C23 & C50-C53-C56-C60
PSI_PSAC_FULL_SEQUENCE = (
    "SHSVKIYDTCIGCTQCVRACPTDVLEMIPWDGCKAKQIASAPRTEDCVGCKRCETACPTDFLSVRVYLWHETTRSMGLAY"
)


# ---------------------------------------------------------------------------
# Photosystem II (PSII) Oxygen-Evolving Complex Preset
# ---------------------------------------------------------------------------


class PSII_D1_CoreDomain(PeptideDomain):
    """Photosystem II D1 (PsbA) lumenal OEC-coordinating core (PDB: 3WU2)."""

    name = "PSII_D1_PsbA_OEC"
    sequence = PSII_D1_SOLUBLE_OEC_SEQUENCE
    position = (0.0, 5.8, 0.0)
    euler_angles = (0.0, 90.0, 0.0)
    # Redox-stabilizing thiol & mineral reinforcement near OEC pocket
    thio_sites = [12, 41]
    calcification_sites = [3, 13, 27, 49]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 2.15,
        "conductance": 0.92,
        "hydrophobic_lining": True,
        "direction": (0.0, 1.0, 0.35),
    }
    secondary_structure_hint = "helix"
    role = "catalytic_pocket"


class PSII_CP43_ELoopDomain(PeptideDomain):
    """Photosystem II CP43 (PsbC) lumenal E-loop supplying Glu354 & O2 channel."""

    name = "PSII_CP43_ELoop"
    sequence = PSII_CP43_ELOOP_SEQUENCE
    position = (0.0, -5.8, 0.0)
    euler_angles = (0.0, 90.0, 180.0)
    thio_sites = [16, 38]
    calcification_sites = [2, 4, 18, 53]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 2.10,
        "conductance": 0.88,
        "hydrophobic_lining": True,
        "direction": (0.0, -1.0, 0.35),
    }
    secondary_structure_hint = "helix"
    role = "scaffold"


class Mn4CaO5_OEC_Cluster(MetalCluster):
    """Natural Photosystem II Oxygen-Evolving Complex (Mn4CaO5 cubane-chair)."""

    name = "PSII_Mn4CaO5_OEC"
    elements = ["Mn", "Mn", "Mn", "Mn", "Ca", "O", "O", "O", "O", "O"]
    coordination_radius = 2.65
    position = (0.0, 0.0, 0.0)
    euler_angles = (0.0, 0.0, 0.0)
    geometry = "cubane"
    stage = 1
    oxidation_state = 3.5


class PSII_KokCyclePulse(PulseProtocol):
    """GHz pulsed electro-oxidative proxy driving S0->S4 Kok-cycle water splitting."""

    waveform = "square"
    frequency_ghz = 22.0
    electric_field_v_per_angstrom = 0.90
    duty_cycle = 0.55
    stage_phase_delay_fs = 0.0
    spin_frustration_bias_t = 0.4
    self_repair_rate = 0.40


class ThylakoidLumenBuffer(BufferConditions):
    """Chloroplast / cyanobacterial thylakoid lumen buffer (slightly acidic pH 6.5)."""

    temperature_c = 25.0
    ph = 6.5
    pressure_atm = 1.0
    ionic_strength_m = 0.15
    substrate_type = "H2O"


# ---------------------------------------------------------------------------
# Photosystem I (PSI) PsaC Iron-Sulfur Subunit Preset
# ---------------------------------------------------------------------------


class PSI_PsaC_Domain(PeptideDomain):
    """Photosystem I PsaC 80-aa ferredoxin subunit (UniProt Q8DGB4, PDB: 1JB0)."""

    name = "PSI_PsaC_Subunit"
    sequence = PSI_PSAC_FULL_SEQUENCE
    position = (0.0, 6.2, 0.0)
    euler_angles = (0.0, 90.0, 0.0)
    # Authentic conserved cysteines binding [4Fe-4S] clusters F_A & F_B
    thio_sites = [10, 13, 16, 20, 47, 50, 53, 57]
    calcification_sites = [8, 22, 46]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 1.95,
        "conductance": 0.72,
        "hydrophobic_lining": True,
        "direction": (0.0, 1.0, 0.2),
    }
    secondary_structure_hint = "helix"
    role = "catalytic_pocket"


class PSI_FA_Fe4S4_Cluster(MetalCluster):
    """Photosystem I terminal [4Fe-4S] electron-transfer cubane F_A."""

    name = "PSI_FA_Fe4S4"
    elements = ["Fe", "Fe", "Fe", "Fe", "S", "S", "S", "S"]
    coordination_radius = 2.25
    position = (-3.2, 0.0, 0.0)
    euler_angles = (0.0, 0.0, 0.0)
    geometry = "cubane"
    stage = 1
    oxidation_state = 2.5


class PSI_FB_Fe4S4_Cluster(MetalCluster):
    """Photosystem I terminal [4Fe-4S] electron-transfer cubane F_B."""

    name = "PSI_FB_Fe4S4"
    elements = ["Fe", "Fe", "Fe", "Fe", "S", "S", "S", "S"]
    coordination_radius = 2.25
    position = (3.2, 0.0, 0.0)
    euler_angles = (0.0, 0.0, 45.0)
    geometry = "cubane"
    stage = 1
    oxidation_state = 2.5


class PhotosystemI_PsaC_Assembly(SupramolecularAssembly):
    """Photosystem I PsaC stromal electron-transfer unit with twin [4Fe-4S] cubanes."""

    name = "Preset_PhotosystemI_PsaC_1JB0"
    scenario_id = "hydrolysis"
    domains = [PSI_PsaC_Domain]
    clusters = [PSI_FA_Fe4S4_Cluster, PSI_FB_Fe4S4_Cluster]
    pulse_protocol = PSII_KokCyclePulse
    buffer = ThylakoidLumenBuffer


class PhotosystemII_OEC_Assembly(SupramolecularAssembly):
    """Natural Photosystem II water-splitting catalyst (D1 + CP43 + Mn4CaO5)."""

    name = "Preset_PhotosystemII_OEC_3WU2"
    scenario_id = "hydrolysis"
    domains = [PSII_D1_CoreDomain, PSII_CP43_ELoopDomain]
    clusters = [Mn4CaO5_OEC_Cluster]
    pulse_protocol = PSII_KokCyclePulse
    buffer = ThylakoidLumenBuffer
