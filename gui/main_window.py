"""Main PyQt5 three-column scientific workbench window for ProteinLab."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import matplotlib
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from core.instruments import InstrumentOperationError, InstrumentSuite
from core.lab_ops import LabOperations, ReactionChamber
from core.physics_engine import (
    AliquotNotFoundError,
    BudgetExhaustedError,
    ProteinLockedInTestbedError,
    ProteinPhysicsEngine,
)
from core.sandbox_parser import (
    SandboxSecurityError,
    SandboxValidationError,
    parse_assembly_code,
)
from core.usr_loader import save_usr_design, scan_usr_designs
from gui.code_editor import DesignCodePanel
from gui.instrument_panel import InstrumentPanel
from gui.viewport_3d import Viewport3DPanel, format_sim_time
from lib import list_lib_presets
from localization import LANGUAGE_DISPLAY_NAMES, SUPPORTED_LANGUAGES, i18n
from scenarios import SCENARIO_HYDROLYSIS, SCENARIO_PP_FUSION
from task.loader import TaskEntry, scan_tasks
from task.runtime import (
    MaterialConstraintViolationError,
    TaskLifecycleError,
    TaskSession,
)
from testbed.loader import TestbedEntry, scan_testbeds
from testbed.runtime import TestbedExecutionError, TestbedRunResult, TestbedRunner

# Configure matplotlib fonts cleanly for macOS / Linux / Windows CJK + Greek symbols
matplotlib.rcParams["font.sans-serif"] = [
    "PingFang SC",
    "Heiti TC",
    "Arial Unicode MS",
    "Noto Sans CJK SC",
    "DejaVu Sans",
]
matplotlib.rcParams["axes.unicode_minus"] = False


DARK_SCIENTIFIC_QSS = """
QMainWindow, QWidget {
    background-color: #0b111b;
    color: #e2e8f0;
    font-family: "PingFang SC", "Helvetica Neue", "Arial", sans-serif;
    font-size: 12px;
}
QSplitter::handle {
    background-color: #1e293b;
    width: 3px;
}
QLabel#PanelHeader {
    color: #38bdf8;
    font-size: 14px;
    font-weight: bold;
    padding: 4px 2px;
    border-bottom: 1px solid #1e293b;
}
QLabel#ScenarioBrief {
    background-color: #111a28;
    color: #cbd5e1;
    border: 1px solid #1e293b;
    border-radius: 6px;
    padding: 6px 8px;
    font-size: 11px;
}
QLabel#ClockBadge {
    color: #38bdf8;
    font-weight: bold;
    font-size: 12px;
}
QLabel#BudgetBadge {
    color: #fbbf24;
    font-weight: bold;
    font-size: 12px;
}
QLabel#MutedHint {
    color: #94a3b8;
    font-size: 11px;
}
QLabel#DebugMetrics {
    color: #cbd5e1;
    font-family: "Menlo", monospace;
    font-size: 10.5px;
}
QFrame#StatusBarFrame, QFrame#ActionBar, QFrame#DebugFrame {
    background-color: #111a28;
    border: 1px solid #1e293b;
    border-radius: 7px;
}
QFrame#DebugFrame {
    background-color: #0f172a;
    border: 1px solid #334155;
}
QPlainTextEdit, QTextEdit {
    background-color: #0f172a;
    color: #e2e8f0;
    border: 1px solid #1e293b;
    border-radius: 6px;
    selection-background-color: #0284c7;
}
QComboBox, QDoubleSpinBox {
    background-color: #162032;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 5px;
    padding: 4px 8px;
}
QComboBox::drop-down {
    border: none;
}
QComboBox QAbstractItemView {
    background-color: #162032;
    color: #f1f5f9;
    selection-background-color: #0284c7;
}
QPushButton {
    background-color: #1e293b;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 7px 10px;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #273549;
    border-color: #475569;
}
QPushButton:pressed {
    background-color: #0f172a;
}
QPushButton#PrimaryButton {
    background-color: #0284c7;
    border-color: #38bdf8;
    color: #ffffff;
    font-size: 13px;
    padding: 9px 12px;
}
QPushButton#PrimaryButton:hover {
    background-color: #0369a1;
}
QPushButton#AccentButton {
    background-color: #0f766e;
    border-color: #2dd4bf;
    color: #f0fdfa;
}
QPushButton#AccentButton:hover {
    background-color: #115e59;
}
QPushButton#InstrumentButton {
    background-color: #1e293b;
    border-color: #38bdf8;
    color: #e0f2fe;
}
QPushButton#InstrumentButton:hover {
    background-color: #1e3a5f;
}
QPushButton#NuclearButton {
    background-color: #312e81;
    border-color: #818cf8;
    color: #eef2ff;
}
QPushButton#NuclearButton:hover {
    background-color: #3730a3;
}
QPushButton#DestructiveButton {
    background-color: #7c2d12;
    border-color: #fb923c;
    color: #ffedd5;
}
QPushButton#DestructiveButton:hover {
    background-color: #9a3412;
}
QPushButton#DangerButton {
    background-color: #450a0a;
    border-color: #ef4444;
    color: #fecaca;
}
QPushButton#DangerButton:hover {
    background-color: #7f1d1d;
}
QPushButton#OneClickTestButton {
    background-color: #7c3aed;
    border-color: #a78bfa;
    color: #ffffff;
    font-size: 12.5px;
    padding: 6px 14px;
}
QPushButton#OneClickTestButton:hover {
    background-color: #6d28d9;
}
QPushButton#SecondaryButton {
    padding: 4px 8px;
    font-weight: normal;
    font-size: 11px;
}
QPushButton:disabled {
    background-color: #111827;
    color: #475569;
    border-color: #1e293b;
}
QCheckBox {
    spacing: 6px;
    color: #cbd5e1;
}
QTabWidget::pane {
    border: 1px solid #1e293b;
    background-color: #111a28;
    border-radius: 6px;
}
QTabBar::tab {
    background-color: #0f172a;
    color: #94a3b8;
    border: 1px solid #1e293b;
    padding: 5px 10px;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
}
QTabBar::tab:selected {
    background-color: #1e293b;
    color: #38bdf8;
    font-weight: bold;
}
QStatusBar {
    background-color: #0f172a;
    color: #94a3b8;
    border-top: 1px solid #1e293b;
}
"""


class ProteinLabMainWindow(QMainWindow):
    """Main desktop application wiring DesignCodePanel, Viewport3DPanel, and InstrumentPanel."""

    _lang_sync_signal = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(i18n.t("app_title"))
        self.resize(1540, 880)
        self.setStyleSheet(DARK_SCIENTIFIC_QSS)

        self.engine = ProteinPhysicsEngine(max_batches=5)
        self.instruments = InstrumentSuite(self.engine)
        self.testbed_runner = TestbedRunner(self.engine)
        # Standalone free-mode chamber + LabOperations (replaced by TaskSession when a Task is loaded)
        self._free_chamber = ReactionChamber(engine=None, aliquot=None, temp_c=25.0, ph=7.4)
        self._free_ops = LabOperations(self._free_chamber, instruments=self.instruments)
        self._free_initial_snap = self._free_chamber.snapshot()

        self._testbed_entries: Dict[str, TestbedEntry] = {}
        self._task_entries: Dict[str, TaskEntry] = {}
        self.active_task_session: Optional[TaskSession] = None

        self._testbed_editor_dlg: Optional[object] = None
        self._task_editor_dlg: Optional[object] = None
        self._allow_usr_scan = True
        self.net_api_server = None

        self._build_layout()
        self._wire_signals()
        self._lang_sync_signal.connect(self._apply_language_change, Qt.QueuedConnection)
        i18n.subscribe(self._on_global_i18n_changed)
        self.engine.register_testbed_signal_callback(self._on_engine_testbed_signal)
        self._reload_templates(preserve_code=False)
        self._reload_testbeds()
        self._reload_tasks()
        self._sync_status_and_views()

        # Start Network API (WS 8190 / TCP 8191 / UDP Beacon 8192) unless disabled
        self._start_net_api_server()

        self.instrument_panel.append_log(
            "ProteinLab 仿真引擎就绪 (支持从顶部加载多周期 Task 任务，或在自由模式下合成产物并一键投入 Testbed)。",
            level="ok",
        )

    def _build_layout(self) -> None:
        container = QWidget(self)
        root_layout = QVBoxLayout(container)
        root_layout.setContentsMargins(6, 6, 6, 4)
        root_layout.setSpacing(6)

        # Top Mission Control Strip (Row 1: Task Loader | Row 2: Testbed & One-Click Test)
        tb_bar = QFrame(container)
        tb_bar.setObjectName("StatusBarFrame")
        bar_v = QVBoxLayout(tb_bar)
        bar_v.setContentsMargins(10, 6, 10, 6)
        bar_v.setSpacing(5)

        # Row 1: Task loading & cycle status + Language Switcher
        task_row = QHBoxLayout()
        task_row.setSpacing(8)
        self.task_lbl = QLabel(i18n.t("task_label"))
        self.task_lbl.setStyleSheet("color: #38bdf8; font-weight: bold;")
        self.task_combo = QComboBox()
        self.task_combo.setMinimumWidth(270)

        self.btn_load_task = QPushButton(i18n.t("task_load_btn"))
        self.btn_load_task.setObjectName("PrimaryButton")
        self.btn_load_task.setStyleSheet("padding: 5px 12px; font-size: 12px;")

        self.btn_refresh_tasks = QPushButton(i18n.t("task_refresh_btn"))
        self.btn_refresh_tasks.setObjectName("SecondaryButton")

        self.btn_open_task_editor = QPushButton(i18n.t("task_editor_btn"))
        self.btn_open_task_editor.setObjectName("AccentButton")

        self.task_status_label = QLabel(i18n.t("task_free_status"))
        self.task_status_label.setStyleSheet("color: #fbbf24; font-size: 11.5px; font-weight: bold;")

        self.lang_lbl = QLabel(i18n.t("lang_label"))
        self.lang_combo = QComboBox()
        for code in SUPPORTED_LANGUAGES:
            self.lang_combo.addItem(LANGUAGE_DISPLAY_NAMES[code], code)
        idx_lang = self.lang_combo.findData(i18n.get_language())
        if idx_lang >= 0:
            self.lang_combo.setCurrentIndex(idx_lang)
        self.lang_combo.currentIndexChanged.connect(self._on_lang_combo_changed)

        task_row.addWidget(self.task_lbl)
        task_row.addWidget(self.task_combo)
        task_row.addWidget(self.btn_load_task)
        task_row.addWidget(self.btn_refresh_tasks)
        task_row.addWidget(self.btn_open_task_editor)
        task_row.addSpacing(8)
        task_row.addWidget(self.task_status_label, stretch=1)
        task_row.addWidget(self.lang_lbl)
        task_row.addWidget(self.lang_combo)
        bar_v.addLayout(task_row)

        # Row 2: Testbed selector + One-Click Test + Engine Signal
        tb_layout = QHBoxLayout()
        tb_layout.setSpacing(8)

        self.tb_title = QLabel(i18n.t("tb_label"))
        self.tb_title.setStyleSheet("color: #c4b5fd; font-weight: bold;")
        self.testbed_combo = QComboBox()
        self.testbed_combo.setMinimumWidth(290)

        self.btn_refresh_testbeds = QPushButton(i18n.t("tb_refresh_btn"))
        self.btn_refresh_testbeds.setObjectName("SecondaryButton")

        self.btn_open_tb_editor = QPushButton(i18n.t("tb_editor_btn"))
        self.btn_open_tb_editor.setObjectName("NuclearButton")

        self.btn_one_click_test = QPushButton(i18n.t("tb_one_click_btn"))
        self.btn_one_click_test.setObjectName("OneClickTestButton")
        self.btn_one_click_test.setToolTip(
            "将当前选中的产物样品管投入当前周期指定的 Testbed；投入后该蛋白质永久锁定，并在结束后向引擎返回 PASS/FAIL 信号。"
        )

        self.testbed_signal_badge = QLabel(i18n.t("signal_untested"))
        self._set_signal_badge(None)

        tb_layout.addWidget(self.tb_title)
        tb_layout.addWidget(self.testbed_combo, stretch=1)
        tb_layout.addWidget(self.btn_refresh_testbeds)
        tb_layout.addWidget(self.btn_open_tb_editor)
        tb_layout.addWidget(self.btn_one_click_test)
        tb_layout.addSpacing(8)
        tb_layout.addWidget(self.testbed_signal_badge)
        bar_v.addLayout(tb_layout)

        root_layout.addWidget(tb_bar)

        # Three-column workbench splitter
        splitter = QSplitter(Qt.Horizontal, container)
        self.code_panel = DesignCodePanel(splitter)
        self.viewport_panel = Viewport3DPanel(splitter)
        self.instrument_panel = InstrumentPanel(splitter)

        splitter.addWidget(self.code_panel)
        splitter.addWidget(self.viewport_panel)
        splitter.addWidget(self.instrument_panel)
        splitter.setSizes([470, 560, 510])
        root_layout.addWidget(splitter, stretch=1)

        self.setCentralWidget(container)

        self.status_bar = QStatusBar(self)
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready · 统一核心库 (core.lab_ops) + Task 多周期引擎 + Testbed 验收子系统")

    def _wire_signals(self) -> None:
        # Top Task & Testbed strip
        self.btn_load_task.clicked.connect(self._handle_load_selected_task)
        self.btn_refresh_tasks.clicked.connect(self._reload_tasks)
        self.btn_open_task_editor.clicked.connect(self._handle_open_task_editor)
        self.btn_refresh_testbeds.clicked.connect(self._reload_testbeds)
        self.btn_open_tb_editor.clicked.connect(self._handle_open_testbed_editor)
        self.btn_one_click_test.clicked.connect(self._handle_one_click_test)

        # Left panel -> Engine
        self.code_panel.synthesize_requested.connect(self._handle_synthesize)
        self.code_panel.advance_time_requested.connect(self._handle_advance_time)
        self.code_panel.reset_budget_requested.connect(self._handle_reset_budget)
        self.code_panel.usr_scan_toggled.connect(self._handle_usr_scan_toggle)
        self.code_panel.usr_refresh_requested.connect(lambda: self._reload_templates(preserve_code=True))
        self.code_panel.save_usr_requested.connect(self._handle_save_usr)

        # Middle panel -> Debug toggle
        self.viewport_panel.debug_toggled.connect(lambda _: self._refresh_selected_aliquot_view())

        # Right panel -> Core Lab Ops (Instruments + Free Environment Ops)
        self.instrument_panel.aliquot_selected.connect(lambda _: self._refresh_selected_aliquot_view())
        self.instrument_panel.run_dls_requested.connect(lambda aid: self._run_instrument_via_core("dls", aid))
        self.instrument_panel.run_cd_requested.connect(lambda aid: self._run_instrument_via_core("cd", aid))
        self.instrument_panel.run_dsf_requested.connect(lambda aid: self._run_instrument_via_core("dsf", aid))
        self.instrument_panel.run_activity_requested.connect(self._handle_activity_assay)
        self.instrument_panel.run_gcms_requested.connect(lambda aid: self._run_instrument_via_core("gcms", aid))
        self.instrument_panel.run_gamma_requested.connect(lambda aid: self._run_instrument_via_core("gamma", aid))

        self.instrument_panel.env_set_temp_ph_requested.connect(self._handle_env_set_temp_ph)
        self.instrument_panel.env_place_molecule_requested.connect(self._handle_env_place_mol)
        self.instrument_panel.env_remove_molecule_requested.connect(self._handle_env_remove_mol)
        self.instrument_panel.env_particle_source_requested.connect(self._handle_env_particle)
        self.instrument_panel.env_ray_source_requested.connect(self._handle_env_ray)
        self.instrument_panel.env_delay_requested.connect(self._handle_env_delay)
        self.instrument_panel.env_revert_initial_requested.connect(self._handle_env_revert)

    # ------------------------------------------------------------------
    # Template & usr/ Scanner Slots
    # ------------------------------------------------------------------

    def _reload_templates(self, preserve_code: bool = True) -> None:
        items: List[Tuple[str, str, str, str]] = [
            (
                SCENARIO_HYDROLYSIS["id"],
                SCENARIO_HYDROLYSIS["title"],
                SCENARIO_HYDROLYSIS["description"],
                SCENARIO_HYDROLYSIS["template_code"],
            ),
            (
                SCENARIO_PP_FUSION["id"],
                SCENARIO_PP_FUSION["title"],
                SCENARIO_PP_FUSION["description"],
                SCENARIO_PP_FUSION["template_code"],
            ),
        ]

        # Built-in biological protein presets from lib/
        for preset in list_lib_presets():
            items.append(
                (
                    preset.key,
                    preset.title,
                    preset.description,
                    preset.source_code,
                )
            )

        if self._allow_usr_scan:
            usr_entries = scan_usr_designs(allow_scan=True, create_if_missing=True)
            for entry in usr_entries:
                if entry.is_valid and entry.config is not None:
                    desc = (
                        f"来自 usr/{entry.file_path.name} 的自定义设计 "
                        f"(场景: {entry.config.scenario_id} | 域: {len(entry.config.domains)} | 簇: {len(entry.config.clusters)})"
                    )
                    items.append(
                        (
                            f"usr::{entry.file_path.name}",
                            entry.display_name,
                            desc,
                            entry.source_code,
                        )
                    )
                else:
                    self.instrument_panel.append_log(
                        f"[usr 扫描跳过] {entry.file_path.name}: {entry.error}",
                        level="warn",
                    )

        self.code_panel.populate_templates(items, preserve_code=preserve_code)

    def _handle_usr_scan_toggle(self, allowed: bool) -> None:
        self._allow_usr_scan = allowed
        self._reload_templates(preserve_code=True)
        state_str = "已开启" if allowed else "已关闭"
        self.instrument_panel.append_log(f"[usr/ 扫描权限] {state_str}。", level="info")

    def _handle_save_usr(self, filename: str, code: str) -> None:
        try:
            saved_path = save_usr_design(filename, code)
        except (SandboxSecurityError, SandboxValidationError) as exc:
            QMessageBox.critical(self, "AST 沙盒校验失败", str(exc))
            return
        except OSError as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return

        self.instrument_panel.append_log(
            f"[usr/ 已保存] 自定义设计已通过 AST 沙盒校验并写入: {saved_path.name}",
            level="ok",
        )
        self._reload_templates(preserve_code=True)

    # ------------------------------------------------------------------
    # Simulation Action Slots (Synthesize, Advance Time, Reset)
    # ------------------------------------------------------------------

    def _handle_synthesize(self, source_code: str) -> None:
        try:
            config = parse_assembly_code(source_code, source_label="editor")
        except SandboxSecurityError as exc:
            self.instrument_panel.append_log(f"[AST 沙盒拦截] {exc}", level="error")
            QMessageBox.critical(self, "安全沙盒拦截 (Anti-Cheat)", str(exc))
            return
        except SandboxValidationError as exc:
            self.instrument_panel.append_log(f"[参数校验错误] {exc}", level="error")
            QMessageBox.warning(self, "声明式设计参数错误", str(exc))
            return

        try:
            if self.active_task_session is not None:
                aliquot_ids = self.active_task_session.synthesize_assembly(config)
            else:
                aliquot_ids = self.instruments.synthesize_batch(config, num_aliquots=5)
        except MaterialConstraintViolationError as exc:
            self.instrument_panel.append_log(f"[任务物料约束拦截] {exc}", level="error")
            QMessageBox.warning(self, "违反任务物料约束", str(exc))
            return
        except BudgetExhaustedError as exc:
            self.instrument_panel.append_log(f"[预算耗尽] {exc}", level="error")
            QMessageBox.warning(self, "实验预算耗尽", str(exc))
            return

        self.instrument_panel.append_log(
            f"[合成完毕] 组装 '{config.name}' (场景={config.scenario_id}) -> "
            f"分装 {len(aliquot_ids)} 支独立样品管: {', '.join(aliquot_ids)} (时钟推进 +10 ns，随后冻结)。",
            level="ok",
        )
        self.instrument_panel.update_aliquot_list(self.engine.list_aliquots(), select_id=aliquot_ids[0])
        self._sync_status_and_views()
        self.status_bar.showMessage(
            f"已合成批次 {aliquot_ids[0].split('-')[0]} · 当前选中 {aliquot_ids[0]} · 时钟冻结等待下一步指令"
        )

    def _handle_advance_time(self, dt_fs: float) -> None:
        if self.engine.available_aliquot_count == 0:
            self.instrument_panel.append_log("⚠ 当前无活跃样品管，请先投料合成。", level="warn")
            return

        res = self.engine.advance_time(dt_fs)
        self.instrument_panel.append_log(
            f"[时间推演] 物理时钟推进 +{format_sim_time(dt_fs)} -> "
            f"累计 {format_sim_time(res['sim_time_fs'])} "
            f"(已演化 {res['updated_aliquots']} 支活跃样品管；不可逆损毁态不回滚)。",
            level="info",
        )
        self.instrument_panel.update_aliquot_list(self.engine.list_aliquots())
        self._sync_status_and_views()

    def _handle_reset_budget(self) -> None:
        if self.active_task_session is not None:
            # Reload current task cleanly on reset
            self._handle_load_selected_task()
            return
        self.engine.max_batches = 5
        self.engine.reset_experiment_budget()
        self._free_chamber.restore(self._free_initial_snap)
        self.instrument_panel.clear_display()
        self.viewport_panel.render_snapshot(None)
        self.viewport_panel.update_debug_ground_truth(None)
        self._set_signal_badge(None)
        self._sync_status_and_views()
        self.instrument_panel.append_log(
            "[预算重置] 所有样品管已清空，物理时钟归零，合成预算已恢复 (5/5 批次)。",
            level="warn",
        )
        self.status_bar.showMessage("实验预算已重置 · 物理时钟归零")

    # ------------------------------------------------------------------
    # Task Subsystem Slots (Load, Scan, Visual Editor, Free Lab Ops)
    # ------------------------------------------------------------------

    def _reload_tasks(self) -> None:
        prev_key = self.task_combo.currentData()
        self.task_combo.clear()
        self._task_entries.clear()

        self.task_combo.addItem("[自由探索模式 · 无 Task 物料约束]", "__FREE__")
        entries = scan_tasks(include_usr=True, create_usr_dir=True)
        for entry in entries:
            if entry.is_valid:
                self._task_entries[entry.key] = entry
                self.task_combo.addItem(entry.name, entry.key)
            else:
                self.instrument_panel.append_log(
                    f"[Task 加载失败] {entry.file_path.name}: {entry.error}",
                    level="warn",
                )

        if prev_key:
            idx = self.task_combo.findData(prev_key)
            if idx >= 0:
                self.task_combo.setCurrentIndex(idx)

    def _handle_load_selected_task(self) -> None:
        key = self.task_combo.currentData()
        if not key or key == "__FREE__":
            self.active_task_session = None
            self.engine.max_batches = 5
            self.engine.reset_experiment_budget()
            self._free_chamber.restore(self._free_initial_snap)
            self.testbed_combo.setEnabled(True)
            self.instrument_panel.clear_display()
            self.instrument_panel.update_cycle_report(None)
            self._set_signal_badge(None)
            self._sync_status_and_views()
            self.instrument_panel.append_log("[模式切换] 已切换至自由探索模式（无物料约束，可任选 Testbed）。", level="info")
            return

        entry = self._task_entries.get(key)
        if entry is None:
            return

        self.active_task_session = entry.create_session(
            engine=self.engine,
            instruments=self.instruments,
            testbed_runner=self.testbed_runner,
        )
        self.instrument_panel.clear_display()
        self.viewport_panel.render_snapshot(None)
        self._set_signal_badge(None)

        # Auto-select task's starter template in the code editor if present
        idx_tpl = self.code_panel.scenario_combo.findData(entry.starter_template)
        if idx_tpl >= 0:
            self.code_panel.scenario_combo.setCurrentIndex(idx_tpl)

        self._sync_task_cycle_ui()
        self._sync_status_and_views()
        if self.net_api_server is not None:
            if entry.net_api_blacklist:
                self.net_api_server.controller.security.set_blacklist(entry.net_api_blacklist)
            if entry.net_api_mode:
                self.net_api_server.controller.security.set_mode(entry.net_api_mode)
        env = self.active_task_session.get_environment_summary()
        self.instrument_panel.append_log(
            f"========== [已加载任务: {entry.name}] ==========\n"
            f"  物料约束: {entry.constraints.summary_text()}\n"
            f"  初始环境: T={env['temp_c']}°C, pH={env['ph']}, 分子={env['molecules']}\n"
            f"  总计 {len(entry.cycles)} 个自由交互-Testbed 周期，当前第 1 周期 -> {entry.cycles[0].testbed}",
            level="ok",
        )
        self.status_bar.showMessage(f"任务已加载: {entry.name} · 当前周期 1/{len(entry.cycles)}")

    def _sync_task_cycle_ui(self) -> None:
        sess = self.active_task_session
        if sess is None:
            self.task_status_label.setText("当前模式: 自由探索 (未加载 Task 约束)")
            self.testbed_combo.setEnabled(True)
            self.instrument_panel.update_environment_summary(
                {
                    "temp_c": round(self._free_chamber.temp_c, 2),
                    "ph": round(self._free_chamber.ph, 2),
                    "molecules": self._free_chamber.total_concentrations(),
                }
            )
            self.instrument_panel.update_cycle_report(None)
            return

        self.instrument_panel.update_environment_summary(sess.get_environment_summary())
        self.instrument_panel.update_cycle_report(sess.get_summary())

        if sess.is_completed:
            s = sess.get_summary()
            self.task_status_label.setText(
                f"任务已完成 ({s['passed_cycles']}/{s['total_cycles']} PASS) | {sess.constraints.summary_text()}"
            )
            self.testbed_combo.setEnabled(False)
        else:
            cyc = sess.current_cycle
            assert cyc is not None
            self.task_status_label.setText(
                f"周期 {sess.current_cycle_index + 1}/{sess.total_cycles}: {cyc.name} | {sess.constraints.summary_text()}"
            )
            # Lock & point Testbed combo to the current cycle's designated Testbed
            idx = self.testbed_combo.findData(cyc.testbed)
            if idx >= 0:
                self.testbed_combo.setCurrentIndex(idx)
            self.testbed_combo.setEnabled(False)

    def _handle_open_task_editor(self) -> None:
        if self._task_editor_dlg is None:
            from task.visual_editor import TaskVisualEditorDialog

            self._task_editor_dlg = TaskVisualEditorDialog(self)
            self._task_editor_dlg.setStyleSheet(DARK_SCIENTIFIC_QSS)
            self._task_editor_dlg.task_saved.connect(self._on_visual_task_saved)
        self._task_editor_dlg.show()
        self._task_editor_dlg.raise_()
        self._task_editor_dlg.activateWindow()

    def _on_visual_task_saved(self, saved_path: str) -> None:
        self._reload_tasks()
        self.instrument_panel.append_log(
            f"[Task 可视化生成] 新任务已保存到 {saved_path} 并已加载到任务列表。",
            level="ok",
        )

    # --- Unified Core Free-Interaction Lab Ops Helpers ---

    def _active_lab_ops(self, bind_selected_aliquot: bool = True) -> LabOperations:
        aid = self.instrument_panel.current_aliquot_id() if bind_selected_aliquot else ""
        # Only bind unlocked active aliquots; if locked/none, operate on chamber state alone
        valid_aid = None
        if aid:
            try:
                alq = self.engine._get_aliquot(aid)
                if not alq.locked_in_testbed and alq.status == "ACTIVE":
                    valid_aid = aid
            except AliquotNotFoundError:
                valid_aid = None

        if self.active_task_session is not None:
            return self.active_task_session.get_free_ops(aliquot_id=valid_aid)
        if valid_aid is not None:
            self._free_chamber.engine = self.engine
            self._free_chamber.bind_aliquot(self.engine._get_aliquot(valid_aid))
        else:
            self._free_chamber.engine = None
            self._free_chamber.bind_aliquot(None)
        return self._free_ops

    def _run_free_op(self, label: str, fn) -> None:
        try:
            ops = self._active_lab_ops(bind_selected_aliquot=True)
            fn(ops)
        except (MaterialConstraintViolationError, ProteinLockedInTestbedError, ValueError) as exc:
            self.instrument_panel.append_log(f"[自由环境操作被拦截] {exc}", level="error")
            return
        self.instrument_panel.append_log(f"[自由交互环境] {label}", level="info")
        self._sync_task_cycle_ui()
        self._sync_status_and_views()

    def _handle_env_set_temp_ph(self, temp_c: float, ph: float) -> None:
        self._run_free_op(
            f"set_temperature({temp_c:.1f}°C), set_ph({ph:.2f})",
            lambda ops: (ops.set_temperature(temp_c), ops.set_ph(ph)),
        )

    def _handle_env_place_mol(self, mol: str, dose: float, x: float, y: float, z: float) -> None:
        self._run_free_op(
            f"place_molecule({mol}, dose={dose}, pos=({x},{y},{z}))",
            lambda ops: ops.place_molecule(mol, dose=dose, position=(x, y, z)),
        )

    def _handle_env_remove_mol(self, mol: str, dose: float, x: float, y: float, z: float) -> None:
        self._run_free_op(
            f"remove_molecule({mol}, dose={dose})",
            lambda ops: ops.remove_molecule(mol, dose=dose, position=(x, y, z), radius=10.0),
        )

    def _handle_env_particle(self, particle: str, dose: float, dur: float, energy: float) -> None:
        self._run_free_op(
            f"particle_source({particle}, dose={dose}, t={dur}ns, E={energy}keV)",
            lambda ops: ops.particle_source(particle=particle, dose=dose, duration_ns=dur, energy_kev=energy),
        )

    def _handle_env_ray(self, ray_type: str, dose: float, dur: float, energy: float) -> None:
        self._run_free_op(
            f"ray_source({ray_type}, dose={dose}, t={dur}ns, E={energy}keV)",
            lambda ops: ops.ray_source(ray_type=ray_type, dose=dose, duration_ns=dur, energy_kev=energy),
        )

    def _handle_env_delay(self, dur_ns: float) -> None:
        self._run_free_op(f"delay({dur_ns} ns)", lambda ops: ops.delay(duration_ns=dur_ns))

    def _handle_env_revert(self) -> None:
        if self.active_task_session is not None:
            self.active_task_session.revert_to_initial_conditions()
        else:
            self._free_chamber.restore(self._free_initial_snap)
        self.instrument_panel.append_log("[自由交互环境] 已回归任务初始条件！", level="warn")
        self._sync_task_cycle_ui()
        self._sync_status_and_views()

    # ------------------------------------------------------------------
    # Testbed Subsystem Slots (Scan, Visual Editor, One-Click Test)
    # ------------------------------------------------------------------

    def _reload_testbeds(self) -> None:
        prev_key = self.testbed_combo.currentData()
        self.testbed_combo.clear()
        self._testbed_entries.clear()

        entries = scan_testbeds(include_usr=True, create_usr_dir=True)
        for entry in entries:
            if entry.is_valid:
                self._testbed_entries[entry.key] = entry
                self.testbed_combo.addItem(entry.name, entry.key)
            else:
                self.instrument_panel.append_log(
                    f"[Testbed 加载失败] {entry.file_path.name}: {entry.error}",
                    level="warn",
                )

        if prev_key:
            idx = self.testbed_combo.findData(prev_key)
            if idx >= 0:
                self.testbed_combo.setCurrentIndex(idx)

    def _handle_open_testbed_editor(self) -> None:
        if self._testbed_editor_dlg is None:
            from testbed.visual_editor import TestbedVisualEditorDialog

            self._testbed_editor_dlg = TestbedVisualEditorDialog(self)
            self._testbed_editor_dlg.setStyleSheet(DARK_SCIENTIFIC_QSS)
            self._testbed_editor_dlg.testbed_saved.connect(self._on_visual_testbed_saved)
        self._testbed_editor_dlg.show()
        self._testbed_editor_dlg.raise_()
        self._testbed_editor_dlg.activateWindow()

    def _on_visual_testbed_saved(self, saved_path: str) -> None:
        self._reload_testbeds()
        self.instrument_panel.append_log(
            f"[Testbed 可视化生成] 新测试床已保存到 {saved_path} 并已加载到下拉列表。",
            level="ok",
        )

    def _set_signal_badge(self, signal: Optional[bool]) -> None:
        if signal is None:
            self.testbed_signal_badge.setText(i18n.t("signal_untested"))
            self.testbed_signal_badge.setStyleSheet(
                "QLabel { background: #1e293b; color: #94a3b8; border: 1px solid #334155; "
                "border-radius: 6px; padding: 4px 10px; font-weight: bold; }"
            )
        elif signal:
            self.testbed_signal_badge.setText(i18n.t("signal_pass"))
            self.testbed_signal_badge.setStyleSheet(
                "QLabel { background: #064e3b; color: #34d399; border: 1px solid #10b981; "
                "border-radius: 6px; padding: 4px 10px; font-weight: bold; }"
            )
        else:
            self.testbed_signal_badge.setText(i18n.t("signal_fail"))
            self.testbed_signal_badge.setStyleSheet(
                "QLabel { background: #7f1d1d; color: #fca5a5; border: 1px solid #ef4444; "
                "border-radius: 6px; padding: 4px 10px; font-weight: bold; }"
            )

    def _on_lang_combo_changed(self, _: int) -> None:
        lang_code = self.lang_combo.currentData()
        if lang_code and lang_code != i18n.get_language():
            i18n.set_language(str(lang_code))

    def _on_global_i18n_changed(self, lang_code: str) -> None:
        self._lang_sync_signal.emit(lang_code)

    def _apply_language_change(self, lang_code: str) -> None:
        self.lang_combo.blockSignals(True)
        idx = self.lang_combo.findData(lang_code)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        self.lang_combo.blockSignals(False)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        self.setWindowTitle(i18n.t("app_title"))
        self.task_lbl.setText(i18n.t("task_label"))
        self.btn_load_task.setText(i18n.t("task_load_btn"))
        self.btn_refresh_tasks.setText(i18n.t("task_refresh_btn"))
        self.btn_open_task_editor.setText(i18n.t("task_editor_btn"))
        self.lang_lbl.setText(i18n.t("lang_label"))
        self.tb_title.setText(i18n.t("tb_label"))
        self.btn_refresh_testbeds.setText(i18n.t("tb_refresh_btn"))
        self.btn_open_tb_editor.setText(i18n.t("tb_editor_btn"))
        self.btn_one_click_test.setText(i18n.t("tb_one_click_btn"))
        self._set_signal_badge(self.engine.get_last_testbed_signal())
        self.status_bar.showMessage(i18n.t("status_ready"))

        self.code_panel.retranslate_ui()
        self.viewport_panel.retranslate_ui()
        self.instrument_panel.retranslate_ui()
        self._sync_status_and_views()

        if self._testbed_editor_dlg is not None and hasattr(self._testbed_editor_dlg, "retranslate_ui"):
            self._testbed_editor_dlg.retranslate_ui()
        if self._task_editor_dlg is not None and hasattr(self._task_editor_dlg, "retranslate_ui"):
            self._task_editor_dlg.retranslate_ui()

    def _on_engine_testbed_signal(self, result: TestbedRunResult) -> None:
        self._set_signal_badge(result.passed)

    def _handle_one_click_test(self) -> None:
        aid = self.instrument_panel.current_aliquot_id()
        if not aid:
            self.instrument_panel.append_log(
                "⚠ 当前无产物样品管。请先点击 [解析并投料合成]，再点击 [一键测试]。",
                level="warn",
            )
            return

        # Route through active TaskSession if a Task is loaded; otherwise use selected Testbed directly
        if self.active_task_session is not None:
            try:
                rec = self.active_task_session.submit_current_cycle(aid)
            except (TaskLifecycleError, TestbedExecutionError, ProteinLockedInTestbedError, AliquotNotFoundError) as exc:
                self.instrument_panel.append_log(f"[任务周期提交拒绝] {exc}", level="error")
                return
            result = rec.raw_result
            assert result is not None
            header_prefix = f"任务周期 {rec.cycle_index}/{self.active_task_session.total_cycles} ({rec.cycle_name})"
        else:
            tb_key = self.testbed_combo.currentData()
            if not tb_key or tb_key not in self._testbed_entries:
                self.instrument_panel.append_log("⚠ 当前没有可用的 Testbed。", level="error")
                return
            entry = self._testbed_entries[tb_key]
            pre_snap = self._free_chamber.snapshot()
            try:
                result = self.testbed_runner.run(
                    aliquot_id=aid,
                    testbed_fn=entry.run_fn,
                    testbed_name=entry.name,
                    testbed_path=str(entry.file_path),
                    initial_chamber_snapshot=pre_snap,
                )
            except (TestbedExecutionError, ProteinLockedInTestbedError, AliquotNotFoundError) as exc:
                self.instrument_panel.append_log(f"[Testbed 拒绝执行] {exc}", level="error")
                return
            self._free_chamber.restore(pre_snap)
            header_prefix = "Testbed 一键测试"

        verdict_str = "PASS (成功)" if result.passed else "FAIL (失败)"
        level = "ok" if result.passed else "error"
        self.instrument_panel.append_log(
            f"========== [{header_prefix} 完成: {verdict_str}] ==========",
            level=level,
        )
        self.instrument_panel.append_log(
            f"测试床: {result.testbed_name} | 样品管: {result.aliquot_id} (已永久锁定，不可再操作蛋白质) | "
            f"耗时: {result.elapsed_testbed_ns} ns | T={result.final_temp_c}°C, pH={result.final_ph}",
            level="info",
        )
        for step in result.actuator_log:
            self.instrument_panel.append_log(f"  执行器: {step}", level="info")
        for chk in result.judge_checks:
            self.instrument_panel.append_log(
                f"  判定器: {chk.predicate} => {chk.detail}",
                level="ok" if chk.passed_value else "warn",
            )
        if result.molecule_concentrations:
            mol_str = ", ".join(f"{k}={v:.3f}" for k, v in result.molecule_concentrations.items())
            self.instrument_panel.append_log(f"  最终产物浓度 (mM): {mol_str}", level="info")
        if result.error_message:
            self.instrument_panel.append_log(f"  异常: {result.error_message}", level="error")
        self.instrument_panel.append_log(
            f"  引擎导出信号 engine.get_last_testbed_signal() => {self.engine.get_last_testbed_signal()}",
            level=level,
        )

        self.instrument_panel.update_aliquot_list(self.engine.list_aliquots(), select_id=aid)
        self._sync_task_cycle_ui()
        self._sync_status_and_views()
        self.status_bar.showMessage(
            f"{header_prefix} 结束: {verdict_str} · 样品管 {aid} 已永久锁定 · 信号已回传引擎"
        )

    # ------------------------------------------------------------------
    # Instrument Slots (Unified via core.lab_ops.LabOperations)
    # ------------------------------------------------------------------

    def _run_instrument_via_core(self, inst_key: str, aliquot_id: str) -> None:
        try:
            ops = self._active_lab_ops(bind_selected_aliquot=False)
            reading = ops.use_instrument(inst_key, aliquot_id)
        except (InstrumentOperationError, AliquotNotFoundError) as exc:
            self.instrument_panel.append_log(f"[{inst_key.upper()} 拒绝执行] {exc}", level="error")
            return

        self.instrument_panel.display_reading(reading)
        self.instrument_panel.update_aliquot_list(self.engine.list_aliquots(), select_id=aliquot_id)
        self._sync_status_and_views()

    def _handle_activity_assay(self, aliquot_id: str, conc: float, temp: float, ph: float) -> None:
        try:
            ops = self._active_lab_ops(bind_selected_aliquot=False)
            reading = ops.use_instrument(
                "activity", aliquot_id, substrate_conc=conc, temp=temp, ph=ph
            )
        except (InstrumentOperationError, AliquotNotFoundError) as exc:
            self.instrument_panel.append_log(f"[Activity 拒绝执行] {exc}", level="error")
            return

        self.instrument_panel.display_reading(reading)
        self.instrument_panel.update_aliquot_list(self.engine.list_aliquots(), select_id=aliquot_id)
        self._sync_status_and_views()

    # ------------------------------------------------------------------
    # View Synchronization
    # ------------------------------------------------------------------

    def _sync_status_and_views(self) -> None:
        self._sync_task_cycle_ui()
        self.viewport_panel.update_status_bar(
            sim_time_fs=self.engine.sim_time_fs,
            remaining_batches=self.engine.remaining_batches,
            max_batches=self.engine.max_batches,
            available_aliquots=self.engine.available_aliquot_count,
        )
        self._refresh_selected_aliquot_view()

    def _start_net_api_server(self) -> None:
        import os

        if os.environ.get("PROTEINLAB_DISABLE_NET_API") == "1":
            return
        try:
            from net_api.server import NetAPIServerManager

            # Use port=0 in offscreen tests if PROTEINLAB_NET_API_EPHEMERAL=1
            ephemeral = os.environ.get("PROTEINLAB_NET_API_EPHEMERAL") == "1"
            self.net_api_server = NetAPIServerManager(
                main_window=self,
                host="127.0.0.1",
                ws_port=0 if ephemeral else 8190,
                tcp_port=0 if ephemeral else 8191,
                udp_port=0 if ephemeral else 8192,
                mode="user",
            )
            self.net_api_server.start()
        except Exception as exc:
            self.instrument_panel.append_log(f"[NetAPI 启动跳过] {exc}", level="warn")

    def closeEvent(self, event) -> None:
        i18n.unsubscribe(self._on_global_i18n_changed)
        if self.net_api_server is not None:
            try:
                self.net_api_server.stop()
            except Exception:
                pass
        super().closeEvent(event)

    def _refresh_selected_aliquot_view(self) -> None:
        aid = self.instrument_panel.current_aliquot_id()
        if not aid:
            self.viewport_panel.render_snapshot(None)
            self.viewport_panel.update_debug_ground_truth(None)
            return
        try:
            snap = self.engine.get_visual_snapshot(aid)
            alq = self.engine._get_aliquot(aid)
            self.viewport_panel.render_snapshot(snap, title=f"{aid} ({alq.config.name})")
            if self.viewport_panel.debug_checkbox.isChecked():
                self.viewport_panel.update_debug_ground_truth(
                    self.engine.get_debug_ground_truth(aid)
                )
        except AliquotNotFoundError:
            self.viewport_panel.render_snapshot(None)
            self.viewport_panel.update_debug_ground_truth(None)
