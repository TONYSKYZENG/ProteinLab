# 02 · ProteinLab Declarative Programming & Modeling Guide

In ProteinLab, you do not need to write tedious low-level force-field loops—simply write declarative Python `class` definitions describing peptide domains, metal/actinide clusters, initial 3D poses, pulse protocols, and buffer conditions. The engine parses your design through an **AST static whitelist sandbox** and delegates physical evaluation to `ASE` + `Biopython` + `tblite` + `QuTiP`.

---

## 1. Minimal Runnable Template (Quick Start)

A valid ProteinLab design must contain at least one assembly class inheriting from `SupramolecularAssembly`:

```python
from core.schema import (
    BufferConditions,
    MetalCluster,
    PeptideDomain,
    PulseProtocol,
    SupramolecularAssembly,
)


class MyCatalyticHelix(PeptideDomain):
    name = "MyCatalyticHelix"
    sequence = "MDEELKKHCAKDLHEELKKHCEKDLKKAA"
    position = (0.0, 5.2, 0.0)
    euler_angles = (0.0, 90.0, 0.0)
    thio_sites = [9, 21]
    calcification_sites = [4, 15, 26]
    oxygen_exhaust_channel = {
        "enabled": True,
        "pore_radius_angstrom": 2.1,
        "conductance": 0.85,
        "hydrophobic_lining": True,
        "direction": (0.0, 1.0, 0.4),
    }
    secondary_structure_hint = "helix"
    role = "catalytic_pocket"


class MyMetalCore(MetalCluster):
    name = "OsIrW_Core"
    elements = ["Os", "Ir", "W", "Mn"]
    coordination_radius = 2.35
    position = (0.0, 0.0, 0.0)
    euler_angles = (0.0, 0.0, 0.0)
    geometry = "cubane"
    stage = 1
    oxidation_state = 3.5


class MyPulse(PulseProtocol):
    waveform = "square"
    frequency_ghz = 24.0
    electric_field_v_per_angstrom = 0.85
    duty_cycle = 0.55
    self_repair_rate = 0.35


class MyBuffer(BufferConditions):
    temperature_c = 25.0
    ph = 7.4
    pressure_atm = 1.0
    ionic_strength_m = 0.15
    substrate_type = "H2O"


class MyFirstAssembly(SupramolecularAssembly):
    name = "MyFirstCatalyst_v1"
    scenario_id = "hydrolysis"  # "hydrolysis" or "pp_fusion"
    domains = [MyCatalyticHelix]
    clusters = [MyMetalCore]
    pulse_protocol = MyPulse
    buffer = MyBuffer
```

> **Tip:** Besides defining subclasses, you can also instantiate base classes directly with keyword arguments inside `SupramolecularAssembly` lists, e.g. `domains = [PeptideDomain(name="D1", sequence="...", position=(0, 5, 0))]`. Note that **keyword arguments are required** (positional arguments are disallowed).

---

## 2. Field Reference for the Five Base Classes

### 1. `PeptideDomain`
| Field | Type | Default / Range | Description & Engineering Notes |
| :--- | :--- | :--- | :--- |
| `name` | `str` | Class name | Domain display name |
| `sequence` | `str` | 8–300 aa | Standard 20-letter amino acid sequence (`+` concatenation and `*` repetition of constants allowed) |
| `position` | `(x, y, z)` | `(0, 0, 0)` | Initial center-of-mass 3D coordinates (Å) |
| `euler_angles` | `(rx, ry, rz)` | `(0, 0, 0)` | Spatial orientation Euler angles (degrees, `xyz` rotation order) |
| `thio_sites` | `list[int]` | `[]` | **1-based** thio-modified residue indices (enhances metal coordination and radical/radiation quenching) |
| `calcification_sites` | `list[int]` | `[]` | **1-based** calcification/mineralization reinforcement sites (raises $T_m$ and 511 keV radiation shielding) |
| `oxygen_exhaust_channel` | `dict` | `{}` | Oxygen radical exhaust channel: `enabled` (`bool`), `pore_radius_angstrom` (`1.8~2.5` recommended), `conductance` (`0.0~1.0`), `hydrophobic_lining` (`bool`), `direction` (unit vector) |
| `secondary_structure_hint` | `str` | `"auto"` | `"auto"` / `"helix"` / `"sheet"` / `"loop"` |
| `role` | `str` | `"scaffold"` | `"scaffold"` / `"catalytic_pocket"` / `"stage1_planar_clamp"` / `"stage2_c3_chuck"` / `"shield_shell"` |

