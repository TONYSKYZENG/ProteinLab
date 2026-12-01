"""Right panel: Simulated laboratory & nuclear instruments, live 2D plots, and structured log."""

from __future__ import annotations

from typing import Any, Dict, List

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PyQt5.QtCore import pyqtSignal
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.instruments import InstrumentReading
from core.molecules import list_known_molecules
from localization import i18n


class InstrumentPanel(QWidget):
    """Right column widget: aliquot selector, instruments, free-interaction core ops, cycle report, chart, & log."""

    aliquot_selected = pyqtSignal(str)
    run_dls_requested = pyqtSignal(str)
    run_cd_requested = pyqtSignal(str)
    run_dsf_requested = pyqtSignal(str)
    run_activity_requested = pyqtSignal(str, float, float, float)
    run_gcms_requested = pyqtSignal(str)
    run_gamma_requested = pyqtSignal(str)

    # Free-interaction core lab ops signals
    env_set_temp_ph_requested = pyqtSignal(float, float)
    env_place_molecule_requested = pyqtSignal(str, float, float, float, float)
    env_remove_molecule_requested = pyqtSignal(str, float, float, float, float)
    env_particle_source_requested = pyqtSignal(str, float, float, float)
    env_ray_source_requested = pyqtSignal(str, float, float, float)
    env_delay_requested = pyqtSignal(float)
    env_revert_initial_requested = pyqtSignal()

    def __init__(self, parent: QWidget = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        self.header = QLabel(i18n.t("inst_header"))
        self.header.setObjectName("PanelHeader")
        layout.addWidget(self.header)

        # Aliquot selector row
        tube_row = QHBoxLayout()
        self.aliquot_label = QLabel(i18n.t("aliquot_label"))
        tube_row.addWidget(self.aliquot_label)
        self.aliquot_combo = QComboBox()
        self.aliquot_combo.currentIndexChanged.connect(self._on_aliquot_changed)
        tube_row.addWidget(self.aliquot_combo, stretch=1)
        layout.addLayout(tube_row)

        # Compact 3-tab control deck: Instruments | Free Env Ops | Task Cycle Summary
        self.control_tabs = QTabWidget()

        # --- Tab 1: Instruments ---
        inst_tab = QWidget()
        inst_layout = QVBoxLayout(inst_tab)
        inst_layout.setContentsMargins(6, 6, 6, 6)
        inst_layout.setSpacing(6)

        grid = QGridLayout()
        grid.setSpacing(6)

        self.btn_dls = QPushButton(i18n.t("btn_dls"))
        self.btn_dls.setObjectName("InstrumentButton")
        self.btn_dls.clicked.connect(lambda: self._emit_simple(self.run_dls_requested))

        self.btn_cd = QPushButton(i18n.t("btn_cd"))
        self.btn_cd.setObjectName("InstrumentButton")
        self.btn_cd.clicked.connect(lambda: self._emit_simple(self.run_cd_requested))

        self.btn_dsf = QPushButton(i18n.t("btn_dsf"))
        self.btn_dsf.setObjectName("DestructiveButton")
        self.btn_dsf.setToolTip("不可逆破坏性热变性扫描 (25-95°C)，调用后该样品管永久报废！")
        self.btn_dsf.clicked.connect(lambda: self._emit_simple(self.run_dsf_requested))

        self.btn_activity = QPushButton(i18n.t("btn_activity"))
        self.btn_activity.setObjectName("InstrumentButton")
        self.btn_activity.setToolTip("高负载或过激温压/pH条件会在测定过程中导致不可逆失活")
        self.btn_activity.clicked.connect(self._on_activity_clicked)

        self.btn_gcms = QPushButton(i18n.t("btn_gcms"))
        self.btn_gcms.setObjectName("NuclearButton")
        self.btn_gcms.clicked.connect(lambda: self._emit_simple(self.run_gcms_requested))

        self.btn_gamma = QPushButton(i18n.t("btn_gamma"))
        self.btn_gamma.setObjectName("NuclearButton")
        self.btn_gamma.clicked.connect(lambda: self._emit_simple(self.run_gamma_requested))

        grid.addWidget(self.btn_dls, 0, 0)
        grid.addWidget(self.btn_cd, 0, 1)
        grid.addWidget(self.btn_dsf, 1, 0)
        grid.addWidget(self.btn_activity, 1, 1)
        grid.addWidget(self.btn_gcms, 2, 0)
        grid.addWidget(self.btn_gamma, 2, 1)
        inst_layout.addLayout(grid)

        cond_row = QHBoxLayout()
        self.cond_label = QLabel(i18n.t("kinetics_cond_label"))
        cond_row.addWidget(self.cond_label)
        self.spin_conc = QDoubleSpinBox()
        self.spin_conc.setRange(0.5, 200.0)
        self.spin_conc.setValue(15.0)
        self.spin_conc.setSuffix(" mM")
        self.spin_conc.setPrefix("[S] ")

        self.spin_temp = QDoubleSpinBox()
        self.spin_temp.setRange(4.0, 95.0)
        self.spin_temp.setValue(25.0)
        self.spin_temp.setSuffix(" °C")
        self.spin_temp.setPrefix("T ")

        self.spin_ph = QDoubleSpinBox()
        self.spin_ph.setRange(1.0, 13.0)
        self.spin_ph.setSingleStep(0.2)
        self.spin_ph.setValue(7.4)
        self.spin_ph.setPrefix("pH ")

        cond_row.addWidget(self.spin_conc)
        cond_row.addWidget(self.spin_temp)
        cond_row.addWidget(self.spin_ph)
        inst_layout.addLayout(cond_row)
        self.control_tabs.addTab(inst_tab, i18n.t("tab_instruments"))

        # --- Tab 2: Free-Interaction Environment Ops (Unified Core Lab Ops) ---
        env_tab = QWidget()
        env_layout = QVBoxLayout(env_tab)
        env_layout.setContentsMargins(6, 6, 6, 6)
        env_layout.setSpacing(5)

        self.env_status_label = QLabel("当前自由交互环境: T=25.0°C | pH=7.40 | 分子: 无")
        self.env_status_label.setWordWrap(True)
        self.env_status_label.setObjectName("ScenarioBrief")
        env_layout.addWidget(self.env_status_label)

        row_tp = QHBoxLayout()
        self.env_spin_temp = QDoubleSpinBox()
        self.env_spin_temp.setRange(-20.0, 160.0)
        self.env_spin_temp.setValue(28.0)
        self.env_spin_temp.setPrefix("T ")
        self.env_spin_temp.setSuffix("°C")
        self.env_spin_ph = QDoubleSpinBox()
        self.env_spin_ph.setRange(0.0, 14.0)
        self.env_spin_ph.setSingleStep(0.2)
        self.env_spin_ph.setValue(7.4)
        self.env_spin_ph.setPrefix("pH ")
        self.btn_apply_tp = QPushButton("设温/pH")
        self.btn_apply_tp.setObjectName("SecondaryButton")
        self.btn_apply_tp.clicked.connect(
            lambda: self.env_set_temp_ph_requested.emit(
                float(self.env_spin_temp.value()), float(self.env_spin_ph.value())
            )
        )
        self.btn_revert_env = QPushButton("↺ 回归初始条件")
        self.btn_revert_env.setObjectName("DestructiveButton")
        self.btn_revert_env.clicked.connect(self.env_revert_initial_requested.emit)
        row_tp.addWidget(self.env_spin_temp)
        row_tp.addWidget(self.env_spin_ph)
        row_tp.addWidget(self.btn_apply_tp)
        row_tp.addWidget(self.btn_revert_env)
        env_layout.addLayout(row_tp)

        row_mol = QHBoxLayout()
        self.env_combo_mol = QComboBox()
        self.env_combo_mol.addItems(list_known_molecules())
        self.env_edit_custom_mol = QLineEdit()
        self.env_edit_custom_mol.setPlaceholderText("自定义化学式(可选)")
        self.env_spin_mol_dose = QDoubleSpinBox()
        self.env_spin_mol_dose.setRange(0.1, 300.0)
        self.env_spin_mol_dose.setValue(10.0)
        self.env_spin_mol_dose.setSuffix(" mM")
        self.btn_place_mol = QPushButton("放置分子")
        self.btn_place_mol.setObjectName("SecondaryButton")
        self.btn_place_mol.clicked.connect(self._on_place_mol_clicked)
        self.btn_remove_mol = QPushButton("清除")
        self.btn_remove_mol.setObjectName("SecondaryButton")
        self.btn_remove_mol.clicked.connect(self._on_remove_mol_clicked)
        row_mol.addWidget(self.env_combo_mol)
        row_mol.addWidget(self.env_edit_custom_mol)
        row_mol.addWidget(self.env_spin_mol_dose)
        row_mol.addWidget(self.btn_place_mol)
        row_mol.addWidget(self.btn_remove_mol)
        env_layout.addLayout(row_mol)

        row_src = QHBoxLayout()
        self.env_combo_src = QComboBox()
        self.env_combo_src.addItems(["proton", "neutron", "alpha", "gamma", "xray", "uv", "thz"])
        self.env_spin_src_dose = QDoubleSpinBox()
        self.env_spin_src_dose.setRange(0.5, 300.0)
        self.env_spin_src_dose.setValue(10.0)
        self.env_spin_src_dose.setPrefix("D ")
        self.env_spin_src_dur = QDoubleSpinBox()
        self.env_spin_src_dur.setRange(0.5, 500.0)
        self.env_spin_src_dur.setValue(5.0)
        self.env_spin_src_dur.setSuffix(" ns")
        self.btn_fire_src = QPushButton("施加粒子/射线")
        self.btn_fire_src.setObjectName("SecondaryButton")
        self.btn_fire_src.clicked.connect(self._on_fire_source_clicked)
        self.btn_env_delay = QPushButton("延时")
        self.btn_env_delay.setObjectName("SecondaryButton")
        self.btn_env_delay.clicked.connect(
            lambda: self.env_delay_requested.emit(float(self.env_spin_src_dur.value()))
        )
        row_src.addWidget(self.env_combo_src)
        row_src.addWidget(self.env_spin_src_dose)
        row_src.addWidget(self.env_spin_src_dur)
        row_src.addWidget(self.btn_fire_src)
        row_src.addWidget(self.btn_env_delay)
        env_layout.addLayout(row_src)

        self.control_tabs.addTab(env_tab, i18n.t("tab_free_env"))

        # --- Tab 3: Collected Multi-Cycle Task Results ---
        cyc_tab = QWidget()
        cyc_layout = QVBoxLayout(cyc_tab)
        cyc_layout.setContentsMargins(6, 6, 6, 6)
        self.cycle_report_box = QTextEdit()
        self.cycle_report_box.setReadOnly(True)
        self.cycle_report_box.setFont(QFont("Menlo", 10))
        self.cycle_report_box.setPlaceholderText("加载任务并执行各周期 Testbed 后，这里会汇总每轮成败与产物明细。")
        cyc_layout.addWidget(self.cycle_report_box)
        self.control_tabs.addTab(cyc_tab, i18n.t("tab_cycle_summary"))

        layout.addWidget(self.control_tabs)

        # Embedded 2D matplotlib chart canvas
        self.figure = Figure(figsize=(5.6, 3.3), dpi=100, facecolor="#0b111b")
        self.canvas = FigureCanvas(self.figure)
        self.ax = self.figure.add_subplot(111, facecolor="#0f172a")
        self.canvas.mpl_connect("scroll_event", self._on_2d_scroll_zoom)
        layout.addWidget(self.canvas, stretch=3)

        # Structured log output console
        self.log_header = QLabel(i18n.t("log_header"))
        self.log_header.setObjectName("MutedHint")
        layout.addWidget(self.log_header)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        font = QFont("Menlo", 10)
        font.setStyleHint(QFont.Monospace)
        self.log_box.setFont(font)
        self.log_box.setMinimumHeight(115)
        layout.addWidget(self.log_box, stretch=2)

        self._render_empty_plot()

    def retranslate_ui(self) -> None:
        self.header.setText(i18n.t("inst_header"))
        self.aliquot_label.setText(i18n.t("aliquot_label"))
        self.control_tabs.setTabText(0, i18n.t("tab_instruments"))
        self.control_tabs.setTabText(1, i18n.t("tab_free_env"))
        self.control_tabs.setTabText(2, i18n.t("tab_cycle_summary"))
        self.btn_dls.setText(i18n.t("btn_dls"))
        self.btn_cd.setText(i18n.t("btn_cd"))
        self.btn_dsf.setText(i18n.t("btn_dsf"))
        self.btn_activity.setText(i18n.t("btn_activity"))
        self.btn_gcms.setText(i18n.t("btn_gcms"))
        self.btn_gamma.setText(i18n.t("btn_gamma"))
        self.cond_label.setText(i18n.t("kinetics_cond_label"))
        self.btn_apply_tp.setText(i18n.t("btn_apply_tp"))
        self.btn_revert_env.setText(i18n.t("btn_revert_env"))
        self.btn_place_mol.setText(i18n.t("btn_place_mol"))
        self.btn_remove_mol.setText(i18n.t("btn_remove_mol"))
        self.btn_fire_src.setText(i18n.t("btn_fire_src"))
        self.btn_env_delay.setText(i18n.t("btn_env_delay"))
        self.env_edit_custom_mol.setPlaceholderText(i18n.t("custom_mol_placeholder"))
        self.log_header.setText(i18n.t("log_header"))
        self.cycle_report_box.setPlaceholderText(i18n.t("cycle_empty_hint"))

    def _on_2d_scroll_zoom(self, event) -> None:
        """Zoom 2D instrument chart smoothly around cursor position."""
        if event.inaxes != self.ax or event.xdata is None or event.ydata is None:
            return
        step = getattr(event, "step", 0)
        if step > 0 or event.button == "up":
            scale = 0.85
        elif step < 0 or event.button == "down":
            scale = 1.18
        else:
            return
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        cx, cy = float(event.xdata), float(event.ydata)
        if self.ax.get_xscale() != "log":
            self.ax.set_xlim(cx - (cx - x0) * scale, cx + (x1 - cx) * scale)
        self.ax.set_ylim(cy - (cy - y0) * scale, cy + (y1 - cy) * scale)
        self.canvas.draw_idle()

    def _on_place_mol_clicked(self) -> None:
        mol = self.env_edit_custom_mol.text().strip() or self.env_combo_mol.currentText()
        self.env_place_molecule_requested.emit(mol, float(self.env_spin_mol_dose.value()), 0.0, 0.0, 0.5)

    def _on_remove_mol_clicked(self) -> None:
        mol = self.env_edit_custom_mol.text().strip() or self.env_combo_mol.currentText()
        self.env_remove_molecule_requested.emit(mol, float(self.env_spin_mol_dose.value()), 0.0, 0.0, 0.5)

    def _on_fire_source_clicked(self) -> None:
        src = self.env_combo_src.currentText()
        dose = float(self.env_spin_src_dose.value())
        dur = float(self.env_spin_src_dur.value())
        if src in ("proton", "neutron", "alpha"):
            self.env_particle_source_requested.emit(src, dose, dur, 150.0)
        else:
            energy = 511.0 if src == "gamma" else (25.0 if src == "xray" else 0.02)
            self.env_ray_source_requested.emit(src, dose, dur, energy)

    def update_environment_summary(self, summary: Dict[str, Any]) -> None:
        mols = summary.get("molecules", {})
        mol_str = ", ".join(f"{k}={v:.2f}" for k, v in mols.items()) if mols else "无"
        self.env_status_label.setText(
            f"当前自由交互环境: T={summary.get('temp_c', 25.0):.1f}°C | "
            f"pH={summary.get('ph', 7.4):.2f} | 分子(mM): {mol_str}"
        )

    def update_cycle_report(self, summary: Optional[Dict[str, Any]]) -> None:
        if not summary or not summary.get("records"):
            self.cycle_report_box.setPlainText("尚未完成任何任务周期。")
            return
        lines = [
            f"任务: {summary['task_name']}  ({summary['completed_cycles']}/{summary['total_cycles']} 周期 | "
            f"PASS={summary['passed_cycles']}, FAIL={summary['failed_cycles']})",
            "-" * 62,
        ]
        for rec in summary["records"]:
            tag = "PASS" if rec["passed"] else "FAIL"
            lines.append(
                f"周期 {rec['cycle']} [{tag}] {rec['cycle_name']} | TB={rec['testbed']} | "
                f"样品={rec['aliquot_id']} | RMSD={rec['rmsd']}Å | 前置环境: T={rec['pre_env']['temp_c']}°C, pH={rec['pre_env']['ph']}"
            )
        self.cycle_report_box.setPlainText("\n".join(lines))

    def current_aliquot_id(self) -> str:
        data = self.aliquot_combo.currentData()
        return str(data) if data else ""

    def update_aliquot_list(self, aliquots: List[Dict[str, Any]], select_id: str = "") -> None:
        prev_id = select_id or self.current_aliquot_id()
        self._aliquot_meta: Dict[str, Dict[str, Any]] = {}
        self.aliquot_combo.blockSignals(True)
        self.aliquot_combo.clear()
        for item in aliquots:
            aid = item["aliquot_id"]
            self._aliquot_meta[aid] = item
            st = item["status"]
            if st == "TESTBED_PASSED":
                status_tag = "LOCKED: PASS"
            elif st == "TESTBED_FAILED":
                status_tag = "LOCKED: FAIL"
            elif st == "LOCKED_IN_TESTBED":
                status_tag = "LOCKED"
            elif st == "ACTIVE":
                status_tag = "ACTIVE"
            else:
                status_tag = "RUINED"
            label = f"{aid}  [{status_tag}]  {item['assembly_name']}"
            self.aliquot_combo.addItem(label, aid)

        if prev_id:
            idx = self.aliquot_combo.findData(prev_id)
            if idx >= 0:
                self.aliquot_combo.setCurrentIndex(idx)
        elif self.aliquot_combo.count() > 0:
            self.aliquot_combo.setCurrentIndex(0)

        self.aliquot_combo.blockSignals(False)
        self._update_instrument_lock_state()
        if self.aliquot_combo.count() > 0:
            self.aliquot_selected.emit(self.current_aliquot_id())

    def _update_instrument_lock_state(self) -> None:
        aid = self.current_aliquot_id()
        meta = getattr(self, "_aliquot_meta", {}).get(aid, {})
        locked = bool(meta.get("locked_in_testbed", False))
        for btn in (
            self.btn_dls,
            self.btn_cd,
            self.btn_dsf,
            self.btn_activity,
            self.btn_gcms,
            self.btn_gamma,
        ):
            btn.setEnabled(not locked)

    def _on_aliquot_changed(self, _: int) -> None:
        self._update_instrument_lock_state()
        aid = self.current_aliquot_id()
        if aid:
            self.aliquot_selected.emit(aid)

    def _emit_simple(self, signal) -> None:
        aid = self.current_aliquot_id()
        if aid:
            signal.emit(aid)
        else:
            self.append_log("⚠ 请先在左侧合成一批样品管 (Synthesize & Fold)，再运行仪器测量。", level="warn")

    def _on_activity_clicked(self) -> None:
        aid = self.current_aliquot_id()
        if aid:
            self.run_activity_requested.emit(
                aid,
                float(self.spin_conc.value()),
                float(self.spin_temp.value()),
                float(self.spin_ph.value()),
            )
        else:
            self.append_log("⚠ 请先合成样品管，再运行催化动力学测定。", level="warn")

    def _render_empty_plot(self) -> None:
        self.figure.clear()
        self.ax = self.figure.add_subplot(111, facecolor="#0f172a")
        self.ax.set_title("仪器读数曲线区 (点击上方按钮开始测量)", color="#cbd5e1", fontsize=10)
        self.ax.tick_params(colors="#64748b", labelsize=8)
        for spine in self.ax.spines.values():
            spine.set_color("#334155")
        self.ax.grid(True, color="#1e293b", linestyle="--", alpha=0.7)
        self.figure.tight_layout()
        self.canvas.draw_idle()

    def display_reading(self, reading: InstrumentReading) -> None:
        """Plot a noisy laboratory/nuclear reading and log structured metrics."""
        self.figure.clear()
        self.ax = self.figure.add_subplot(111, facecolor="#0f172a")

        palette = {
            "DLS": "#38bdf8",
            "CD": "#a78bfa",
            "DSF": "#fb923c",
            "Activity": "#34d399",
            "GC-MS": "#2dd4bf",
            "Gamma-HPGe": "#facc15",
        }
        color = palette.get(reading.instrument_name, "#38bdf8")

        if reading.plot_kind == "stem":
            self.ax.bar(
                reading.x_data,
                reading.y_data,
                width=0.65,
                color=color,
                edgecolor="#0b111b",
                alpha=0.88,
            )
        else:
            self.ax.plot(reading.x_data, reading.y_data, color=color, lw=1.8, label=reading.instrument_name)
            if reading.instrument_name in ("DLS", "Gamma-HPGe"):
                self.ax.fill_between(reading.x_data, 0, reading.y_data, color=color, alpha=0.16)

        if reading.x_scale == "log":
            self.ax.set_xscale("log")

        # Secondary derivative curve for DSF melting
        if reading.secondary_y_data is not None:
            ax2 = self.ax.twinx()
            ax2.plot(
                reading.x_data,
                reading.secondary_y_data,
                color="#f43f5e",
                lw=1.3,
                ls="--",
                alpha=0.85,
                label="dF/dT",
            )
            ax2.set_ylabel(reading.secondary_y_label, color="#fda4af", fontsize=8)
            ax2.tick_params(axis="y", colors="#fda4af", labelsize=8)
            for spine in ax2.spines.values():
                spine.set_color("#334155")

        # Reference vertical lines for key spectral landmarks
        if reading.instrument_name == "Gamma-HPGe":
            self.ax.axvline(511.0, color="#ef4444", ls=":", lw=1.2, alpha=0.85)
        elif reading.instrument_name == "CD":
            self.ax.axhline(0.0, color="#475569", ls="-", lw=0.9)
            self.ax.axvline(208.0, color="#475569", ls=":", lw=0.9)
            self.ax.axvline(222.0, color="#475569", ls=":", lw=0.9)

        for ann in reading.annotations:
            self.ax.annotate(
                ann["text"],
                xy=(ann["x"], ann["y"]),
                xytext=(6, 10),
                textcoords="offset points",
                color="#f8fafc",
                fontsize=8,
                fontweight="bold",
                arrowprops={"arrowstyle": "->", "color": "#94a3b8", "lw": 0.9},
            )

        self.ax.set_title(reading.title, color="#f1f5f9", fontsize=10, fontweight="bold", pad=8)
        self.ax.set_xlabel(reading.x_label, color="#cbd5e1", fontsize=8.5)
        self.ax.set_ylabel(reading.y_label, color="#cbd5e1", fontsize=8.5)
        self.ax.tick_params(colors="#94a3b8", labelsize=8)
        for spine in self.ax.spines.values():
            spine.set_color("#334155")
        self.ax.grid(True, color="#1e293b", linestyle="--", alpha=0.65)
        self.figure.tight_layout()
        self.canvas.draw_idle()

        level = "warn" if reading.aliquot_status_after == "RUINED" else "info"
        self.append_log(reading.log_message, level=level)

    def append_log(self, message: str, level: str = "info") -> None:
        colors = {
            "info": "#e2e8f0",
            "ok": "#34d399",
            "warn": "#fbbf24",
            "error": "#f87171",
        }
        c = colors.get(level, "#e2e8f0")
        self.log_box.append(f'<span style="color:{c};">{message}</span>')
        sb = self.log_box.verticalScrollBar()
        sb.setValue(sb.maximum())

    def clear_display(self) -> None:
        self.aliquot_combo.clear()
        self._render_empty_plot()
        self.log_box.clear()
