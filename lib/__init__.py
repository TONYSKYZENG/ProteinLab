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
    psi_wrapper_code = '''"""[lib] 光系统 I PsaC 亚基与双 [4Fe-4S] 电子传递簇 (PDB: 1JB0)
演示如何通过 AST 安全沙盒直接 `from lib.photosystem import ...` 复用系统预设组件！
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
            "[lib] 光系统 II 放氧复合物 (Photosystem II OEC · Mn₄CaO₅)",
            "真实蓝藻光系统 II (PDB: 3WU2) 的 D1/CP43 腔面配位核心 + 天然 Mn4CaO5 放氧簇，适合直接测试生物放氧水解或作为重元素改造蓝本。",
            lib_dir / "photosystem.py",
            None,
        ),
        (
            "lib::photosystem_i",
            "[lib] 光系统 I 铁硫反应中心 (Photosystem I PsaC · 2×[4Fe-4S])",
            "真实蓝藻光系统 I PsaC 全长 80 aa 亚基 (PDB: 1JB0) + 双 [4Fe-4S] 立方烷电子传递簇，并演示 `from lib.photosystem import ...` 复用语法。",
            lib_dir / "photosystem.py",
            psi_wrapper_code,
        ),
        (
            "lib::hemoglobin",
            "[lib] 人类血红蛋白 (Human Hemoglobin HbA · Heme-b FeN₄)",
            "真实人类成人血红蛋白 (UniProt P69905/P68871, PDB: 1A3N) alpha/beta 亚基全长序列 + 双血红素 Heme-b 铁卟啉活性中心。",
            lib_dir / "hemoglobin.py",
            None,
        ),
        (
            "lib::peptides_rubredoxin",
            "[lib] 经典自然多肽与红氧还蛋白 (Rubredoxin FeS₄ · GCN4 · Zif268)",
            "收录真实超嗜热古菌红氧还蛋白 (PDB: 1BRF)、钙调蛋白 EF-hand、GCN4 亮氨酸拉链与 Zif268 锌指等经典多肽结构模体。",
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
