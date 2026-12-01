# 04 · `lib/` 预设生物分子库参考手册（Preset Library Reference）

`lib/` 目录收录了 ProteinLab 内置的**真实天然氨基酸理化数据库、经典多肽结构模体与代表性天然金属蛋白**（均取材自 UniProt / PDB 真实晶体结构），既可以直接在 PyQt5 工作台左侧下拉框中一键加载运行，也可以在你的自定义代码中通过 `from lib.<module> import ...` 安全静态复用。

---

## 一、`lib/amino_acids.py` — 20 种天然氨基酸数据库与序列构建常量

- `AMINO_ACIDS`：包含全部 20 种标准氨基酸的三字母/单字母缩写、中英文名称、分子量（Da）、Kyte-Doolittle 疏水指数、侧链 $pK_a$、Chou-Fasman $\alpha$-螺旋/$\beta$-折叠倾向以及是否为金属螯合残基。
- **沙盒安全字符串常量**（可直接在设计代码中 `import` 并用 `+` / `*` 拼接序列）：
  - `METAL_CHELATING_AA = "CHDEM"`
  - `AMPHIPATHIC_HELIX_UNIT = "EELKKAL"`
  - `FLEXIBLE_GS_LINKER = "GGSGGS"`
  - `HIS_CHELATION_TAG = "HCAKDLH"`
  - `CALCIFICATION_MOTIF = "DDEDKAE"`

---

## 二、`lib/peptides.py` — 真实经典多肽基序与红氧还蛋白

| 预设类 / 常量 | 真实来源 (PDB / UniProt) | 长度 & 金属辅基 | 生化功能特点 |
| :--- | :--- | :--- | :--- |
| `GCN4LeucineZipper` | 酵母转录因子 GCN4-p1 (`PDB: 2ZTA`) | 33 aa | 经典两亲性卷曲螺旋（Coiled-Coil）二聚化骨架 |
| `Zif268ZincFingerDomain` + `ZincTetrahedralCluster` | 小鼠转录因子 Zif268 (`PDB: 1AAY`) | 27 aa + `Zn²⁺` | 经典 $\text{Cys}_2\text{His}_2$ 四面体锌指折叠模体 |
| `CalmodulinEFHandDomain` | 人类钙调蛋白 CALM1 (`UniProt: P0DP23`) | 41 aa + `Ca²⁺` | 经典螺旋-环-螺旋 EF-Hand 钙离子结合矿化模体 |
| `RubredoxinDomain` + `RubredoxinFeS4Cluster` | 超嗜热古菌 *Pyrococcus furiosus* (`PDB: 1BRF`) | 53 aa + `[Fe(S-Cys)₄]` | 耐超高温（$T_m > 90^\circ\text{C}$ 级）铁硫单电子传递蛋白 |
| `TRP_CAGE_TC5B_SEQUENCE` | 人工设计超快折叠微蛋白 TC5b (`PDB: 1L2Y`) | 20 aa | 仅需微秒级即可自发折叠的微型疏水色氨酸笼 |

可运行总装预设：`RubredoxinFeSAssembly`。

---

## 三、`lib/hemoglobin.py` — 人类成人血红蛋白（Hemoglobin HbA）

- **真实结构来源**：人类成人血红蛋白 $\alpha_1$ 链（`HBA1`, UniProt `P69905`, 141 aa）与 $\beta_1$ 链（`HBB`, UniProt `P68871`, 146 aa），参考晶体结构 `PDB: 1A3N / 2DN1`。
- **关键生化特征**：
  - `HemoglobinAlphaDomain`：完整成熟 141 aa 序列，包含远端 `His58 (E7)` 与近端 `His87 (F8)` 血红素轴向配体；
  - `HemoglobinBetaDomain`：完整成熟 146 aa 序列，包含远端 `His63 (E7)`、近端 `His92 (F8)` 与变构活性巯基 `Cys93`；
  - `HemeB_FeCluster` / `HemeB_FeClusterBeta`：平面四配位 `FeN4` 血红素-b（原卟啉 IX）活性中心，置于生理动脉血缓冲液（`37.0 °C`, `pH 7.4`）中。
- **推荐实验玩法**：
  1. 在界面下拉框选择 **`[lib] 人类血红蛋白`**，直接合成并运行 **CD（观察典型的强 $\alpha$-螺旋 208/222 nm 双负峰）**、**DLS（单分散折叠单体）**与 **DSF（测表观 $T_m$）**；
  2. 尝试将 `HemeB_FeCluster` 中的 `"Fe"` 替换为 `"Os"` 或 `"Ir"`，对比 `tblite(GFN2-xTB)` 对水分子 $O\text{-}H$ 键级的极化差异！

---

## 四、`lib/photosystem.py` — 光系统 II（PSII OEC）与光系统 I（PSI PsaC）

### 1. 光系统 II 放氧复合物（`PhotosystemII_OEC_Assembly`）
- **真实结构来源**：嗜热蓝藻 *Thermosynechococcus vulcanus* 光系统 II 高分辨率晶体结构（`PDB: 3WU2 / 4UB6`, UniProt `P0A444` PsbA/D1 与 `P0A446` PsbC/CP43）。
- **组件说明**：
  - `PSII_D1_CoreDomain`：保留 D1 腔面核心自由基中继 `TyrZ` 及 `Mn4CaO5` 直接配位残基（Asp170, Glu189, His332, Glu333, His337, Asp342, Ala344），并去除高度疏水跨膜区以实现水相可溶表达；
  - `PSII_CP43_ELoopDomain`：保留 CP43 腔面 E-loop 的桥联配体 `Glu354` 及质子/氧气通道稳定残基 `Arg357`；
  - `Mn4CaO5_OEC_Cluster`：天然 $\text{Mn}_4\text{CaO}_5$ 立方烷氧桥催化簇，搭配模拟类囊体腔微酸环境的 `ThylakoidLumenBuffer`（`pH 6.5`）。

### 2. 光系统 I 铁硫反应中心（`PhotosystemI_PsaC_Assembly`）
- **真实结构来源**：蓝藻光系统 I 基质侧 `PsaC` 亚基全长 80 aa 真实序列（`PDB: 1JB0`, UniProt `Q8DGB4`）。
- **组件说明**：
  - `PSI_PsaC_Domain`：携带两条高度保守的 `CXXCXXCXXXCP` 铁硫簇结合基序；
  - `PSI_FA_Fe4S4_Cluster` & `PSI_FB_Fe4S4_Cluster`：双末端 `[4Fe-4S]` 立方烷电子传递中心。

### 3. 改造示例（将天然 PSII 升级为非天然超导放氧催化剂）
可在左侧编辑器或 `usr/` 文件中直接继承 `lib/photosystem.py` 的骨架，只替换金属核心即可快速开展对照实验（详见 [02_coding_guide.md](02_coding_guide.md) 第四节）。
