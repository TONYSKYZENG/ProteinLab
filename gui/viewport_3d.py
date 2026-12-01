"""Middle panel: 3D matplotlib conformation viewport, physical clock, and optional Debug HUD."""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.physics_engine import VisualSnapshot

# Periodic table visual styling for heavy catalytic & actinide clusters
ELEMENT_COLORS: Dict[str, str] = {
    "Os": "#38bdf8",
    "Ir": "#a78bfa",
    "W": "#60a5fa",
    "Mn": "#f472b6",
    "Fe": "#fb923c",
    "Ca": "#fde047",
    "Gd": "#2dd4bf",
    "Lu": "#34d399",
    "Th": "#f43f5e",
    "U": "#ef4444",
    "Ru": "#818cf8",
    "Pt": "#cbd5e1",
    "S": "#facc15",
    "O": "#ef4444",
    "H": "#f8fafc",
}

ROLE_COLORS: Dict[str, str] = {
    "stage1_planar_clamp": "#38bdf8",
    "stage2_c3_chuck": "#c084fc",
    "catalytic_pocket": "#34d399",
    "shield_shell": "#fbbf24",
    "scaffold": "#60a5fa",
}


def format_sim_time(sim_time_fs: float) -> str:
    """Format simulation clock across fs / ps / ns / us scales cleanly."""
    if sim_time_fs < 1e3:
        return f"{sim_time_fs:.1f} fs"
    if sim_time_fs < 1e6:
        return f"{sim_time_fs / 1e3:.3f} ps"
    if sim_time_fs < 1e9:
        return f"{sim_time_fs / 1e6:.4f} ns"
    return f"{sim_time_fs / 1e9:.4f} µs"


class _StatusLED(QLabel):
    """Compact colored indicator pill for Debug ground-truth display."""

    def __init__(self, label: str, parent: QWidget = None) -> None:
        super().__init__(label, parent)
        self._label = label
        self.setAlignment(Qt.AlignCenter)
        self.set_state(False, "#334155")

    def set_state(self, active: bool, active_color: str) -> None:
        bg = active_color if active else "#1e293b"
        fg = "#0b1120" if active else "#64748b"
        border = active_color if active else "#334155"
        self.setStyleSheet(
            f"QLabel {{ background: {bg}; color: {fg}; border: 1px solid {border}; "
            f"border-radius: 9px; padding: 2px 8px; font-weight: bold; font-size: 11px; }}"
        )


