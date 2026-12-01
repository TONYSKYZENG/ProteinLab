"""Real natural & canonical de novo peptide motifs (from PDB / UniProt).

All classes inherit from ProteinLab declarative schema bases so they can be
loaded directly into the simulator or imported inside user design code via:
    from lib.peptides import GCN4LeucineZipper, Zif268ZincFingerDomain, ...
"""

from core.schema import (
    BufferConditions,
    MetalCluster,
    PeptideDomain,
    PulseProtocol,
    SupramolecularAssembly,
)

# ---------------------------------------------------------------------------
# Authentic Peptide Sequences (PDB / UniProt curated)
# ---------------------------------------------------------------------------

# 1. Yeast GCN4-p1 Leucine Zipper coiled-coil (PDB: 2ZTA, 33 aa)
GCN4_P1_SEQUENCE = "RMKQLEDKVEELLSKNYHLENEVARLKKLVGER"

# 2. Mouse Zif268 C2H2 Zinc Finger 1 (PDB: 1AAY, 27 aa; Cys3, Cys8, His21, His25 bind Zn2+)
ZIF268_ZF1_SEQUENCE = "YACPVESCDRRFSRSDELTRHIRIHTG"

# 3. Human Calmodulin EF-Hand 1 Ca2+-binding motif (UniProt: P0DP23, res 10-50, 41 aa)
CALMODULIN_EF1_SEQUENCE = "IAEFKEAFSLFDKDGDGTITTKELGTVMRSLGQNPTEAELQ"

# 4. Pyrococcus furiosus Rubredoxin Fe(Cys)4 electron-transfer protein (PDB: 1BRF, 53 aa)
RUBREDOXIN_PF_SEQUENCE = "AKWVCKICGYIYDEDAGDPDNGISPGTKFEELPDDWVCPICGAPKSEFEKLED"

# 5. Trp-Cage TC5b ultrafast-folding mini-protein (PDB: 1L2Y, 20 aa)
TRP_CAGE_TC5B_SEQUENCE = "NLYIQWLKDGGPSSGRPPPS"


# ---------------------------------------------------------------------------
# Declarative PeptideDomain & MetalCluster Presets
# ---------------------------------------------------------------------------


class GCN4LeucineZipper(PeptideDomain):
    """Canonical amphipathic coiled-coil dimerization scaffold (PDB: 2ZTA)."""

    name = "GCN4_p1_CoiledCoil"
    sequence = GCN4_P1_SEQUENCE
    position = (0.0, 5.4, 0.0)
    euler_angles = (0.0, 90.0, 0.0)
    thio_sites = []
    calcification_sites = [6, 12, 20]
    secondary_structure_hint = "helix"
    role = "scaffold"


class Zif268ZincFingerDomain(PeptideDomain):
    """Classical beta-beta-alpha C2H2 zinc finger DNA-binding motif (PDB: 1AAY)."""

    name = "Zif268_C2H2_Finger1"
    sequence = ZIF268_ZF1_SEQUENCE
    position = (0.0, 4.8, 0.0)
    euler_angles = (0.0, 90.0, 0.0)
    thio_sites = [3, 8]
    calcification_sites = []
    secondary_structure_hint = "helix"
    role = "catalytic_pocket"


class ZincTetrahedralCluster(MetalCluster):
    """Structural Zn(II) center coordinated by Cys2His2 in Zif268."""

    name = "Zn_C2H2_Core"
    elements = ["Zn"]
    coordination_radius = 2.05
    position = (0.0, 0.0, 0.0)
    euler_angles = (0.0, 0.0, 0.0)
    geometry = "tetrahedral"
    stage = 1
    oxidation_state = 2.0


class CalmodulinEFHandDomain(PeptideDomain):
    """Helix-loop-helix EF-hand Ca2+ sensor motif from human Calmodulin (P0DP23)."""

    name = "Calmodulin_EFHand1"
    sequence = CALMODULIN_EF1_SEQUENCE
    position = (0.0, -5.2, 0.0)
    euler_angles = (0.0, 90.0, 180.0)
    thio_sites = []
    calcification_sites = [12, 14, 16, 23]
    secondary_structure_hint = "helix"
    role = "scaffold"


class RubredoxinDomain(PeptideDomain):
    """Hyperthermophilic P. furiosus Rubredoxin Fe(S-Cys)4 protein (PDB: 1BRF)."""

    name = "Pf_Rubredoxin"
    sequence = RUBREDOXIN_PF_SEQUENCE
    position = (0.0, 5.2, 0.0)
    euler_angles = (0.0, 90.0, 0.0)
    thio_sites = [5, 8, 38, 41]
    calcification_sites = [13, 15, 31]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 1.9,
        "conductance": 0.65,
        "hydrophobic_lining": True,
        "direction": (0.0, 1.0, 0.2),
    }
    secondary_structure_hint = "sheet"
    role = "catalytic_pocket"


class RubredoxinFeS4Cluster(MetalCluster):
    """Tetrahedral [Fe(S-Cys)4] redox center of hyperthermophilic Rubredoxin."""

    name = "FeS4_Rubredoxin_Core"
    elements = ["Fe", "S", "S", "S", "S"]
    coordination_radius = 2.28
    position = (0.0, 0.0, 0.0)
    euler_angles = (0.0, 0.0, 0.0)
    geometry = "tetrahedral"
    stage = 1
    oxidation_state = 3.0


class PhysiologicalBuffer(BufferConditions):
    temperature_c = 25.0
    ph = 7.4
    pressure_atm = 1.0
    ionic_strength_m = 0.15
    substrate_type = "H2O"


class MildProbePulse(PulseProtocol):
    waveform = "square"
    frequency_ghz = 12.0
    electric_field_v_per_angstrom = 0.45
    duty_cycle = 0.50
    stage_phase_delay_fs = 0.0
    spin_frustration_bias_t = 0.0
    self_repair_rate = 0.20


class RubredoxinFeSAssembly(SupramolecularAssembly):
    """Preset assembly: P. furiosus Rubredoxin + GCN4 stabilizing partner."""

    name = "Preset_Rubredoxin_FeS4_1BRF"
    scenario_id = "hydrolysis"
    domains = [RubredoxinDomain, CalmodulinEFHandDomain]
    clusters = [RubredoxinFeS4Cluster]
    pulse_protocol = MildProbePulse
    buffer = PhysiologicalBuffer
