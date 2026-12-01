# ProteinLab · 蛋白质与超分子工程不可逆物理仿真引擎

**ProteinLab** 是一套纯本地运行的蛋白质与超分子工程不可逆物理仿真引擎与 **PyQt5** 桌面科研工作台。引擎专为探索**非天然重元素螯合蛋白**（含 `Os` / `Ir` / `W` 超导过渡金属簇与 `Gd` / `Lu` / `Th` / `U` 镧系/锕系重核簇）及极端条件下的多物理场压力测试而构建，彻底解耦物理仿真内核与桌面交互界面。

---

## 核心特性

1. **纯本地多尺度开源物理内核（拒绝仅支持 20 种天然氨基酸的封闭力场）**
   - **`ASE` + `Biopython`**：利用 `ase.Atoms` 全元素周期表支持与 `ProteinAnalysis` 理化分析，自由组装多肽骨架、硫代/钙化修饰位点与重金属/锕系多核簇（如第一级平面钳 + 第二级垂直 $C_3$ 三爪卡盘嵌套构型）。
   - **`tblite` (GFN2-xTB) + `SciPy`**：在外加吉赫兹/太赫兹方波电场下执行半经验量子化学计算与相对论 Stark 极化代理，推演水分子 $O\text{-}H$ 键级削弱、断键动力学以及单线态氧自由基（$O^\bullet$）对肽链的氧化损毁。
   - **`QuTiP` (`mesolve`)**：求解断键后双质子中间态的含时 Lindblad 量子主方程（空间波包挤压展宽 $\Delta x$、三重态 $S=1$ 自旋阻挫延缓过早成键、太赫兹锁相延迟 $\Delta t$），并结合重元素电子屏蔽效应计算 Gamow 量子隧穿概率。
2. **声明式编程接口与 AST 静态白名单沙盒（防作弊）**
   - 用户通过继承 `PeptideDomain`、`MetalCluster`、`PulseProtocol`、`BufferConditions`、`SupramolecularAssembly` 声明分子拓扑与实验参数。
   - `core/sandbox_parser.py` 仅使用 Python 标准库 `ast` 静态解析，严禁 `exec`/`eval`、任意函数定义、非法 `import`，并严格拦截对 `is_aggregated`、`is_oxidized`、`is_carbonized`、`rmsd`、`delta_g`、`gt_success` 等底层物理状态属性的覆盖。
3. **推理期暂停（Pause-on-Thought）与不可逆吸收失败态（No Rollback）**
   - 编辑代码或思考期间，物理时钟完全冻结；仅在点击 **[解析并投料合成]**、**[推进物理时间 (+10 fs / +10 ns)]** 或执行仪器测定时推进演化。
   - 存在三大不可逆吸收失败态：**聚集沉淀 (`is_aggregated`)**、**自由基氧化解体 (`is_oxidized`)** 与 **511 keV 辐射碳化崩解 (`is_carbonized`)**；一旦触发无法撤回，只能消耗新批次预算重新合成。
4. **潜变量真值隔离与高保真模拟仪器 API**
   - 提供 **DLS（动态光散射）**、**CD（圆二色谱）**、**DSF（热变性熔解，破坏性销毁样品管）**、**催化动力学（过激负载可致失活）**、**GC-MS（$O_2/H_2$ 与 $^2\text{H}$ 氘同位素异常）**、**HPGe 伽马能谱仪（$511\text{ keV}$ 峰与热功率盈余）**。
   - 所有仪器接口仅接收 `aliquot_id` 并返回带真实物理响应与高斯/泊松噪声的曲线，绝不泄露底层 `GT_SUCCESS` 真值（仅在界面 Debug 透视开关手动打开时可见）。
5. **支持本地 `usr/` 自定义设计扫描**
   - 用户可在 git 忽略的 `usr/` 目录存放自定义 Python `class` 文件（或通过界面 **[保存到 usr/]** 写入），当界面勾选“允许扫描 `usr/` 自定义类”时，引擎自动通过 AST 沙盒安全加载并展示在场景下拉框中。

---

## 目录结构

