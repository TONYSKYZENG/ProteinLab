"""Middle panel: 3D matplotlib conformation viewport, physical clock, and optional Debug HUD."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from ase.data import atomic_masses, atomic_numbers, covalent_radii
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d import proj3d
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
from lib.amino_acids import AMINO_ACIDS
from localization import i18n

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
        self._zoom_factor = 1.0
        self._last_snapshot: Optional[VisualSnapshot] = None
        self._last_title: str = "等待投料合成 (Awaiting Synthesis)"
        self._pickable_atoms: List[Dict[str, Any]] = []
        self._pickable_bonds: List[Dict[str, Any]] = []
        self._selected_pick: Optional[Dict[str, Any]] = None
        self._press_xy: Optional[Tuple[float, float]] = None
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
        self.debug_checkbox = QCheckBox(i18n.t("debug_chk"))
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
        self.canvas.setFocusPolicy(Qt.StrongFocus)
        self.ax = self.figure.add_subplot(111, projection="3d", facecolor="#0b111b")
        self.canvas.mpl_connect("scroll_event", self._on_scroll_zoom)
        self.canvas.mpl_connect("button_press_event", self._on_mouse_press)
        self.canvas.mpl_connect("button_release_event", self._on_mouse_release)
        layout.addWidget(self.canvas, stretch=1)

        # Atom / Chemical Bond detail inspector card
        self.selection_info_label = QLabel(i18n.t("pick_hint"))
        self.selection_info_label.setWordWrap(True)
        self.selection_info_label.setObjectName("ScenarioBrief")
        self.selection_info_label.setMinimumHeight(46)
        layout.addWidget(self.selection_info_label)

        # Bottom 3D view controls
        ctrl_row = QHBoxLayout()
        self.mode_badge = QLabel(i18n.t("view_hint"))
        self.mode_badge.setObjectName("MutedHint")
        self.btn_toggle_labels = QPushButton(i18n.t("toggle_labels_btn"))
        self.btn_toggle_labels.setObjectName("SecondaryButton")
        self.btn_toggle_labels.clicked.connect(self._toggle_labels)
        self.btn_reset_view = QPushButton(i18n.t("reset_view_btn"))
        self.btn_reset_view.setObjectName("SecondaryButton")
        self.btn_reset_view.clicked.connect(self._reset_camera)
        ctrl_row.addWidget(self.mode_badge)
        ctrl_row.addStretch()
        ctrl_row.addWidget(self.btn_toggle_labels)
        ctrl_row.addWidget(self.btn_reset_view)
        layout.addLayout(ctrl_row)

        self._render_empty_scene()

    def retranslate_ui(self) -> None:
        self.debug_checkbox.setText(i18n.t("debug_chk"))
        self.mode_badge.setText(i18n.t("view_hint"))
        self.btn_toggle_labels.setText(i18n.t("toggle_labels_btn"))
        self.btn_reset_view.setText(i18n.t("reset_view_btn"))
        if self._selected_pick is None:
            self.selection_info_label.setText(i18n.t("pick_hint"))
        else:
            self._display_pick_info(self._selected_pick)
        if self._last_snapshot is None:
            self._render_empty_scene()
        else:
            self.render_snapshot(self._last_snapshot, self._last_title)

    def _on_debug_toggled(self, checked: bool) -> None:
        self.debug_panel.setVisible(checked)
        self.debug_toggled.emit(checked)

    def _toggle_labels(self) -> None:
        self._show_labels = not self._show_labels
        if self._last_snapshot is not None:
            self.render_snapshot(self._last_snapshot, self._last_title)

    def _on_scroll_zoom(self, event) -> None:
        """Zoom 3D camera smoothly in/out around current axis center on mouse wheel scroll."""
        if event.inaxes != self.ax:
            return
        step = getattr(event, "step", 0)
        if step > 0 or event.button == "up":
            scale = 0.88
        elif step < 0 or event.button == "down":
            scale = 1.13
        else:
            return

        new_zoom = float(np.clip(self._zoom_factor * scale, 0.15, 4.5))
        eff_scale = new_zoom / max(1e-6, self._zoom_factor)
        self._zoom_factor = new_zoom

        for getter, setter in (
            (self.ax.get_xlim3d, self.ax.set_xlim3d),
            (self.ax.get_ylim3d, self.ax.set_ylim3d),
            (self.ax.get_zlim3d, self.ax.set_zlim3d),
        ):
            lo, hi = getter()
            mid = 0.5 * (lo + hi)
            half = 0.5 * (hi - lo) * eff_scale
            setter(mid - half, mid + half)

        self.canvas.draw_idle()

    # ------------------------------------------------------------------
    # 3D Atom & Chemical Bond Click Picking
    # ------------------------------------------------------------------

    def _on_mouse_press(self, event) -> None:
        if event.button == 1 and event.x is not None and event.y is not None:
            self._press_xy = (float(event.x), float(event.y))

    def _on_mouse_release(self, event) -> None:
        if event.button != 1 or self._press_xy is None or event.x is None or event.y is None:
            self._press_xy = None
            return
        dx = float(event.x) - self._press_xy[0]
        dy = float(event.y) - self._press_xy[1]
        self._press_xy = None
        # Ignore drag-rotation gestures (> 5 px movement)
        if math.hypot(dx, dy) > 5.0:
            return
        if event.inaxes != self.ax or (not self._pickable_atoms and not self._pickable_bonds):
            return
        self.pick_at_pixel(float(event.x), float(event.y))

    def _project_point_to_pixel(self, pos: Tuple[float, float, float]) -> Tuple[float, float]:
        x2, y2, _ = proj3d.proj_transform(pos[0], pos[1], pos[2], self.ax.get_proj())
        px, py = self.ax.transData.transform((x2, y2))
        return float(px), float(py)

    @staticmethod
    def _point_to_segment_dist(
        px: float, py: float, ax: float, ay: float, bx: float, by: float
    ) -> float:
        vx, vy = bx - ax, by - ay
        wx, wy = px - ax, py - ay
        seg_len2 = vx * vx + vy * vy
        if seg_len2 < 1e-6:
            return math.hypot(wx, wy)
        t = max(0.0, min(1.0, (wx * vx + wy * vy) / seg_len2))
        proj_x = ax + t * vx
        proj_y = ay + t * vy
        return math.hypot(px - proj_x, py - proj_y)

    def pick_at_pixel(self, px: float, py: float) -> Optional[Dict[str, Any]]:
        """Find nearest 3D atom or chemical bond at canvas pixel `(px, py)` and show details."""
        best_atom: Optional[Tuple[float, Dict[str, Any]]] = None
        for atom in self._pickable_atoms:
            ax, ay = self._project_point_to_pixel(atom["pos"])
            d = math.hypot(px - ax, py - ay)
            if d <= 16.0 and (best_atom is None or d < best_atom[0]):
                best_atom = (d, atom)

        best_bond: Optional[Tuple[float, Dict[str, Any]]] = None
        for bond in self._pickable_bonds:
            ax, ay = self._project_point_to_pixel(bond["p1"])
            bx, by = self._project_point_to_pixel(bond["p2"])
            d = self._point_to_segment_dist(px, py, ax, ay, bx, by)
            if d <= 11.0 and (best_bond is None or d < best_bond[0]):
                best_bond = (d, bond)

        chosen: Optional[Dict[str, Any]] = None
        if best_atom is not None and (best_bond is None or best_atom[0] <= best_bond[0] + 4.0):
            chosen = best_atom[1]
        elif best_bond is not None:
            chosen = best_bond[1]

        self._selected_pick = chosen
        self._display_pick_info(chosen)
        if self._last_snapshot is not None:
            self.render_snapshot(self._last_snapshot, self._last_title)
        return chosen

    def _display_pick_info(self, pick: Optional[Dict[str, Any]]) -> None:
        if pick is None:
            self.selection_info_label.setText(i18n.t("pick_none"))
            return
        is_en = i18n.get_language() == "en_US"
        if pick["kind"] == "atom":
            sym = pick["element"]
            z = atomic_numbers.get(sym, 0)
            mass = round(float(atomic_masses[z]), 3) if z else 0.0
            cov_r = round(float(covalent_radii[z]), 3) if z else 0.0
            p = pick["pos"]
            pos_str = f"({p[0]:.2f}, {p[1]:.2f}, {p[2]:.2f}) Å"
            if pick["group"] == "cluster":
                if is_en:
                    txt = (
                        f"[Atom] {sym} (Z={z}, Mass={mass} Da, r_cov={cov_r} Å) | "
                        f"Cluster: {pick['owner']} (Stage {pick['stage']}, {pick['geometry']}) | Pos: {pos_str}"
                    )
                else:
                    txt = (
                        f"[原子] {sym} (原子序数 Z={z}, 质量={mass} Da, 共价半径={cov_r} Å) | "
                        f"所属金属簇: {pick['owner']} (第{pick['stage']}级, {pick['geometry']}) | 坐标: {pos_str}"
                    )
            elif pick["group"] == "water":
                if is_en:
                    txt = f"[Substrate Atom] {sym} (Z={z}, Mass={mass} Da) | Molecule: H2O ({pick['label']}) | Pos: {pos_str}"
                else:
                    txt = f"[底物原子] {sym} (Z={z}, 质量={mass} Da) | 所属分子: H2O ({pick['label']}) | 坐标: {pos_str}"
            else:
                aa = pick.get("aa", "?")
                aa_info = AMINO_ACIDS.get(aa, {})
                aa_name = aa_info.get("name_en" if is_en else "name_zh", aa)
                aa3 = aa_info.get("code3", aa)
                if is_en:
                    txt = (
                        f"[Backbone Residue] {aa3} ({aa}, {aa_name}) #{pick['res_idx']} | "
                        f"Domain: {pick['owner']} ({pick['role']}) | Pos: {pos_str}"
                    )
                else:
                    txt = (
                        f"[多肽骨架残基] {aa3} ({aa}, {aa_name}) 第{pick['res_idx']}位 | "
                        f"结构域: {pick['owner']} ({pick['role']}) | 坐标: {pos_str}"
                    )
            self.selection_info_label.setText(txt)
        else:
            # Bond details
            d_val = pick["length"]
            eq_val = pick["eq_length"]
            if is_en:
                txt = (
                    f"[Chemical Bond] {pick['bond_type']} | {pick['pair']} | "
                    f"Length: {d_val:.3f} Å (Ref/CovSum: {eq_val:.3f} Å) | Owner: {pick['owner']}"
                )
            else:
                txt = (
                    f"[化学键] {pick['bond_type']} | {pick['pair']} | "
                    f"键长: {d_val:.3f} Å (参考/共价和: {eq_val:.3f} Å) | 所属: {pick['owner']}"
                )
            self.selection_info_label.setText(txt)

    def _reset_camera(self) -> None:
        self._zoom_factor = 1.0
        self.ax.view_init(elev=22, azim=-55)
        if self._last_snapshot is not None:
            self.render_snapshot(self._last_snapshot, self._last_title)
        else:
            self.ax.set_xlim(-12, 12)
            self.ax.set_ylim(-12, 12)
            self.ax.set_zlim(-12, 12)
            self.canvas.draw_idle()

    def update_status_bar(
        self,
        sim_time_fs: float,
        remaining_batches: int,
        max_batches: int,
        available_aliquots: int,
    ) -> None:
        self.clock_label.setText(
            f"{i18n.t('clock_prefix')} {format_sim_time(sim_time_fs)}  {i18n.t('clock_paused_thought')}"
        )
        self.budget_label.setText(
            i18n.t("budget_fmt", rem=remaining_batches, max=max_batches, avail=available_aliquots)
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
        self._style_3d_axes(i18n.t("empty_3d_title"))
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
        self._pickable_atoms = []
        self._pickable_bonds = []
        self.ax.clear()

        mode = snapshot.visual_mode
        mode_banners = {
            "folded": (i18n.t("mode_folded"), "#10b981"),
            "aggregated": (i18n.t("mode_aggregated"), "#ef4444"),
            "oxidized": (i18n.t("mode_oxidized"), "#f59e0b"),
            "carbonized": (i18n.t("mode_carbonized"), "#f43f5e"),
            "ruined": (i18n.t("mode_ruined"), "#94a3b8"),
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

            seq = dom.get("sequence", "")
            for r_i, pt in enumerate(coords):
                aa = seq[r_i] if r_i < len(seq) else "?"
                self._pickable_atoms.append(
                    {
                        "kind": "atom",
                        "group": "backbone",
                        "element": "C",
                        "aa": aa,
                        "res_idx": r_i + 1,
                        "owner": dom["name"],
                        "role": dom["role"],
                        "pos": (float(pt[0]), float(pt[1]), float(pt[2])),
                    }
                )
                if r_i + 1 < len(coords):
                    pt2 = coords[r_i + 1]
                    blen = float(np.linalg.norm(pt2 - pt))
                    self._pickable_bonds.append(
                        {
                            "kind": "bond",
                            "bond_type": "Peptide Backbone (Cα-Cα)",
                            "pair": f"{seq[r_i] if r_i < len(seq) else '?'}{r_i+1} — {seq[r_i+1] if r_i+1 < len(seq) else '?'}{r_i+2}",
                            "owner": dom["name"],
                            "length": blen,
                            "eq_length": 3.8,
                            "p1": (float(pt[0]), float(pt[1]), float(pt[2])),
                            "p2": (float(pt2[0]), float(pt2[1]), float(pt2[2])),
                        }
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
                    s1, s2 = cl["elements"][i], cl["elements"][j]
                    r1 = float(covalent_radii[atomic_numbers.get(s1, 6)])
                    r2 = float(covalent_radii[atomic_numbers.get(s2, 6)])
                    self._pickable_bonds.append(
                        {
                            "kind": "bond",
                            "bond_type": "Metal Cluster Coordination",
                            "pair": f"{s1}#{i+1} — {s2}#{j+1}",
                            "owner": cl["name"],
                            "length": float(np.linalg.norm(coords[j] - coords[i])),
                            "eq_length": r1 + r2,
                            "p1": (float(coords[i, 0]), float(coords[i, 1]), float(coords[i, 2])),
                            "p2": (float(coords[j, 0]), float(coords[j, 1]), float(coords[j, 2])),
                        }
                    )

            for idx_a, (sym, pos) in enumerate(zip(cl["elements"], coords)):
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
                self._pickable_atoms.append(
                    {
                        "kind": "atom",
                        "group": "cluster",
                        "element": sym,
                        "owner": cl["name"],
                        "stage": cl["stage"],
                        "geometry": cl["geometry"],
                        "pos": (float(pos[0]), float(pos[1]), float(pos[2])),
                    }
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
            for w_idx, (w_sym, w_lbl) in enumerate((("O", "O-center"), ("H", "H1"), ("H", "H2"))):
                self._pickable_atoms.append(
                    {
                        "kind": "atom",
                        "group": "water",
                        "element": w_sym,
                        "label": w_lbl,
                        "pos": (float(wc[w_idx, 0]), float(wc[w_idx, 1]), float(wc[w_idx, 2])),
                    }
                )
            for h_i in (1, 2):
                self._pickable_bonds.append(
                    {
                        "kind": "bond",
                        "bond_type": "Substrate O-H Covalent Bond",
                        "pair": f"O — H{h_i}",
                        "owner": "H2O Substrate",
                        "length": float(np.linalg.norm(wc[h_i] - wc[0])),
                        "eq_length": 0.96,
                        "p1": (float(wc[0, 0]), float(wc[0, 1]), float(wc[0, 2])),
                        "p2": (float(wc[h_i, 0]), float(wc[h_i, 1]), float(wc[h_i, 2])),
                    }
                )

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

        # Auto-scale cube cleanly around all coordinates, preserving user wheel zoom
        if all_pts:
            stacked = np.vstack(all_pts)
            center = np.mean(stacked, axis=0)
            span = max(10.0, float(np.max(np.ptp(stacked, axis=0))) * 0.62) * self._zoom_factor
            self.ax.set_xlim(center[0] - span, center[0] + span)
            self.ax.set_ylim(center[1] - span, center[1] + span)
            self.ax.set_zlim(center[2] - span, center[2] + span)

        # Highlight selected atom or chemical bond
        if self._selected_pick is not None:
            if self._selected_pick["kind"] == "atom":
                sp = self._selected_pick["pos"]
                self.ax.scatter([sp[0]], [sp[1]], [sp[2]], c="none", s=340, edgecolors="#fde047", linewidths=2.4, zorder=12)
            elif self._selected_pick["kind"] == "bond":
                p1, p2 = self._selected_pick["p1"], self._selected_pick["p2"]
                self.ax.plot([p1[0], p2[0]], [p1[1], p2[1]], [p1[2], p2[2]], color="#fde047", lw=4.2, zorder=12)

        self.ax.view_init(elev=elev, azim=azim)
        self.canvas.draw_idle()