class Viewport3DPanel(QWidget):
    """Middle column widget: Pause-on-Thought status HUD + 3D Axes3D conformational canvas."""

    debug_toggled = pyqtSignal(bool)

    def __init__(self, parent: QWidget = None) -> None:
        super().__init__(parent)
        self._show_labels = True
        self._last_snapshot: Optional[VisualSnapshot] = None
        self._last_title: str = "等待投料合成 (Awaiting Synthesis)"
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 10, 8, 10)
        layout.setSpacing(8)

        # Top telemetry bar
        top_frame = QFrame()
        top_frame.setObjectName("StatusBarFrame")
        top_layout = QVBoxLayout(top_frame)
        top_layout.setContentsMargins(10, 8, 10, 8)
        top_layout.setSpacing(6)

        row1 = QHBoxLayout()
        self.clock_label = QLabel("物理时钟: 0.0 fs  [PAUSED ON THOUGHT]")
        self.clock_label.setObjectName("ClockBadge")
        self.budget_label = QLabel("剩余批次: 5/5 | 可用样品管: 0")
        self.budget_label.setObjectName("BudgetBadge")
        self.debug_checkbox = QCheckBox("Debug 真值透视")
        self.debug_checkbox.setChecked(False)
        self.debug_checkbox.toggled.connect(self._on_debug_toggled)

        row1.addWidget(self.clock_label)
        row1.addStretch()
        row1.addWidget(self.budget_label)
        row1.addSpacing(8)
        row1.addWidget(self.debug_checkbox)
        top_layout.addLayout(row1)

        # Debug Ground-Truth panel (STRICTLY HIDDEN until Debug checkbox enabled)
        self.debug_panel = QFrame()
        self.debug_panel.setObjectName("DebugFrame")
        dbg_layout = QVBoxLayout(self.debug_panel)
        dbg_layout.setContentsMargins(8, 6, 8, 6)
        dbg_layout.setSpacing(4)

        led_row = QHBoxLayout()
        self.led_folded = _StatusLED("FOLDED")
        self.led_agg = _StatusLED("AGGREGATED")
        self.led_ox = _StatusLED("OXIDIZED")
        self.led_carb = _StatusLED("CARBONIZED")
        self.led_gt = _StatusLED("GT_SUCCESS")
        for led in (self.led_folded, self.led_agg, self.led_ox, self.led_carb, self.led_gt):
            led_row.addWidget(led)
        led_row.addStretch()
        dbg_layout.addLayout(led_row)

        self.debug_metrics_label = QLabel("Debug 真值未激活。")
        self.debug_metrics_label.setWordWrap(True)
        self.debug_metrics_label.setObjectName("DebugMetrics")
        dbg_layout.addWidget(self.debug_metrics_label)

        self.debug_panel.setVisible(False)
        top_layout.addWidget(self.debug_panel)
        layout.addWidget(top_frame)

        # Embedded matplotlib 3D canvas
        self.figure = Figure(figsize=(6.4, 5.8), dpi=100, facecolor="#0b111b")
        self.canvas = FigureCanvas(self.figure)
        self.ax = self.figure.add_subplot(111, projection="3d", facecolor="#0b111b")
        layout.addWidget(self.canvas, stretch=1)

        # Bottom 3D view controls
        ctrl_row = QHBoxLayout()
        self.mode_badge = QLabel("3D 空间构象视口 · 拖拽旋转 / 滚轮缩放")
        self.mode_badge.setObjectName("MutedHint")
        self.btn_toggle_labels = QPushButton("切换原子标签")
        self.btn_toggle_labels.setObjectName("SecondaryButton")
        self.btn_toggle_labels.clicked.connect(self._toggle_labels)
        self.btn_reset_view = QPushButton("重置视角")
        self.btn_reset_view.setObjectName("SecondaryButton")
        self.btn_reset_view.clicked.connect(self._reset_camera)
        ctrl_row.addWidget(self.mode_badge)
        ctrl_row.addStretch()
        ctrl_row.addWidget(self.btn_toggle_labels)
        ctrl_row.addWidget(self.btn_reset_view)
        layout.addLayout(ctrl_row)

        self._render_empty_scene()

    def _on_debug_toggled(self, checked: bool) -> None:
        self.debug_panel.setVisible(checked)
        self.debug_toggled.emit(checked)

    def _toggle_labels(self) -> None:
        self._show_labels = not self._show_labels
        if self._last_snapshot is not None:
            self.render_snapshot(self._last_snapshot, self._last_title)

    def _reset_camera(self) -> None:
        self.ax.view_init(elev=22, azim=-55)
        self.canvas.draw_idle()

    def update_status_bar(
        self,
        sim_time_fs: float,
        remaining_batches: int,
        max_batches: int,
        available_aliquots: int,
    ) -> None:
        self.clock_label.setText(
            f"物理时钟: {format_sim_time(sim_time_fs)}  [PAUSED ON THOUGHT]"
        )
        self.budget_label.setText(
            f"剩余批次: {remaining_batches}/{max_batches} | 可用样品管: {available_aliquots}"
        )

    def update_debug_ground_truth(self, gt: Optional[Dict[str, Any]]) -> None:
        if gt is None:
            self.led_folded.set_state(False, "#10b981")
            self.led_agg.set_state(False, "#ef4444")
            self.led_ox.set_state(False, "#f59e0b")
            self.led_carb.set_state(False, "#f43f5e")
            self.led_gt.set_state(False, "#22c55e")
            self.debug_metrics_label.setText("当前无选中样品管。")
            return

        self.led_folded.set_state(bool(gt["is_folded"]), "#10b981")
        self.led_agg.set_state(bool(gt["is_aggregated"]), "#ef4444")
        self.led_ox.set_state(bool(gt["is_oxidized"]), "#f59e0b")
        self.led_carb.set_state(bool(gt["is_carbonized"]), "#e11d48")
        self.led_gt.set_state(bool(gt["gt_success"]), "#22c55e")

        line1 = (
            f"ΔG={gt['delta_g_kcal']:+.2f} kcal/mol | RMSD={gt['rmsd_angstrom']:.2f} Å | "
            f"Tm={gt['apparent_tm_c']:.1f}°C | O-H BO={gt['oh_bond_order']:.3f} ({gt['qm_backend']})"
        )
        line2 = (
            f"O2={gt['o2_evolution_rate']:.1f} µmol/min | O*={gt['o_radical_load']:.2f} "
            f"(OxDmg={gt['oxidation_damage']:.2f}) | Nest={gt['tweezer_alignment_score']:.2f} | "
            f"Triplet={gt['triplet_survival']:.2f} | PhaseLock={gt['phase_lock_factor']:.2f}"
        )
        line3 = (
            f"QuTiP Overlap={gt['wavepacket_overlap']:.3f} (Δx={gt['position_uncertainty_fm']:.0f} fm) | "
            f"Ue={gt['electron_screening_ev']:.0f} eV | 511keV={gt['gamma_511kev_cps']:.1f} cps | "
            f"RadDmg={gt['radiation_damage']:.2f}"
        )
        reasons = ""
        if gt["failure_reasons"]:
            reasons = "\n⚠ 失效原因: " + "; ".join(gt["failure_reasons"][-2:])
        self.debug_metrics_label.setText(f"{line1}\n{line2}\n{line3}{reasons}")

    def _style_3d_axes(self, title: str) -> None:
        self.ax.set_facecolor("#0b111b")
        self.ax.set_title(title, color="#e2e8f0", fontsize=11, pad=10, fontweight="bold")
        self.ax.set_xlabel("X (Å)", color="#94a3b8", fontsize=9)
        self.ax.set_ylabel("Y (Å)", color="#94a3b8", fontsize=9)
        self.ax.set_zlabel("Z (Å)", color="#94a3b8", fontsize=9)
        self.ax.tick_params(colors="#64748b", labelsize=8)
        for axis in (self.ax.xaxis, self.ax.yaxis, self.ax.zaxis):
            axis.pane.fill = True
            axis.pane.set_facecolor((0.06, 0.09, 0.14, 0.9))
            axis.pane.set_edgecolor((0.15, 0.22, 0.32, 0.45))

    def _render_empty_scene(self) -> None:
        self.ax.clear()
        self._style_3d_axes("ProteinLab 3D 构象视口 — 点击左侧 [解析并投料合成] 启动仿真")
        self.ax.set_xlim(-12, 12)
        self.ax.set_ylim(-12, 12)
        self.ax.set_zlim(-12, 12)
        self.ax.view_init(elev=22, azim=-55)
        self.canvas.draw_idle()

    def render_snapshot(self, snapshot: Optional[VisualSnapshot], title: str = "") -> None:
        if snapshot is None:
            self._last_snapshot = None
            self._render_empty_scene()
            return

        # Preserve user's camera angle across updates
        elev = getattr(self.ax, "elev", 22)
        azim = getattr(self.ax, "azim", -55)

        self._last_snapshot = snapshot
        self._last_title = title
        self.ax.clear()

        mode = snapshot.visual_mode
        mode_banners = {
            "folded": ("正常折叠 / 活性构象", "#10b981"),
            "aggregated": ("[警告] 不可逆团聚沉淀 (PRECIPITATED)", "#ef4444"),
            "oxidized": ("[警告] 不可逆氧化解体 (O* OXIDIZED)", "#f59e0b"),
            "carbonized": ("[辐射] 不可逆辐射碳化崩解 (CARBONIZED)", "#f43f5e"),
            "ruined": ("[销毁] 样品已销毁变性 (RUINED)", "#94a3b8"),
        }
        banner_text, banner_color = mode_banners.get(mode, ("3D 构象", "#e2e8f0"))
        self._style_3d_axes(f"{title}  |  {banner_text}")
        self.ax.title.set_color(banner_color)

        all_pts = []

        # 1) Render Peptide Domain Backbones
        for dom in snapshot.domain_backbones:
            coords = dom["coords"]
            if len(coords) == 0:
                continue
            all_pts.append(coords)

            if mode == "aggregated":
                line_color = "#dc2626"
                alpha = 0.85
                lw = 2.6
            elif mode == "oxidized":
                line_color = "#d97706"
                alpha = 0.72
                lw = 1.6
            elif mode == "carbonized":
                line_color = "#1f2937"
                alpha = 0.90
                lw = 1.5
            elif mode == "ruined":
                line_color = "#64748b"
                alpha = 0.55
                lw = 1.5
            else:
                line_color = ROLE_COLORS.get(dom["role"], "#60a5fa")
                alpha = 0.88
                lw = 2.3

            if mode in ("oxidized", "carbonized"):
                # Draw fragmented chain segments to depict scission / shattering
                step = 5
                for k in range(0, len(coords) - 1, step):
                    seg = coords[k : k + step - 1]
                    if len(seg) >= 2:
                        self.ax.plot(seg[:, 0], seg[:, 1], seg[:, 2], color=line_color, lw=lw, alpha=alpha)
                self.ax.scatter(
                    coords[:, 0], coords[:, 1], coords[:, 2],
                    c=line_color, s=26, edgecolors="#000000" if mode == "carbonized" else "#78350f", alpha=0.85
                )
            else:
                self.ax.plot(
                    coords[:, 0], coords[:, 1], coords[:, 2],
                    color=line_color, lw=lw, alpha=alpha, label=dom["name"]
                )
                self.ax.scatter(
                    coords[:, 0], coords[:, 1], coords[:, 2],
                    c=line_color, s=18, alpha=0.75
                )

            # Thio (S) and Calcification (Ca) reinforcement markers
            if mode == "folded":
                thio = dom["thio_coords"]
                if len(thio) > 0:
                    self.ax.scatter(
                        thio[:, 0], thio[:, 1], thio[:, 2],
                        c="#facc15", s=55, marker="D", edgecolors="#0f172a", zorder=5
                    )
                calc = dom["calc_coords"]
                if len(calc) > 0:
                    self.ax.scatter(
                        calc[:, 0], calc[:, 1], calc[:, 2],
                        c="#e2e8f0", s=52, marker="^", edgecolors="#0f172a", zorder=5
                    )

        # 2) Render Heavy Metal / Actinide Clusters + Coordination Cage Edges
        for cl in snapshot.metal_clusters:
            coords = cl["coords"]
            if len(coords) == 0:
                continue
            all_pts.append(coords)

            # Draw cluster coordination bonds / jaw wireframe
            n_at = len(coords)
            bond_color = (
                "#ef4444" if mode == "aggregated"
                else "#374151" if mode == "carbonized"
                else "#38bdf8" if cl["stage"] == 1
                else "#f472b6"
            )
            for i in range(n_at):
                for j in range(i + 1, n_at):
                    self.ax.plot(
                        [coords[i, 0], coords[j, 0]],
                        [coords[i, 1], coords[j, 1]],
                        [coords[i, 2], coords[j, 2]],
                        color=bond_color,
                        lw=1.8 if mode == "folded" else 1.0,
                        ls="-" if cl["stage"] == 1 else "--",
                        alpha=0.78,
                    )

            for sym, pos in zip(cl["elements"], coords):
                c = (
                    "#991b1b" if mode == "aggregated"
                    else "#111827" if mode == "carbonized"
                    else ELEMENT_COLORS.get(sym, "#fbbf24")
                )
                edge = "#f43f5e" if mode == "carbonized" else "#f8fafc"
                self.ax.scatter(
                    [pos[0]], [pos[1]], [pos[2]],
                    c=c, s=165 if cl["stage"] == 2 else 140, edgecolors=edge, linewidths=1.1, zorder=8
                )
                if self._show_labels:
                    self.ax.text(
                        pos[0], pos[1], pos[2] + 0.65, sym,
                        color="#f8fafc" if mode != "carbonized" else "#f87171",
                        fontsize=8, fontweight="bold", ha="center"
                    )

        # 3) Render Focal H2O / Di-proton Target & Radiation/Radical Effects
        if snapshot.water_coords is not None and len(snapshot.water_coords) == 3 and mode == "folded":
            wc = snapshot.water_coords
            all_pts.append(wc)
            self.ax.plot([wc[0, 0], wc[1, 0]], [wc[0, 1], wc[1, 1]], [wc[0, 2], wc[1, 2]], color="#e2e8f0", lw=1.6)
            self.ax.plot([wc[0, 0], wc[2, 0]], [wc[0, 1], wc[2, 1]], [wc[0, 2], wc[2, 2]], color="#e2e8f0", lw=1.6)
            self.ax.scatter([wc[0, 0]], [wc[0, 1]], [wc[0, 2]], c="#ef4444", s=65, zorder=9)
            self.ax.scatter(wc[1:, 0], wc[1:, 1], wc[1:, 2], c="#f8fafc", s=38, zorder=9)

            # 511 keV gamma / fusion focal glow
            if snapshot.gamma_flash_intensity > 0.12:
                center = np.mean(wc[1:], axis=0)
                self.ax.scatter(
                    [center[0]], [center[1]], [center[2]],
                    c="#fef08a", s=350 * snapshot.gamma_flash_intensity + 90,
                    alpha=0.35 + 0.35 * snapshot.gamma_flash_intensity, marker="*", zorder=10
                )

            # Exhaust channel vectors
            for ev in snapshot.exhaust_vectors:
                if ev.get("enabled"):
                    o = ev["origin"]
                    d = ev["direction"] * 3.8
                    self.ax.quiver(
                        o[0], o[1], o[2], d[0], d[1], d[2],
                        color="#2dd4bf", alpha=0.65, linewidth=1.4, arrow_length_ratio=0.3
                    )

        if mode == "carbonized":
            # Dramatic red 511 keV gamma burst spikes in carbonized debris
            self.ax.scatter([0.0], [0.0], [1.0], c="#ef4444", s=340, marker="*", alpha=0.85, zorder=10)

        # Auto-scale cube cleanly around all coordinates
        if all_pts:
            stacked = np.vstack(all_pts)
            center = np.mean(stacked, axis=0)
            span = max(10.0, float(np.max(np.ptp(stacked, axis=0))) * 0.62)
            self.ax.set_xlim(center[0] - span, center[0] + span)
            self.ax.set_ylim(center[1] - span, center[1] + span)
            self.ax.set_zlim(center[2] - span, center[2] + span)

        self.ax.view_init(elev=elev, azim=azim)
        self.canvas.draw_idle()