### 2. `MetalCluster` (All-Element Heavy Metal / Actinide Cluster)
| Field | Type | Default / Range | Description & Engineering Notes |
| :--- | :--- | :--- | :--- |
| `name` | `str` | Class name | Cluster name |
| `elements` | `list[str]` | Element list | Supports **all periodic table elements**, e.g., `["Os", "Ir", "W"]`, `["Th", "Lu", "Gd"]`, `["Mn", "Mn", "Mn", "Mn", "Ca", "O", "O", "O", "O", "O"]` |
| `formula` | `str` | `""` | Optional chemical formula alternative to `elements`, e.g., `"Os2IrW"` or `"Mn4CaO5"` |
| `coordination_radius` | `float` | `2.4` (`0.8~12.0` Å) | Cluster coordination radius (`2.0~3.2` Å recommended) |
| `position` | `(x, y, z)` | `(0, 0, 0)` | Cluster center coordinates (Å) |
| `euler_angles` | `(rx, ry, rz)` | `(0, 0, 0)` | Spatial rotation Euler angles (degrees) |
| `geometry` | `str` | `"planar_clamp"` | `"planar_clamp"`, `"c3_tripod"`, `"cubane"`, `"tetrahedral"`, `"octahedral"`, `"linear"` |
| `stage` | `int` | `1` (`0, 1, 2`) | `1` = Stage-1 planar clamp / primary catalytic cluster; `2` = Stage-2 vertical $C_3$ three-jaw chuck; `0` = auxiliary cluster |
| `oxidation_state` | `float` | `2.0` | Apparent oxidation state (`-4.0 ~ +10.0`) |

### 3. `PulseProtocol` (Electric Pulse & In-Situ Self-Repair Protocol)
| Field | Type | Default / Range | Description & Engineering Notes |
| :--- | :--- | :--- | :--- |
| `waveform` | `str` | `"square"` | `"square"` / `"biphasic_square"` / `"chirped_square"` |
| `frequency_ghz` | `float` | `10.0` | Square-wave frequency (GHz); `10~50 GHz` recommended for Scenario 1 |
| `frequency_thz` | `float \| None` | `None` | Convenience THz unit (auto-converted via `×1000 GHz`); `2.5~5.2 THz` recommended for Scenario 2 |
| `electric_field_v_per_angstrom` | `float` | `0.45` (`0~10` V/Å) | Local electric field strength; too low fails to cleave bonds, too high accelerates $O^\bullet$ generation |
| `duty_cycle` | `float` | `0.5` (`0.05~0.95`) | Square-wave duty cycle |
| `stage_phase_delay_fs` | `float` | `0.0` (`0~5000` fs) | Dual-stage tweezer phase delay $\Delta t$; Scenario 2 lock-in window is ~`18~36 fs` (drifts slightly with $1/\sqrt{E}$) |
| `spin_frustration_bias_t` | `float` | `0.0` (`0~50` T) | Magnetic/spin-frustration bias; `≥ 6.0 T` recommended in Scenario 2 to preserve the $S=1$ triplet state |
| `self_repair_rate` | `float` | `0.0` (`0~2.0`) | In-situ self-repair rate; works with `calcification_sites` against 511 keV radiation carbonization (`0.7~1.2` recommended) |

### 4. `BufferConditions` (Buffer Thermodynamics)
- `temperature_c` (`15~37 °C` recommended; approaching or exceeding $T_m$ causes immediate thermal aggregation)
- `ph` (`5.5~8.5` recommended; extreme `< 4.2` or `> 10.2` triggers denaturation/precipitation)
- `pressure_atm` (`1.0 ~ 150.0 atm` safe; `> 180 atm` triggers high-pressure denaturation)
- `ionic_strength_m` (ionic strength, default `0.15 M`)
- `substrate_type` (`"H2O"` or `"D2O"`)

---

## 3. 3D Spatial Layout & Clash Avoidance

ProteinLab uses `ASE` to build real 3D backbone coordinates from your `position` and `euler_angles`, then checks all cross-domain and domain-cluster pairwise Euclidean distances:

