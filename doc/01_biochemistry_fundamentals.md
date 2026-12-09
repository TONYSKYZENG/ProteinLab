# 01 · Biochemistry & Metalloprotein Fundamentals

This document is an introductory biochemistry guide for ProteinLab. It explains **amino acid physicochemical properties, protein folding thermodynamics, metal coordination chemistry, and classic natural metalloproteins (Hemoglobin / Photosystems)**, as well as how these real biochemical principles map directly onto ProteinLab's irreversible physics simulation engine.

---

## 1. Classification & Engineering Intuition for the 20 Natural Amino Acids

Proteins are polypeptide chains formed by dehydration condensation of 20 standard $\alpha$-amino acids via peptide bonds. To design proteins that fold stably, avoid aggregation, and perform catalysis, you first need to master the four core properties of amino acid side chains (R groups):

| Category | 1-Letter Codes | Typical Physicochemical Properties | Core Role in ProteinLab |
| :--- | :--- | :--- | :--- |
| **Hydrophobic Aliphatic** | `A, V, I, L, M` | Water-repelling (Kyte-Doolittle hydropathy `+1.8 ~ +4.5`), tends to bury inside the protein core | Provides folding driving force; **if overrepresented and surface-exposed (GRAVY > 0.35), it directly triggers irreversible aggregation/precipitation (`is_aggregated`)** |
| **Aromatic** | `F, W, Y` | Conjugated phenyl / indole / phenol rings; `Y` (Tyr) acts as a single-electron radical relay (e.g., $\text{Tyr}_Z$ in Photosystem II) | Stabilizes core packing, electron transfer relays, and $\pi$-$\pi$ interactions |
| **Positively Charged (Basic)** | `K, R, H` | `K/R` positively charged at physiological pH (strongly hydrophilic `-3.9 ~ -4.5`); `H` (His, $pK_a \approx 6.0$) is a classic metal ligand | Provides hydrophilic surface electrostatic repulsion to prevent precipitation; imidazole nitrogen of `H` is a premier ligand for Heme Fe, Zn, Mn, and Os/Ir |
| **Negatively Charged (Acidic)** | `D, E` | Negatively charged at physiological pH (strongly hydrophilic `-3.5`), side-chain carboxylate acts as a hard oxygen ligand | Forms salt bridges to stabilize folding and serves as a classic chelator for $\text{Ca}^{2+}$, $\text{Mn}^{3+/4+}$, and lanthanides/actinides (Gd/Lu/Th/U) |
| **Polar Uncharged** | `S, T, N, Q` | Readily forms hydrogen-bond networks, improving aqueous solubility | Stabilizes secondary-structure surfaces and water H-bond channels |
| **Sulfur-Containing Ligands** | `C, M` | `C` (Cys) thiol `-SH` is a soft-base sulfur ligand; `M` (Met) contains a thioether | `C` is the core anchor for iron-sulfur clusters (`[4Fe-4S]`), zinc fingers, and `Os/Ir/W` heavy-metal clusters, and helps quench oxygen radicals |
| **Special Conformational** | `G, P` | `G` (Gly) has no side chain and is highly flexible; `P` (Pro) has a rigid ring that often breaks $\alpha$-helices | Suitable for turns/loops; use cautiously in the middle of rigid $\alpha$-helices |

> **Golden Rule of Sequence Design (Amphipathicity):**
> Stable soluble $\alpha$-helices typically follow a heptad repeat or alternating hydrophilic/hydrophobic pattern—for example, placing hydrophobic residues (`L/A/V`) and charged hydrophilic residues (`E/D/K/R`) every 3–4 residues—keeping the chain's **mean GRAVY hydropathy between `-0.8` and `+0.25`** with a nonzero net charge for colloidal electrostatic repulsion.

---

## 2. Protein Structural Hierarchy & Folding Thermodynamics

1. **Primary Structure**: Linear amino acid sequence (N-terminus $\to$ C-terminus). ProteinLab's backend calls `Biopython`'s `ProteinAnalysis` directly to compute molecular weight, isoelectric point (pI), GRAVY hydropathy, net charge, and instability index.
2. **Secondary Structure**:
   - **$\alpha$-Helix**: 3.6 residues per turn, $1.5\text{ Å}$ axial rise per residue, helix radius ~ $2.3\text{ Å}$. `E, A, M, L, K` have the strongest helix propensity. Far-UV circular dichroism (CD) shows **dual negative peaks at 208 nm and 222 nm**.
   - **$\beta$-Sheet**: Extended pleated hydrogen-bonded sheets. `V, I, Y, F, W` have the strongest sheet propensity. CD shows a **single negative peak at 218 nm**.
   - **Random Coil / Loop**: Lacks periodic backbone hydrogen bonding. Oxidative disintegration or denaturation produces a **strong negative peak at 200 nm**.
