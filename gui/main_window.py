"""Main PyQt5 three-column scientific workbench window for ProteinLab."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import matplotlib
from PyQt5.QtCore import Qt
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
from scenarios import SCENARIO_HYDROLYSIS, SCENARIO_PP_FUSION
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
QStatusBar {
    background-color: #0f172a;
    color: #94a3b8;
    border-top: 1px solid #1e293b;
}
"""


class ProteinLabMainWindow(QMainWindow):
    """Main desktop application wiring DesignCodePanel, Viewport3DPanel, and InstrumentPanel."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ProteinLab · 蛋白质与超分子不可逆物理仿真工作台 (PyQt5)")
        self.resize(1540, 880)
        self.setStyleSheet(DARK_SCIENTIFIC_QSS)

        self.engine = ProteinPhysicsEngine(max_batches=5)
        self.instruments = InstrumentSuite(self.engine)
        self.testbed_runner = TestbedRunner(self.engine)
        self._testbed_entries: Dict[str, TestbedEntry] = {}
        self._testbed_editor_dlg: Optional[object] = None
        self._allow_usr_scan = True

        self._build_layout()
        self._wire_signals()
        self.engine.register_testbed_signal_callback(self._on_engine_testbed_signal)
        self._reload_templates(preserve_code=False)
        self._reload_testbeds()
        self._sync_status_and_views()

        self.instrument_panel.append_log(
            "ProteinLab 仿真引擎就绪 (Pause-on-Thought 模式：思考与编辑代码期间物理时钟完全冻结；支持一键投入 Testbed 验收)。",
            level="ok",
        )

    def _build_layout(self) -> None:
        container = QWidget(self)
        root_layout = QVBoxLayout(container)
        root_layout.setContentsMargins(6, 6, 6, 4)
        root_layout.setSpacing(6)

        # Top Testbed One-Click Strip
        tb_bar = QFrame(container)
        tb_bar.setObjectName("StatusBarFrame")
        tb_layout = QHBoxLayout(tb_bar)
        tb_layout.setContentsMargins(10, 6, 10, 6)
        tb_layout.setSpacing(8)

        tb_title = QLabel("Testbed 验收子系统:")
        tb_title.setStyleSheet("color: #c4b5fd; font-weight: bold;")
        self.testbed_combo = QComboBox()
        self.testbed_combo.setMinimumWidth(320)

        self.btn_refresh_testbeds = QPushButton("刷新 Testbed")
        self.btn_refresh_testbeds.setObjectName("SecondaryButton")

        self.btn_open_tb_editor = QPushButton("可视化编辑 Testbed")
        self.btn_open_tb_editor.setObjectName("NuclearButton")

        self.btn_one_click_test = QPushButton("⚡ 一键测试 (丢进 Testbed)")
        self.btn_one_click_test.setObjectName("OneClickTestButton")
        self.btn_one_click_test.setToolTip(
            "将当前选中的产物样品管投入所选 Testbed；投入后该蛋白质将永久锁定不可再操作，并在测试结束后向引擎返回 PASS/FAIL 信号。"
        )

        self.testbed_signal_badge = QLabel("引擎信号: [未测试]")
        self._set_signal_badge(None)

        tb_layout.addWidget(tb_title)
        tb_layout.addWidget(self.testbed_combo, stretch=1)
        tb_layout.addWidget(self.btn_refresh_testbeds)
        tb_layout.addWidget(self.btn_open_tb_editor)
        tb_layout.addWidget(self.btn_one_click_test)
        tb_layout.addSpacing(8)
        tb_layout.addWidget(self.testbed_signal_badge)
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
        self.status_bar.showMessage("Ready · 纯本地物理内核 (ASE + Biopython + tblite/SciPy + QuTiP) + Testbed 子系统")

    def _wire_signals(self) -> None:
        # Top Testbed strip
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

        # Right panel -> Instruments
        self.instrument_panel.aliquot_selected.connect(lambda _: self._refresh_selected_aliquot_view())
        self.instrument_panel.run_dls_requested.connect(lambda aid: self._run_instrument("DLS", self.instruments.run_dls, aid))
        self.instrument_panel.run_cd_requested.connect(lambda aid: self._run_instrument("CD", self.instruments.run_cd_spectroscopy, aid))
        self.instrument_panel.run_dsf_requested.connect(lambda aid: self._run_instrument("DSF", self.instruments.run_dsf_melt, aid))
        self.instrument_panel.run_activity_requested.connect(self._handle_activity_assay)
        self.instrument_panel.run_gcms_requested.connect(lambda aid: self._run_instrument("GC-MS", self.instruments.run_gas_chromatography_ms, aid))
        self.instrument_panel.run_gamma_requested.connect(lambda aid: self._run_instrument("Gamma-HPGe", self.instruments.run_gamma_spectrometer, aid))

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
            aliquot_ids = self.instruments.synthesize_batch(config, num_aliquots=5)
        except BudgetExhaustedError as exc:
            self.instrument_panel.append_log(f"[预算耗尽] {exc}", level="error")
            QMessageBox.warning(self, "实验预算耗尽", str(exc))
            return

        self.instrument_panel.append_log(
            f"[合成完毕] 组装 '{config.name}' (场景={config.scenario_id}) -> "
            f"分装 5 支独立样品管: {', '.join(aliquot_ids)} (时钟推进 +10 ns，随后冻结)。",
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
        self.engine.reset_experiment_budget()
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
            self.testbed_signal_badge.setText("引擎信号: [未测试]")
            self.testbed_signal_badge.setStyleSheet(
                "QLabel { background: #1e293b; color: #94a3b8; border: 1px solid #334155; "
                "border-radius: 6px; padding: 4px 10px; font-weight: bold; }"
            )
        elif signal:
            self.testbed_signal_badge.setText("引擎信号: [PASS · 成功]")
            self.testbed_signal_badge.setStyleSheet(
                "QLabel { background: #064e3b; color: #34d399; border: 1px solid #10b981; "
                "border-radius: 6px; padding: 4px 10px; font-weight: bold; }"
            )
        else:
            self.testbed_signal_badge.setText("引擎信号: [FAIL · 失败]")
            self.testbed_signal_badge.setStyleSheet(
                "QLabel { background: #7f1d1d; color: #fca5a5; border: 1px solid #ef4444; "
                "border-radius: 6px; padding: 4px 10px; font-weight: bold; }"
            )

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

        tb_key = self.testbed_combo.currentData()
        if not tb_key or tb_key not in self._testbed_entries:
            self.instrument_panel.append_log("⚠ 当前没有可用的 Testbed。", level="error")
            return

        entry = self._testbed_entries[tb_key]
        try:
            result = self.testbed_runner.run(
                aliquot_id=aid,
                testbed_fn=entry.run_fn,
                testbed_name=entry.name,
                testbed_path=str(entry.file_path),
            )
        except (TestbedExecutionError, ProteinLockedInTestbedError, AliquotNotFoundError) as exc:
            self.instrument_panel.append_log(f"[Testbed 拒绝执行] {exc}", level="error")
            return

        verdict_str = "PASS (成功)" if result.passed else "FAIL (失败)"
        level = "ok" if result.passed else "error"
        self.instrument_panel.append_log(
            f"========== [Testbed 一键测试完成: {verdict_str}] ==========",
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
        self._sync_status_and_views()
        self.status_bar.showMessage(
            f"Testbed 测试结束: {verdict_str} · 样品管 {aid} 已永久锁定 · 信号已回传引擎"
        )

    # ------------------------------------------------------------------
    # Instrument Slots
    # ------------------------------------------------------------------

    def _run_instrument(self, name: str, fn, aliquot_id: str) -> None:
        try:
            reading = fn(aliquot_id)
        except (InstrumentOperationError, AliquotNotFoundError) as exc:
            self.instrument_panel.append_log(f"[{name} 拒绝执行] {exc}", level="error")
            return

        self.instrument_panel.display_reading(reading)
        self.instrument_panel.update_aliquot_list(self.engine.list_aliquots(), select_id=aliquot_id)
        self._sync_status_and_views()

    def _handle_activity_assay(self, aliquot_id: str, conc: float, temp: float, ph: float) -> None:
        try:
            reading = self.instruments.run_activity_assay(
                aliquot_id=aliquot_id,
                substrate_conc=conc,
                temp=temp,
                ph=ph,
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
        self.viewport_panel.update_status_bar(
            sim_time_fs=self.engine.sim_time_fs,
            remaining_batches=self.engine.remaining_batches,
            max_batches=self.engine.max_batches,
            available_aliquots=self.engine.available_aliquot_count,
        )
        self._refresh_selected_aliquot_view()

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