```text
ProteinLab/
├── README.md                   # 中文项目说明文档
├── requirements.txt            # 依赖清单与降级说明
├── main.py                     # PyQt5 桌面工作台启动入口
├── core/
│   ├── __init__.py
│   ├── schema.py               # 多肽区段、重金属/锕系簇与脉冲协议声明式基类
│   ├── sandbox_parser.py       # AST 安全沙盒解析器（静态白名单 + 防作弊拦截）
│   ├── physics_engine.py       # ASE + Biopython + tblite/SciPy + QuTiP 核心推演引擎
│   ├── instruments.py          # 6 类理化与核物理模拟仪器 API（含破坏性检测与噪声）
│   ├── molecules/              # 分模块分子子包（spec/parser/registry/similarity，支持 3D 多原子分子与括号化学式）
│   ├── lab_ops/                # 分模块实验操作子包（chamber/radiation/molecule_ops/environment/instrument_ops/operations）
│   └── usr_loader.py           # git-ignored usr/ 目录安全扫描与保存工具
├── gui/
│   ├── __init__.py
│   ├── main_window.py          # PyQt5 三栏式 Dark 科研主窗口
│   ├── code_editor.py          # 左栏：场景/usr 切换 + Python 语法高亮代码编辑器
│   ├── viewport_3d.py          # 中栏：matplotlib 3D 构象、金属簇嵌套与损毁态可视化 + Debug 指示灯
│   └── instrument_panel.py     # 右栏：样品管库存、6 类仪器按钮、实时读数图表与结构化日志
├── scenarios/
│   ├── __init__.py
│   ├── scenario_hydrolysis.py  # 关卡一：吉赫兹电脉冲辅助电氧水解与仿生放氧催化剂
│   └── scenario_pp_fusion.py   # 关卡二：太赫兹锁相双级镊诱导飞米级 p-p 聚变压力测试
├── lib/                        # 系统预设真实生化与蛋白结构库（支持 GUI 直选与沙盒安全 import）
│   ├── __init__.py
│   ├── amino_acids.py          # 20 种天然氨基酸理化数据库与序列构建常量
│   ├── peptides.py             # 经典真实多肽模体（GCN4 / Zif268 锌指 / EF-Hand / 红氧还蛋白）
│   ├── hemoglobin.py           # 人类血红蛋白 HbA (alpha/beta 全长序列 + 双 Heme-b FeN4)
│   └── photosystem.py          # 光系统 II 放氧复合物 (D1/CP43 + Mn4CaO5) 与光系统 I (PsaC + 2x[4Fe-4S])
├── doc/                        # 中文教程与参考文档
│   ├── 01_biochemistry_fundamentals.md  # 基本生化与金属蛋白常识
│   ├── 02_coding_guide.md               # 声明式 Python 建模与 AST 沙盒编程指南
│   ├── 03_instruments_and_diagnostics.md # 模拟仪器判读与盲测调试手册
│   └── 04_preset_library_reference.md   # lib/ 预设生物分子库参考手册
├── testbed/                    # Testbed 验收子系统（基于 core.lab_ops，含锁闭执行、并行激励、模糊/全匹配判定、可视化编辑器）
│   ├── __init__.py
│   ├── molecules.py            # 兼容转发至 core.molecules
│   ├── runtime.py              # 执行器 (继承 core.lab_ops)、判定器 (True/False) 与引擎 PASS/FAIL 信号回传
│   ├── loader.py               # 扫描 testbed/presets/ 与 usr/testbed/ 普通 Python 测试床
│   ├── visual_editor.py        # PyQt5 拖框可视化 Testbed 编辑器（实时生成 Python 代码）
│   └── presets/                # 内置预设 Testbed（电氧水解耐久、双场辐照耐受、p-p 聚变验收）
├── task/                       # Task 多周期任务子系统（物料约束、初始环境、多周期 Testbed 编排、状态继承与回归、可视化编辑器）
│   ├── __init__.py
│   ├── runtime.py              # MaterialConstraints、TaskSession、多周期结果收集与环境快照/回归
│   ├── loader.py               # 扫描 task/presets/ 与 usr/task/ 普通 Python 任务
│   ├── visual_editor.py        # PyQt5 拖框可视化 Task 编辑器（实时生成 Task Python 代码）
│   └── presets/                # 内置预设多周期任务（绿色放氧催化剂验收、太赫兹双级镊 p-p 聚变极限挑战）
├── net_api/                    # 多线程网络 API 子系统（UDP '我在这里'、TCP、WebSocket、JSON/Plain、编码文件工具、特权/用户黑名单）
│   ├── __init__.py
│   ├── protocol.py             # JSON 与 Plain 双形态请求解析与响应格式化
│   ├── security.py             # 特权模式 (无检查) vs 用户模式 (Python 黑名单，支持 Task 指定)
│   ├── file_tools.py           # usr/tmp/ 读写改查插 + lib/doc/task/testbed 只读检索
│   ├── controller.py           # 线程安全 RLock 控制器（GUI 全功能 + 引擎暂停/继续）
│   ├── udp_beacon.py           # UDP '我在这里' 发现广播与无连接 API
│   ├── tcp_server.py           # 多线程 TCP 服务器
│   ├── ws_server.py            # 多线程 RFC 6455 WebSocket 服务器
│   ├── server.py               # NetAPIServerManager 统一启停
│   └── black_list/             # 用户模式 Python 黑名单预设（也支持 usr/net_api/black_list/）
├── webui/                      # Headless 交互式三栏 WebUI（与 PyQt5 主界面功能对等）
│   ├── __init__.py
│   ├── headless_runner.py      # 无头仿真运行器（集成 NetAPI + 状态快照 + 上帝视角数据）
│   ├── server.py               # HTTP 交互式 WebUI 服务器（默认 8112 端口）
│   └── static/index.html       # 暗色科研风 3 栏交互前端（3D 旋转投影 + 任务/Testbed/仪器/自由操控）
├── monitor/                    # 上帝视角监控 WebUI（全知潜变量透视与引擎暂停/继续/模式切换）
│   ├── __init__.py
│   ├── server.py               # HTTP 上帝视角监控服务器（默认 8113 端口）
│   └── static/index.html       # 全样品管真值矩阵与 NetAPI 遥测面板
├── localization/               # 中英双语本地化子包（全 UI 实时同步切换）
│   ├── __init__.py
│   ├── zh_CN.py                # 简体中文字段表
│   ├── en_US.py                # 英文字段表
│   └── manager.py              # 线程安全 LocalizationManager 同步中枢
├── tests/
│   ├── test_engine_and_gui.py  # 核心引擎、AST 沙盒、仪器、lib 预设与 PyQt5 端到端测试
│   ├── test_testbed.py         # Testbed 锁闭、并行执行、模糊/精确判定、可视化编辑器与一键测试验收集
│   ├── test_task_and_core_ops.py # 统一 core.lab_ops、Task 物料约束/多周期/环境继承与回归/可视化编辑器验收集
│   └── test_net_api.py         # 网络 API（UDP/TCP/WS、JSON/Plain、并发锁、编码文件工具、暂停继续、特权/黑名单）验收集
└── usr/                        # 用户自定义设计类、usr/testbed/、usr/task/、usr/tmp/、usr/net_api/black_list/（被 .gitignore 忽略）
```