3. **Folding Free Energy $\Delta G$ & Melting Temperature $T_m$**:
   - Only when the folded state has **$\Delta G < 0$** (more negative = more stable) and no severe steric clashes does the polypeptide converge to a stable monodisperse monomer.
   - **Melting Temperature $T_m$**: Temperature at which 50% of protein molecules thermally unfold. Adding **metal chelation**, **calcification/mineralization sites (`calcification_sites`)**, and **thio cross-linking sites (`thio_sites`)** significantly raises $T_m$ (e.g., from ~55 °C to 85+ °C).
4. **Irreversible Aggregation & Precipitation**:
   - When hydrophobic surface is overexposed, 3D initial placement causes backbone interpenetration clashes, buffer temperature approaches/exceeds $T_m$, or pH is extreme ($<4.2$ or $>10.2$), exposed hydrophobic patches stick together into micron-scale (1500–4000 nm) insoluble precipitates. In both real physics and ProteinLab, this is an **irreversible absorbing state**.

---

## 3. Metalloproteins & Hard-Soft Acid-Base (HSAB) Coordination

Over one-third of proteins in nature rely on metal cofactors for electron transfer, gas transport, or high-energy bond cleavage:

- **Hard Acids Prefer Hard Bases**: High-valence / small-radius metals ($\text{Ca}^{2+}$, $\text{Mn}^{3+/4+}$, and lanthanides/actinides `Gd` / `Lu` / `Th` / `U`) are preferentially chelated by negatively charged **oxygen ligands (`D` Asp, `E` Glu)**.
- **Soft Acids Prefer Soft Bases**: Low-valence / polarizable transition metals and heavy noble metals (`Fe-S`, `Zn`, `Os`, `Ir`, `W`, `Pt`) strongly prefer **sulfur ligands (`C` Cys, `M` Met, `thio_sites`)** and **borderline nitrogen ligands (`H` His)**.

### Two Classic Natural Blueprints (Built into `lib/`)
1. **Hemoglobin (HbA)**: Composed of $\alpha_2\beta_2$ subunits. Each subunit coordinates planar **Heme-b ($\text{Fe}$-protoporphyrin IX)** via the proximal histidine on the F-helix ($\alpha$-His87 / $\beta$-His92), while the distal histidine ($\alpha$-His58 / $\beta$-His63) stabilizes bound $O_2$ via hydrogen bonding and prevents rapid $\text{Fe}^{2+}$ autoxidation.
2. **Photosystem II Oxygen-Evolving Complex (PSII OEC)**: Earth's only biological engine capable of splitting water into $O_2$ at ambient temperature and pressure ($2\text{H}_2\text{O} \to \text{O}_2 + 4\text{H}^+ + 4e^-$). Its core is a distorted cubane-chair **$\text{Mn}_4\text{CaO}_5$** oxo-bridged cluster anchored by Asp/Glu/His residues from D1 (PsbA) and CP43 (PsbC), with dedicated proton/oxygen exhaust channels.

---

## 4. Bridging Conventional Catalysis to Extreme Stress Tests

Built on top of real biochemistry, ProteinLab extends into extreme supramolecular engineering via its all-element physics engine (`ASE` + `tblite` + `QuTiP`):

1. **Applied Square-Wave Electric Field & $O\text{-}H$ Cleavage (Scenario 1)**: Strong GHz/THz local electric fields combined with $d$-orbital back-donation polarization from heavy transition metals (`Os/Ir/W`) weaken the water $O\text{-}H$ bond order and exponentially lower the hydrolysis activation barrier.
2. **Singlet Oxygen Radical ($O^\bullet$) Oxidative Disintegration**: Isolated oxygen radicals generated during water splitting are highly destructive. Without a high-conductance hydrophobic **oxygen exhaust channel (`oxygen_exhaust_channel`)** to evacuate $O^\bullet$ promptly, radicals irreversibly cleave the peptide backbone (`is_oxidized = True`).
3. **THz Phase-Locked Dual-Stage Tweezer & Femtometer $p\text{-}p$ Tunneling (Scenario 2 Stress Test)**:
   - **Stage-1 Planar Clamp (`stage=1`, `Os/Ir/W`)** dissociates and pre-captures diprotons;
   - **Stage-2 Vertical $C_3$ Three-Jaw Chuck (`stage=2`, `Th/Lu/Gd`)** compresses axially within the THz phase-delay window $\Delta t$, using strong spin-orbit coupling and `spin_frustration_bias_t` to maintain triplet ($S=1$) spin frustration and delay premature $H_2$ bonding while lowering the Coulomb barrier via high-$Z$ electron screening;
   - **$511\text{ keV}$ positron-annihilation gamma rays** emitted by fusion are intensely ionizing and must be countered by **calcification armor (`calcification_sites`) + thio radical quenching (`thio_sites`) + in-situ self-repair (`self_repair_rate`)**, otherwise the protein backbone undergoes irreversible **radiation carbonization (`is_carbonized = True`)**.
