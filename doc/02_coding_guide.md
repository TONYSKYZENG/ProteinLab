# 02 · ProteinLab 声明式编程与建模指南（Coding Guide）

在 ProteinLab 中，你不需要手动编写繁琐的底层力场循环——只需像写普通 Python 面向对象代码一样，通过**声明式 `class`** 描述多肽结构域、金属/锕系簇、三维初始位姿、脉冲协议与缓冲液条件，引擎会通过 **AST 静态白名单沙盒**解析你的设计，并交由 `ASE` + `Biopython` + `tblite` + `QuTiP` 自主推演物理成败。

---

## 一、最小可运行模板（Quick Start）

一份合法的 ProteinLab 设计代码必须包含至少一个继承自 `SupramolecularAssembly` 的总装类：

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
    scenario_id = "hydrolysis"  # "hydrolysis" 或 "pp_fusion"
    domains = [MyCatalyticHelix]
    clusters = [MyMetalCore]
    pulse_protocol = MyPulse
    buffer = MyBuffer
```

> **提示：** 除了继承定义多个 `class` 外，你也可以在 `SupramolecularAssembly` 的列表中直接用关键字参数实例化，例如 `domains = [PeptideDomain(name="D1", sequence="...", position=(0, 5, 0))]`。注意**必须使用关键字参数**（不可传位置参数）。

---

## 二、五大基类全字段参考手册

### 1. `PeptideDomain`（多肽结构域）
| 字段名 | 类型 | 默认值 / 范围 | 说明与工程建议 |
| :--- | :--- | :--- | :--- |
| `name` | `str` | 类名 | 结构域显示名称 |
| `sequence` | `str` | 8–300 aa | 标准 20 种氨基酸单字母序列（允许用 `+` 拼接或 `*` 重复字符串常量） |
| `position` | `(x, y, z)` | `(0, 0, 0)` | 质心初始三维坐标（单位：Å） |
| `euler_angles` | `(rx, ry, rz)` | `(0, 0, 0)` | 空间姿态欧拉角（单位：度，按 `xyz` 顺序旋转） |
| `thio_sites` | `list[int]` | `[]` | **1-based** 硫代修饰残基位点（增强金属配位与自由基/抗辐照淬灭） |
| `calcification_sites` | `list[int]` | `[]` | **1-based** 钙化/矿化加固位点（大幅提升 $T_m$ 与抗 511 keV 辐射屏蔽） |
| `oxygen_exhaust_channel` | `dict` | `{}` | 氧自由基排杂通道：`enabled` (`bool`)、`pore_radius_angstrom` (推荐 `1.8~2.5`)、`conductance` (`0.0~1.0`)、`hydrophobic_lining` (`bool`)、`direction` (单位方向向量) |
| `secondary_structure_hint` | `str` | `"auto"` | `"auto"` / `"helix"` / `"sheet"` / `"loop"` |
| `role` | `str` | `"scaffold"` | `"scaffold"` / `"catalytic_pocket"` / `"stage1_planar_clamp"` / `"stage2_c3_chuck"` / `"shield_shell"` |

### 2. `MetalCluster`（全元素重金属/锕系簇）
| 字段名 | 类型 | 默认值 / 范围 | 说明与工程建议 |
| :--- | :--- | :--- | :--- |
| `name` | `str` | 类名 | 金属簇名称 |
| `elements` | `list[str]` | 元素列表 | 支持**元素周期表全部元素**，如 `["Os", "Ir", "W"]`、`["Th", "Lu", "Gd"]`、`["Mn", "Mn", "Mn", "Mn", "Ca", "O", "O", "O", "O", "O"]` |
| `formula` | `str` | `""` | 可替代 `elements` 直接写化学式，如 `"Os2IrW"` 或 `"Mn4CaO5"` |
| `coordination_radius` | `float` | `2.4` (`0.8~12.0` Å) | 簇几何配位半径，推荐 `2.0~3.2` Å |
| `position` | `(x, y, z)` | `(0, 0, 0)` | 金属簇中心坐标（Å） |
| `euler_angles` | `(rx, ry, rz)` | `(0, 0, 0)` | 空间旋转欧拉角（度） |
| `geometry` | `str` | `"planar_clamp"` | `"planar_clamp"`、`"c3_tripod"`、`"cubane"`、`"tetrahedral"`、`"octahedral"`、`"linear"` |
| `stage` | `int` | `1` (`0, 1, 2`) | `1` = 第一级平面钳/主催化簇；`2` = 第二级垂直 $C_3$ 三爪卡盘；`0` = 辅助簇 |
| `oxidation_state` | `float` | `2.0` | 表观氧化态（`-4.0 ~ +10.0`） |

### 3. `PulseProtocol`（电脉冲与原位自修复协议）
| 字段名 | 类型 | 默认值 / 范围 | 说明与工程建议 |
| :--- | :--- | :--- | :--- |
| `waveform` | `str` | `"square"` | `"square"` / `"biphasic_square"` / `"chirped_square"` |
| `frequency_ghz` | `float` | `10.0` | 方波频率（GHz），关卡一推荐 `10~50 GHz` |
| `frequency_thz` | `float \| None` | `None` | 便捷太赫兹单位（若填写则自动换算为 `×1000 GHz`），关卡二推荐 `2.5~5.2 THz` |
| `electric_field_v_per_angstrom` | `float` | `0.45` (`0~10` V/Å) | 局域电场强度；过低无法断键，过高会加速 $O^\bullet$ 产生 |
| `duty_cycle` | `float` | `0.5` (`0.05~0.95`) | 方波占空比 |
| `stage_phase_delay_fs` | `float` | `0.0` (`0~5000` fs) | 两级分子镊相位延迟 $\Delta t$；关卡二锁相窗口约 `18~36 fs`（随 $1/\sqrt{E}$ 微微漂移） |
| `spin_frustration_bias_t` | `float` | `0.0` (`0~50` T) | 磁/自旋阻挫偏置，关卡二推荐 `≥ 6.0 T` 以维持 $S=1$ 三重态 |
| `self_repair_rate` | `float` | `0.0` (`0~2.0`) | 原位自修复补位速率，关卡二抗 511 keV 辐射碳化需与 `calcification_sites` 协同（推荐 `0.7~1.2`） |

### 4. `BufferConditions`（缓冲液热力学条件）
- `temperature_c`（推荐 `15~37 °C`，接近或超过蛋白 $T_m$ 会立即热聚集）
- `ph`（推荐 `5.5~8.5`，极端酸碱 `< 4.2` 或 `> 10.2` 触发变性沉淀）
- `pressure_atm`（`1.0 ~ 150.0 atm` 内较安全，`> 180 atm` 触发高压变性）
- `ionic_strength_m`（离子强度，默认 `0.15 M`）
- `substrate_type`（`"H2O"` 或 `"D2O"`）

---

## 三、三维空间坐标布局与防碰撞技巧

在 ProteinLab 中，`ASE` 会根据你声明的 `position` 和 `euler_angles` 生成真实的 3D 骨架原子坐标，并计算所有跨结构域、跨金属簇的真实成对欧氏距离：

1. **默认螺旋朝向**：当 `euler_angles = (0, 0, 0)` 时，$\alpha$-螺旋沿 **Z 轴**延伸（长度为 $1.5 \times N_{\text{res}}\text{ Å}$，直径约 $4.6\text{ Å}$）。若设置 `euler_angles = (0, 90, 0)`，螺旋则沿 **X 轴**水平展开。
2. **避免骨架穿插碰撞（Steric Clash）**：
   - 两条平行 $\alpha$-螺旋的中心轴间距建议 **$\ge 6.5\text{ Å}$**（彼此表面净距 $\ge 2.0\text{ Å}$）；
   - 严禁让两条正交螺旋在同一高度交叉穿过（例如一条沿 X 轴在 $y=6$，另一条沿 Y 轴在 $x=6$ 且 $z$ 相同，必然在 $(6, 6, z)$ 发生严重碰撞导致 `is_aggregated = True`！）。
   - 多肽骨架距离金属簇原子的最佳螯合配位窗为 **$2.0 \sim 5.5\text{ Å}$**（小于 $1.55\text{ Å}$ 视为硬核碰撞，大于 $6.5\text{ Å}$ 则失去有效螯合接触）。
3. **双级分子镊嵌套几何（关卡二）**：
   - 将 `stage = 1` 的 `planar_clamp` 放在 `(0, 0, 0)`，`euler_angles = (0, 0, 0)`（位于 XY 平面）；
   - 将 `stage = 2` 的 `c3_tripod` 放在 `(0, 0, 3.5)`（轴向间距约 `2.5 ~ 5.0 Å`），与第一级同轴嵌套。

---

## 四、直接复用 `lib/` 预设与在 `usr/` 中管理个人设计

### 1. 在编辑器代码中直接 `from lib.<module> import ...`
AST 沙盒已白名单开放对 `lib/` 系统预设库的**静态安全导入**（无需执行任何任意代码！）。你可以直接继承、组合或改造真实蛋白，例如将天然光系统 II 的 D1 骨架改造为 `Os/Ir/W` 超导金属簇：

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

### 2. 在 `usr/` 目录保存个人实验设计
- `usr/` 目录已被 `.gitignore` 忽略，专门用于存放你的私有实验脚本。
- 你可以直接点击工作台左栏的 **[保存到 usr/]** 按钮，或在终端将 `.py` 文件放入 `usr/` 后点击 **[刷新 usr/]**。
- 勾选左栏 **“允许扫描 `usr/` 自定义类”** 后，所有通过 AST 沙盒验证的设计会自动出现在顶部场景/模板下拉框中。

---

## 五、AST 安全沙盒规则与常见报错排查

为防止任何作弊或注入恶意代码，`core/sandbox_parser.py` 强制执行以下规则：

| 违规行为 | 沙盒报错类型 | 正确写法 |
| :--- | :--- | :--- |
| 试图在类里写 `gt_success = True`、`is_aggregated = False`、`rmsd = 0.5`、`delta_g = -20` | `SandboxSecurityError` | 删除受保护物理潜变量，所有状态均由物理引擎自主推演 |
| 写 `import os`、`import numpy`、`def calc(): ...`、`for`/`while` 循环 | `SandboxSecurityError` | 仅允许 `from core.schema import ...` 和 `from lib.<preset> import ...` 以及纯声明式类属性 |
| `thio_sites = [99]` 超出序列长度，或序列出现非标准字符如 `'X'`/`'B'` | `SandboxValidationError` | 位点使用 **1-based** 索引且 $\le$ 序列长度；序列仅限 20 种标准氨基酸字母 |
| `elements = ["Vibranium"]` | `SandboxValidationError` | 仅限 IUPAC 元素周期表真实元素符号（如 `Fe`, `Mn`, `Ca`, `Os`, `Ir`, `W`, `Gd`, `Lu`, `Th`, `U`） |