---

## 快速启动

```bash
# 1. 激活虚拟环境
source /Users/xianzhizeng/venv/protein_lab/bin/activate

# 2. 安装/补全依赖
pip install -r requirements.txt

# 3. 启动 PyQt5 桌面工作台（内置 NetAPI 8222/8223/8224）
python main.py

# 3b. 无头模式启动（提供交互式 WebUI :8112 + 上帝视角监控 :8113 + NetAPI 8222/8223/8224）
python main.py --headless

# 4. 运行核心物理引擎与 GUI 自动化验证测试
python tests/test_engine_and_gui.py
```

---

## 交互实验建议

- **关卡一（电氧水解催化剂）**：
  1. 直接点击 **[解析并投料合成]**，使用 **DLS**、**CD**、**催化动力学**、**GC-MS** 检验单分散折叠与 $O_2/H_2$ 析出；
  2. 尝试点击 **[运行 DSF 熔解曲线 (销毁样品!)]** 观察表观 $T_m$ 及样品管永久变为 `RUINED`；
  3. 将肽链序列改为强疏水序列（如 `"LLLLVVVVIIIIFFFFAAAA"`）或关闭 `oxygen_exhaust_channel`，重新合成并推进 `+10 ns`，观察不可逆团聚沉淀（DLS 跳升至 1500–4000 nm）或氧化解体。
- **关卡二（太赫兹锁相双级镊飞米级 $p\text{-}p$ 聚变）**：
  1. 切换至关卡二，点击合成并多次推进 `+10 fs` / `+10 ns`，运行 **GC-MS** 与 **伽马能谱仪 (511 keV)** 观测 $^2\text{H}$ 丰度异常与 $511\text{ keV}$ 特征峰；
  2. 将 `self_repair_rate` 降至 `0.05` 或移除 `calcification_sites`，推进时间观察 $511\text{ keV}$ 伽马辐射诱导的**不可逆辐射碳化崩解**（3D 视口变黑解体）；
  3. 打开中间顶部的 **Debug 真值透视** 开关，实时对比物理潜变量与仪器盲测读数。
