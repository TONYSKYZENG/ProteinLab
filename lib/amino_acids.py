"""System preset library of real natural amino acids, peptides, and metalloproteins.

All sequences and metal cofactors in `lib/` are grounded in real structural biology
(UniProt / PDB) and are declaratively compatible with ProteinLab's AST sandbox.
"""

from __future__ import annotations

from typing import Dict

# 20 standard natural amino acids with authentic biophysical parameters:
# - code1: IUPAC 1-letter code
# - code3: IUPAC 3-letter code
# - name_zh / name_en: Chinese & English names
# - mw_da: monoisotopic/average residue molecular weight (Da, free amino acid)
# - hydropathy: Kyte-Doolittle hydropathy index (positive = hydrophobic, negative = hydrophilic)
# - category: physicochemical side-chain class
# - pka_sidechain: side-chain pKa (None if non-ionizable)
# - helix_propensity: Chou-Fasman alpha-helix propensity (P_alpha)
# - sheet_propensity: Chou-Fasman beta-sheet propensity (P_beta)
# - metal_chelator: whether side chain frequently coordinates catalytic metal ions
AMINO_ACIDS: Dict[str, Dict[str, object]] = {
    "A": {
        "code1": "A", "code3": "Ala", "name_zh": "丙氨酸", "name_en": "Alanine",
        "mw_da": 89.09, "hydropathy": 1.8, "category": "nonpolar_aliphatic",
        "pka_sidechain": None, "helix_propensity": 1.42, "sheet_propensity": 0.83,
        "metal_chelator": False,
    },
    "R": {
        "code1": "R", "code3": "Arg", "name_zh": "精氨酸", "name_en": "Arginine",
        "mw_da": 174.20, "hydropathy": -4.5, "category": "positively_charged",
        "pka_sidechain": 12.48, "helix_propensity": 0.98, "sheet_propensity": 0.93,
        "metal_chelator": False,
    },
    "N": {
        "code1": "N", "code3": "Asn", "name_zh": "天冬酰胺", "name_en": "Asparagine",
        "mw_da": 132.12, "hydropathy": -3.5, "category": "polar_uncharged",
        "pka_sidechain": None, "helix_propensity": 0.67, "sheet_propensity": 0.89,
        "metal_chelator": False,
    },
    "D": {
        "code1": "D", "code3": "Asp", "name_zh": "天冬氨酸", "name_en": "Aspartic acid",
        "mw_da": 133.10, "hydropathy": -3.5, "category": "negatively_charged",
        "pka_sidechain": 3.65, "helix_propensity": 1.01, "sheet_propensity": 0.54,
        "metal_chelator": True,  # Hard O-donor: coordinates Ca2+, Mn2+/3+/4+, Mg2+, Ln3+/An4+
    },
    "C": {
        "code1": "C", "code3": "Cys", "name_zh": "半胱氨酸", "name_en": "Cysteine",
        "mw_da": 121.16, "hydropathy": 2.5, "category": "polar_thiol",
        "pka_sidechain": 8.18, "helix_propensity": 0.70, "sheet_propensity": 1.19,
        "metal_chelator": True,  # Soft S-donor: coordinates Fe-S, Zn2+, Os/Ir/W/Pt
    },
    "Q": {
        "code1": "Q", "code3": "Gln", "name_zh": "谷氨酰胺", "name_en": "Glutamine",
        "mw_da": 146.15, "hydropathy": -3.5, "category": "polar_uncharged",
        "pka_sidechain": None, "helix_propensity": 1.11, "sheet_propensity": 1.10,
        "metal_chelator": False,
    },
    "E": {
        "code1": "E", "code3": "Glu", "name_zh": "谷氨酸", "name_en": "Glutamic acid",
        "mw_da": 147.13, "hydropathy": -3.5, "category": "negatively_charged",
        "pka_sidechain": 4.25, "helix_propensity": 1.51, "sheet_propensity": 0.37,
        "metal_chelator": True,  # Hard O-donor: classic bidentate/bridging ligand in PSII & EF-hand
    },
    "G": {
        "code1": "G", "code3": "Gly", "name_zh": "甘氨酸", "name_en": "Glycine",
        "mw_da": 75.07, "hydropathy": -0.4, "category": "special_flexible",
        "pka_sidechain": None, "helix_propensity": 0.57, "sheet_propensity": 0.75,
        "metal_chelator": False,
    },
    "H": {
        "code1": "H", "code3": "His", "name_zh": "组氨酸", "name_en": "Histidine",
        "mw_da": 155.16, "hydropathy": -3.2, "category": "positively_charged",
        "pka_sidechain": 6.00, "helix_propensity": 1.00, "sheet_propensity": 0.87,
        "metal_chelator": True,  # Borderline N-donor: heme proximal/distal ligand, Zn2+, Mn, Os/Ir
    },
    "I": {
        "code1": "I", "code3": "Ile", "name_zh": "异亮氨酸", "name_en": "Isoleucine",
        "mw_da": 131.17, "hydropathy": 4.5, "category": "nonpolar_aliphatic",
        "pka_sidechain": None, "helix_propensity": 1.08, "sheet_propensity": 1.60,
        "metal_chelator": False,
    },
    "L": {
        "code1": "L", "code3": "Leu", "name_zh": "亮氨酸", "name_en": "Leucine",
        "mw_da": 131.17, "hydropathy": 3.8, "category": "nonpolar_aliphatic",
        "pka_sidechain": None, "helix_propensity": 1.21, "sheet_propensity": 1.30,
        "metal_chelator": False,
    },
    "K": {
        "code1": "K", "code3": "Lys", "name_zh": "赖氨酸", "name_en": "Lysine",
        "mw_da": 146.19, "hydropathy": -3.9, "category": "positively_charged",
        "pka_sidechain": 10.53, "helix_propensity": 1.16, "sheet_propensity": 0.74,
        "metal_chelator": False,
    },
    "M": {
        "code1": "M", "code3": "Met", "name_zh": "蛋氨酸", "name_en": "Methionine",
        "mw_da": 149.21, "hydropathy": 1.9, "category": "nonpolar_thioether",
        "pka_sidechain": None, "helix_propensity": 1.45, "sheet_propensity": 1.05,
        "metal_chelator": True,  # Soft thioether S-donor: cytochrome c / Cu / Os/Ir axial ligand
    },
    "F": {
        "code1": "F", "code3": "Phe", "name_zh": "苯丙氨酸", "name_en": "Phenylalanine",
        "mw_da": 165.19, "hydropathy": 2.8, "category": "aromatic",
        "pka_sidechain": None, "helix_propensity": 1.13, "sheet_propensity": 1.38,
        "metal_chelator": False,
    },
    "P": {
        "code1": "P", "code3": "Pro", "name_zh": "脯氨酸", "name_en": "Proline",
        "mw_da": 115.13, "hydropathy": -1.6, "category": "special_rigid",
        "pka_sidechain": None, "helix_propensity": 0.57, "sheet_propensity": 0.55,
        "metal_chelator": False,
    },
    "S": {
        "code1": "S", "code3": "Ser", "name_zh": "丝氨酸", "name_en": "Serine",
        "mw_da": 105.09, "hydropathy": -0.8, "category": "polar_uncharged",
        "pka_sidechain": None, "helix_propensity": 0.77, "sheet_propensity": 0.75,
        "metal_chelator": False,
    },
    "T": {
        "code1": "T", "code3": "Thr", "name_zh": "苏氨酸", "name_en": "Threonine",
        "mw_da": 119.12, "hydropathy": -0.7, "category": "polar_uncharged",
        "pka_sidechain": None, "helix_propensity": 0.83, "sheet_propensity": 1.19,
        "metal_chelator": False,
    },
    "W": {
        "code1": "W", "code3": "Trp", "name_zh": "色氨酸", "name_en": "Tryptophan",
        "mw_da": 204.23, "hydropathy": -0.9, "category": "aromatic",
        "pka_sidechain": None, "helix_propensity": 1.08, "sheet_propensity": 1.37,
        "metal_chelator": False,
    },
    "Y": {
        "code1": "Y", "code3": "Tyr", "name_zh": "酪氨酸", "name_en": "Tyrosine",
        "mw_da": 181.19, "hydropathy": -1.3, "category": "aromatic",
        "pka_sidechain": 10.07, "helix_propensity": 0.69, "sheet_propensity": 1.47,
        "metal_chelator": False,  # Key redox radical relay (e.g., TyrZ in PSII)
    },
    "V": {
        "code1": "V", "code3": "Val", "name_zh": "缬氨酸", "name_en": "Valine",
        "mw_da": 117.15, "hydropathy": 4.2, "category": "nonpolar_aliphatic",
        "pka_sidechain": None, "helix_propensity": 1.06, "sheet_propensity": 1.70,
        "metal_chelator": False,
    },
}

# Pure string constants safe for direct AST sandbox import (e.g., `from lib.amino_acids import ...`)
ALL_STANDARD_AA = "ACDEFGHIKLMNPQRSTVWY"
HYDROPHOBIC_AA = "AILMFVWC"
HYDROPHILIC_AA = "RNDEQHKST"
POSITIVELY_CHARGED_AA = "KRH"
NEGATIVELY_CHARGED_AA = "DE"
AROMATIC_AA = "FWY"
METAL_CHELATING_AA = "CHDEM"
HELIX_FORMERS_AA = "EAMQLKFH"
SHEET_FORMERS_AA = "VIYFWLT"
TURN_BREAKERS_AA = "PGNS"

# Ready-to-use amphipathic linker & cap segments for sequence assembly in user code
AMPHIPATHIC_HELIX_UNIT = "EELKKAL"
FLEXIBLE_GS_LINKER = "GGSGGS"
HIS_CHELATION_TAG = "HCAKDLH"
CALCIFICATION_MOTIF = "DDEDKAE"
