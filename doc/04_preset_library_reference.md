# 04 · `lib/` Preset Biomolecule Library Reference

The `lib/` directory contains ProteinLab's built-in **natural amino acid physicochemical database, classic peptide structural motifs, and representative natural metalloproteins** (sourced from real UniProt / PDB crystal structures). They can be loaded directly from the GUI dropdown or safely imported in custom code via `from lib.<module> import ...`.

---

## 1. `lib/amino_acids.py` — 20 Natural Amino Acids & Sequence Constants

- `AMINO_ACIDS`: Contains 3-letter/1-letter codes, bilingual names, molecular weight (Da), Kyte-Doolittle hydropathy index, side-chain $pK_a$, Chou-Fasman $\alpha$-helix/$\beta$-sheet propensities, and metal-chelation flags for all 20 standard amino acids.
- **Sandbox-Safe String Constants** (import directly and combine with `+` / `*`):
  - `METAL_CHELATING_AA = "CHDEM"`
  - `AMPHIPATHIC_HELIX_UNIT = "EELKKAL"`
  - `FLEXIBLE_GS_LINKER = "GGSGGS"`
  - `HIS_CHELATION_TAG = "HCAKDLH"`
  - `CALCIFICATION_MOTIF = "DDEDKAE"`

---

## 2. `lib/peptides.py` — Classic Peptide Motifs & Rubredoxin

| Preset Class / Constant | Real Source (PDB / UniProt) | Length & Cofactor | Biochemical Function |
| :--- | :--- | :--- | :--- |
| `GCN4LeucineZipper` | Yeast transcription factor GCN4-p1 (`PDB: 2ZTA`) | 33 aa | Classic amphipathic coiled-coil dimerization scaffold |
| `Zif268ZincFingerDomain` + `ZincTetrahedralCluster` | Mouse transcription factor Zif268 (`PDB: 1AAY`) | 27 aa + `Zn²⁺` | Classic $\text{Cys}_2\text{His}_2$ tetrahedral zinc-finger fold |
| `CalmodulinEFHandDomain` | Human calmodulin CALM1 (`UniProt: P0DP23`) | 41 aa + `Ca²⁺` | Classic helix-loop-helix EF-Hand calcium-binding mineralization motif |
| `RubredoxinDomain` + `RubredoxinFeS4Cluster` | Hyperthermophilic archaeon *Pyrococcus furiosus* (`PDB: 1BRF`) | 53 aa + `[Fe(S-Cys)₄]` | Hyperthermostable ($T_m > 90^\circ\text{C}$) iron-sulfur single-electron transfer protein |
| `TRP_CAGE_TC5B_SEQUENCE` | Designed ultrafast-folding miniprotein TC5b (`PDB: 1L2Y`) | 20 aa | Microsecond-folding hydrophobic tryptophan cage |

Runnable assembly preset: `RubredoxinFeSAssembly`.

---

## 3. `lib/hemoglobin.py` — Human Adult Hemoglobin (Hemoglobin HbA)

- **Real Structure Source**: Human adult hemoglobin $\alpha_1$ chain (`HBA1`, UniProt `P69905`, 141 aa) and $\beta_1$ chain (`HBB`, UniProt `P68871`, 146 aa), crystal structures `PDB: 1A3N / 2DN1`.
- **Key Biochemical Features**:
  - `HemoglobinAlphaDomain`: Full mature 141 aa sequence including distal `His58 (E7)` and proximal `His87 (F8)` axial heme ligands;
  - `HemoglobinBetaDomain`: Full mature 146 aa sequence including distal `His63 (E7)`, proximal `His92 (F8)`, and allosteric thiol `Cys93`;
  - `HemeB_FeCluster` / `HemeB_FeClusterBeta`: Planar 4-coordinate `FeN4` Heme-b (protoporphyrin IX) active center in physiological arterial blood buffer (`37.0 °C`, `pH 7.4`).
- **Suggested Experiments**:
  1. Select **`[lib] Human Hemoglobin`** in the dropdown, synthesize, and run **CD (strong $\alpha$-helix 208/222 nm dual negative peaks)**, **DLS (monodisperse folded monomer)**, and **DSF (apparent $T_m$)**;
  2. Try replacing `"Fe"` with `"Os"` or `"Ir"` in `HemeB_FeCluster` and compare `tblite(GFN2-xTB)` $O\text{-}H$ bond-order polarization!

---

## 4. `lib/photosystem.py` — Photosystem II (PSII OEC) & Photosystem I (PSI PsaC)

### 1. Photosystem II Oxygen-Evolving Complex (`PhotosystemII_OEC_Assembly`)
- **Real Structure Source**: Thermophilic cyanobacterium *Thermosynechococcus vulcanus* PSII high-resolution crystal structures (`PDB: 3WU2 / 4UB6`, UniProt `P0A444` PsbA/D1 & `P0A446` PsbC/CP43).
- **Components**:
  - `PSII_D1_CoreDomain`: Retains the lumenal radical relay `TyrZ` and direct $\text{Mn}_4\text{CaO}_5$ ligands (Asp170, Glu189, His332, Glu333, His337, Asp342, Ala344), with hydrophobic transmembrane helices removed for aqueous solubility;
  - `PSII_CP43_ELoopDomain`: Retains the CP43 E-loop bridging ligand `Glu354` and proton/oxygen channel stabilizer `Arg357`;
  - `Mn4CaO5_OEC_Cluster`: Natural $\text{Mn}_4\text{CaO}_5$ cubane oxo-bridged catalytic cluster paired with `ThylakoidLumenBuffer` (`pH 6.5`).

### 2. Photosystem I Iron-Sulfur Reaction Center (`PhotosystemI_PsaC_Assembly`)
- **Real Structure Source**: Cyanobacterial PSI stromal `PsaC` subunit full-length 80 aa sequence (`PDB: 1JB0`, UniProt `Q8DGB4`).
- **Components**:
  - `PSI_PsaC_Domain`: Carries two conserved `CXXCXXCXXXCP` iron-sulfur cluster binding motifs;
  - `PSI_FA_Fe4S4_Cluster` & `PSI_FB_Fe4S4_Cluster`: Dual terminal `[4Fe-4S]` cubane electron-transfer centers.

### 3. Engineering Example (Upgrading Natural PSII to an Unnatural Superconducting OEC)
Subclass the scaffolds from `lib/photosystem.py` directly in the editor or a `usr/` file and swap only the metal core for rapid controlled experiments (see [02_coding_guide.md](02_coding_guide.md), Section 4).