1. **Default Helix Orientation**: At `euler_angles = (0, 0, 0)`, an $\alpha$-helix extends along the **Z axis** (length $1.5 \times N_{\text{res}}\text{ Å}$, diameter ~ $4.6\text{ Å}$). Setting `euler_angles = (0, 90, 0)` aligns the helix horizontally along the **X axis**.
2. **Avoiding Steric Clashes**:
   - Keep center-to-center spacing between parallel $\alpha$-helices **$\ge 6.5\text{ Å}$** (surface clearance $\ge 2.0\text{ Å}$);
   - Never cross two orthogonal helices at the same height (e.g., one along X at $y=6$ and another along Y at $x=6$ with the same $z$ will severely clash at $(6, 6, z)$, triggering `is_aggregated = True`).
   - Optimal chelation distance between a peptide backbone and metal cluster atoms is **$2.0 \sim 5.5\text{ Å}$** ($< 1.55\text{ Å}$ is treated as a hard-core clash; $> 6.5\text{ Å}$ loses effective chelation contact).
3. **Dual-Stage Nested Tweezer Geometry (Scenario 2)**:
   - Place the `stage = 1` `planar_clamp` at `(0, 0, 0)` with `euler_angles = (0, 0, 0)` (in the XY plane);
   - Place the `stage = 2` `c3_tripod` at `(0, 0, 3.5)` (axial spacing ~ `2.5 ~ 5.0 Å`), coaxially nested with Stage 1.

---

## 4. Reusing `lib/` Presets & Managing Custom Designs in `usr/`

### 1. Direct `from lib.<module> import ...` in Editor Code
The AST sandbox whitelists **safe static imports** from `lib/` (without executing arbitrary code). You can subclass, compose, or modify natural proteins—for instance, upgrading Photosystem II's D1 scaffold with an `Os/Ir/W` cluster:

```python
from core.schema import MetalCluster, SupramolecularAssembly
from lib.amino_acids import AMPHIPATHIC_HELIX_UNIT, HIS_CHELATION_TAG
from lib.photosystem import (
    PSII_CP43_ELoopDomain,
    PSII_D1_CoreDomain,
    PSII_KokCyclePulse,
    ThylakoidLumenBuffer,
)


class SuperconductingOEC_Cluster(MetalCluster):
    name = "OsIrW_Modified_OEC"
    elements = ["Os", "Ir", "W", "Ca"]
    coordination_radius = 2.45
    position = (0.0, 0.0, 0.0)
    geometry = "cubane"
    stage = 1


class Hybrid_PSII_OsIrW(SupramolecularAssembly):
    name = "Hybrid_PSII_OsIrW_Custom"
    scenario_id = "hydrolysis"
    domains = [PSII_D1_CoreDomain, PSII_CP43_ELoopDomain]
    clusters = [SuperconductingOEC_Cluster]
    pulse_protocol = PSII_KokCyclePulse
    buffer = ThylakoidLumenBuffer
```

### 2. Saving Personal Experiments in `usr/`
- `usr/` is `.gitignore`d and reserved for your private experimental scripts.
- Click **[Save to usr/]** in the left panel, or place `.py` files into `usr/` and click **[Refresh usr/]**.
- When **"Allow scanning `usr/` custom classes"** is checked, all designs that pass AST sandbox validation appear automatically in the top scenario/template dropdown.

---

## 5. AST Security Sandbox Rules & Troubleshooting

To prevent cheating or malicious code injection, `core/sandbox_parser.py` enforces:

| Violation | Sandbox Error Type | Correct Usage |
| :--- | :--- | :--- |
| Writing `gt_success = True`, `is_aggregated = False`, `rmsd = 0.5`, `delta_g = -20` | `SandboxSecurityError` | Remove protected physical latent variables; all states are computed by the physics engine |
| Writing `import os`, `import numpy`, `def calc(): ...`, `for`/`while` loops | `SandboxSecurityError` | Only `from core.schema import ...`, `from lib.<preset> import ...`, and pure declarative class attributes are allowed |
| `thio_sites = [99]` exceeding sequence length, or non-standard letters like `'X'`/`'B'` | `SandboxValidationError` | Use **1-based** indices $\le$ sequence length; use only the 20 standard amino acid letters |
| `elements = ["Vibranium"]` | `SandboxValidationError` | Use only real IUPAC periodic table element symbols (e.g. `Fe`, `Mn`, `Ca`, `Os`, `Ir`, `W`, `Gd`, `Lu`, `Th`, `U`) |
