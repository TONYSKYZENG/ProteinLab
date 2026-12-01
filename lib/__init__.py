"""ProteinLab built-in biological preset library (`lib/`).

Provides:
- `amino_acids.py`: All 20 natural amino acids with biophysical properties & group constants.
- `peptides.py`: Real PDB/UniProt peptide motifs (GCN4-p1, Zif268 Zn-finger, Calmodulin EF-hand, Rubredoxin, Trp-cage).
- `hemoglobin.py`: Human adult Hemoglobin (HbA alpha/beta subunits + Heme-b FeN4 prosthetic centers).
- `photosystem.py`: Photosystem II OEC (D1/CP43 + Mn4CaO5) and Photosystem I (PsaC + twin [4Fe-4S]).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List

from lib.amino_acids import AMINO_ACIDS
from lib.hemoglobin import (
    HBA1_HUMAN_SEQUENCE,
    HBB_HUMAN_SEQUENCE,
    HemeB_FeCluster,
    HemoglobinAlphaDomain,
    HemoglobinBetaDomain,
    HumanHemoglobinAssembly,
)
from lib.peptides import (
    CalmodulinEFHandDomain,
    GCN4LeucineZipper,
    RubredoxinDomain,
    RubredoxinFeS4Cluster,
    RubredoxinFeSAssembly,
    Zif268ZincFingerDomain,
    ZincTetrahedralCluster,
)
from lib.photosystem import (
    Mn4CaO5_OEC_Cluster,
    PSI_FA_Fe4S4_Cluster,
    PSI_FB_Fe4S4_Cluster,
    PSI_PsaC_Domain,
    PSII_CP43_ELoopDomain,
    PSII_D1_CoreDomain,
    PhotosystemI_PsaC_Assembly,
    PhotosystemII_OEC_Assembly,
)


@dataclass(frozen=True)
class LibPresetEntry:
    """Metadata for a built-in biological preset viewable in the GUI selector."""

    key: str
    title: str
    description: str
    file_path: Path
    source_code: str


def list_lib_presets() -> List[LibPresetEntry]:
    """Return all built-in runnable protein presets from `lib/` for GUI & CLI discovery."""
    lib_dir = Path(__file__).resolve().parent
    psi_wrapper_code = '''"""[lib] Photosystem I PsaC Subunit with Twin [4Fe-4S] Clusters (PDB: 1JB0)
Demonstrates reusing system library presets safely via `from lib.photosystem import ...`!
"""

from core.schema import SupramolecularAssembly
from lib.photosystem import (
    PSI_FA_Fe4S4_Cluster,
    PSI_FB_Fe4S4_Cluster,
    PSI_PsaC_Domain,
    PSII_KokCyclePulse,
    ThylakoidLumenBuffer,
)


class PhotosystemI_PsaC_Preset(SupramolecularAssembly):
    name = "Preset_PhotosystemI_PsaC_1JB0"
    scenario_id = "hydrolysis"
    domains = [PSI_PsaC_Domain]
    clusters = [PSI_FA_Fe4S4_Cluster, PSI_FB_Fe4S4_Cluster]
    pulse_protocol = PSII_KokCyclePulse
    buffer = ThylakoidLumenBuffer
'''
    specs = [
        (
            "lib::photosystem_ii",
            "[lib] Photosystem II Oxygen-Evolving Complex (PSII OEC · Mn₄CaO₅)",
            "Authentic cyanobacterial Photosystem II (PDB: 3WU2) D1/CP43 lumenal OEC core with native Mn4CaO5 cubane cluster.",
            lib_dir / "photosystem.py",
            None,
        ),
        (
            "lib::photosystem_i",
            "[lib] Photosystem I Iron-Sulfur Center (PSI PsaC · 2×[4Fe-4S])",
            "Authentic 80-aa cyanobacterial Photosystem I PsaC subunit (PDB: 1JB0) with twin [4Fe-4S] clusters via `from lib.photosystem import ...`.",
            lib_dir / "photosystem.py",
            psi_wrapper_code,
        ),
        (
            "lib::hemoglobin",
            "[lib] Human Adult Hemoglobin (HbA · Dual Heme-b FeN₄)",
            "Authentic human Hemoglobin alpha/beta full-length subunits (UniProt P69905/P68871, PDB: 1A3N) with dual Heme-b FeN4 centers.",
            lib_dir / "hemoglobin.py",
            None,
        ),
        (
            "lib::peptides_rubredoxin",
            "[lib] Canonical Natural Peptides & Rubredoxin (FeS₄ · GCN4 · Zif268)",
            "Curated hyperthermophilic Rubredoxin (PDB: 1BRF), Calmodulin EF-hand, GCN4 leucine zipper, and Zif268 C2H2 zinc finger.",
            lib_dir / "peptides.py",
            None,
        ),
    ]

    entries: List[LibPresetEntry] = []
    for key, title, desc, path, override_code in specs:
        if path.is_file():
            entries.append(
                LibPresetEntry(
                    key=key,
                    title=title,
                    description=desc,
                    file_path=path,
                    source_code=override_code if override_code is not None else path.read_text(encoding="utf-8"),
                )
            )
    return entries


__all__ = [
    "AMINO_ACIDS",
    "HBA1_HUMAN_SEQUENCE",
    "HBB_HUMAN_SEQUENCE",
    "HemoglobinAlphaDomain",
    "HemoglobinBetaDomain",
    "HemeB_FeCluster",
    "HumanHemoglobinAssembly",
    "PSII_D1_CoreDomain",
    "PSII_CP43_ELoopDomain",
    "Mn4CaO5_OEC_Cluster",
    "PhotosystemII_OEC_Assembly",
    "PSI_PsaC_Domain",
    "PSI_FA_Fe4S4_Cluster",
    "PSI_FB_Fe4S4_Cluster",
    "PhotosystemI_PsaC_Assembly",
    "GCN4LeucineZipper",
    "Zif268ZincFingerDomain",
    "ZincTetrahedralCluster",
    "CalmodulinEFHandDomain",
    "RubredoxinDomain",
    "RubredoxinFeS4Cluster",
    "RubredoxinFeSAssembly",
    "LibPresetEntry",
    "list_lib_presets",
]
