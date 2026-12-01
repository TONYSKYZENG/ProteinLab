"""PyQt5 Visual Drag-and-Drop Block Editor for generating plain-Python Testbeds.

Users drag actuator boxes, parallel container frames, and judge boxes on an
interactive QGraphicsScene canvas, adjust parameters in the inspector, preview
the generated Testbed Python script live, and save directly into `usr/testbed/`
or any chosen `.py` path.
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGraphicsItem,
    QGraphicsObject,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from gui.code_editor import PythonSyntaxHighlighter
from localization import i18n
from testbed.loader import save_usr_testbed
from testbed.molecules import list_known_molecules


# ---------------------------------------------------------------------------
# Block Type Catalog & Default Parameter Templates
# ---------------------------------------------------------------------------

BLOCK_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "parallel": {
        "title": "并行执行框 (parallel)",
        "kind": "container",
        "color": "#7c3aed",
        "width": 320.0,
        "height": 210.0,
        "defaults": {
            "label": "Parallel Block",
            "box_width": 320.0,
            "box_height": 210.0,
        },
    },
    "particle_source": {
        "title": "粒子源 (particle_source)",
        "kind": "actuator",
        "color": "#0284c7",
        "width": 250.0,
        "height": 74.0,
        "defaults": {
            "particle": "proton",
            "dose": 15.0,
            "duration_ns": 6.0,
            "energy_kev": 150.0,
            "pos_x": 0.0,
            "pos_y": 0.0,
            "pos_z": 0.0,
        },
    },
    "ray_source": {
        "title": "射线源 (ray_source)",
        "kind": "actuator",
        "color": "#2563eb",
        "width": 250.0,
        "height": 74.0,
        "defaults": {
            "ray_type": "gamma",
            "dose": 15.0,
            "duration_ns": 6.0,
            "energy_kev": 511.0,
            "pos_x": 0.0,
            "pos_y": 0.0,
            "pos_z": 0.0,
        },
    },
    "place_molecule": {
        "title": "放置分子 (place_molecule)",
        "kind": "actuator",
        "color": "#0d9488",
        "width": 250.0,
        "height": 74.0,
        "defaults": {
            "molecule": "H2O",
            "custom_formula": "",
            "dose": 20.0,
            "pos_x": 0.0,
            "pos_y": 0.0,
            "pos_z": 0.5,
        },
    },
    "remove_molecule": {
        "title": "清除分子 (remove_molecule)",
        "kind": "actuator",
        "color": "#0f766e",
        "width": 250.0,
        "height": 74.0,
        "defaults": {
            "molecule": "OH_radical",
            "custom_formula": "",
            "clear_all": True,
            "dose": 10.0,
            "pos_x": 0.0,
            "pos_y": 0.0,
            "pos_z": 0.0,
            "radius": 10.0,
        },
    },
    "set_ph": {
        "title": "改变 pH (set_ph)",
        "kind": "actuator",
        "color": "#0891b2",
        "width": 250.0,
        "height": 68.0,
        "defaults": {
            "ph": 7.2,
        },
    },
    "set_temperature": {
        "title": "改变温度 (set_temperature)",
        "kind": "actuator",
        "color": "#d97706",
        "width": 250.0,
        "height": 68.0,
        "defaults": {
            "temp_c": 28.0,
        },
    },
    "delay": {
        "title": "延时演化 (delay)",
        "kind": "actuator",
        "color": "#475569",
        "width": 250.0,
        "height": 68.0,
        "defaults": {
            "duration_ns": 10.0,
            "duration_fs": 0.0,
        },
    },
    "judge_disintegrated": {
        "title": "判定：是否解体 (is_disintegrated)",
        "kind": "judge",
        "color": "#059669",
        "width": 260.0,
        "height": 68.0,
        "defaults": {
            "expect_disintegrated": False,
        },
    },
    "judge_deformed": {
        "title": "判定：是否变形 (is_deformed)",
        "kind": "judge",
        "color": "#10b981",
        "width": 260.0,
        "height": 68.0,
        "defaults": {
            "rmsd_threshold": 2.6,
            "expect_deformed": False,
        },
    },
    "judge_concentration": {
        "title": "判定：分子浓度 (concentration)",
        "kind": "judge",
        "color": "#16a34a",
        "width": 260.0,
        "height": 76.0,
        "defaults": {
            "molecule": "O2",
            "custom_formula": "",
            "op": ">=",
            "target": 0.4,
            "match_mode": "exact",
            "similarity_threshold": 0.80,
        },
    },
}


def format_block_summary(block_type: str, params: Dict[str, Any]) -> str:
    """Build a crisp 1-2 line summary shown inside the draggable canvas card."""
    if block_type == "parallel":
        return "将执行器框拖入此虚线区域，内部指令将同时执行"
    if block_type == "particle_source":
        return f"{params['particle']} | dose={params['dose']} | t={params['duration_ns']}ns | {params['energy_kev']}keV"
    if block_type == "ray_source":
        return f"{params['ray_type']} | dose={params['dose']} | t={params['duration_ns']}ns | {params['energy_kev']}keV"
    if block_type == "place_molecule":
        mol = params["custom_formula"].strip() or params["molecule"]
        return f"{mol} | dose={params['dose']} @ ({params['pos_x']}, {params['pos_y']}, {params['pos_z']})"
    if block_type == "remove_molecule":
        mol = params["custom_formula"].strip() or params["molecule"]
        d_str = "ALL" if params.get("clear_all") else f"{params['dose']}"
        return f"{mol} | dose={d_str} | r={params['radius']}Å"
    if block_type == "set_ph":
        return f"pH = {params['ph']:.2f}"
    if block_type == "set_temperature":
        return f"T = {params['temp_c']:.1f} °C"
    if block_type == "delay":
        return f"Δt = {params['duration_ns']} ns + {params['duration_fs']} fs"
    if block_type == "judge_disintegrated":
        return "要求: 发生解体" if params["expect_disintegrated"] else "要求: 未解体 (存活)"
    if block_type == "judge_deformed":
        req = "发生变形" if params["expect_deformed"] else "未变形"
        return f"要求: {req} (RMSD 阈值 {params['rmsd_threshold']} Å)"
    if block_type == "judge_concentration":
        mol = params["custom_formula"].strip() or params["molecule"]
        mode = "精确匹配" if params["match_mode"] == "exact" else f"模糊>={params['similarity_threshold']:.2f}"
        return f"[{mol}] {params['op']} {params['target']} ({mode})"
    return ""


# ---------------------------------------------------------------------------
# Draggable Canvas Box Item
# ---------------------------------------------------------------------------


class TestbedBlockItem(QGraphicsObject):
    """Movable, selectable visual box on the Testbed QGraphicsScene."""

    geometry_changed = pyqtSignal()

    def __init__(
        self,
        block_id: int,
        block_type: str,
        params: Optional[Dict[str, Any]] = None,
        pos: QPointF = QPointF(60, 40),
    ) -> None:
        super().__init__()
        self.block_id = block_id
        self.block_type = block_type
        self.meta = BLOCK_DEFINITIONS[block_type]
        self.params: Dict[str, Any] = copy.deepcopy(self.meta["defaults"])
        if params:
            self.params.update(params)

        self._width = float(self.params.get("box_width", self.meta["width"]))
        self._height = float(self.params.get("box_height", self.meta["height"]))

        self.setPos(pos)
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        # Parallel container sits beneath child actuator boxes
        self.setZValue(-1.0 if self.is_container else 2.0)

    @property
    def kind(self) -> str:
        return str(self.meta["kind"])

    @property
    def is_container(self) -> bool:
        return self.block_type == "parallel"

    def update_box_size(self) -> None:
        if self.is_container:
            self.prepareGeometryChange()
            self._width = max(240.0, float(self.params.get("box_width", 320.0)))
            self._height = max(120.0, float(self.params.get("box_height", 210.0)))
        self.update()

    def boundingRect(self) -> QRectF:
        return QRectF(0.0, 0.0, self._width, self._height)

    def scene_center(self) -> QPointF:
        return self.mapToScene(QPointF(self._width / 2.0, self._height / 2.0))

    def scene_rect(self) -> QRectF:
        return self.mapRectToScene(self.boundingRect())

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.boundingRect().adjusted(1, 1, -1, -1)
        accent = QColor(self.meta["color"])

        if self.is_container:
            fill = QColor(accent.red(), accent.green(), accent.blue(), 34)
            border_color = QColor("#c4b5fd") if self.isSelected() else accent
            pen = QPen(border_color, 2.4 if self.isSelected() else 1.8, Qt.DashLine)
            painter.setBrush(QBrush(fill))
            painter.setPen(pen)
            painter.drawRoundedRect(rect, 10, 10)

            # Header strip
            hdr_rect = QRectF(rect.left(), rect.top(), rect.width(), 28)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(accent.red(), accent.green(), accent.blue(), 110)))
            painter.drawRoundedRect(hdr_rect, 8, 8)

            painter.setPen(QColor("#f8fafc"))
            painter.setFont(QFont("PingFang SC", 10, QFont.Bold))
            label = str(self.params.get("label", "Parallel Block"))
            painter.drawText(hdr_rect.adjusted(10, 0, -10, 0), Qt.AlignVCenter, f"⚡ {label}  [with actuator.parallel():]")

            painter.setPen(QColor("#cbd5e1"))
            painter.setFont(QFont("PingFang SC", 9))
            painter.drawText(
                QRectF(rect.left() + 10, rect.bottom() - 22, rect.width() - 20, 18),
                Qt.AlignVCenter,
                format_block_summary(self.block_type, self.params),
            )
            return

        # Standard Actuator or Judge card
        bg = QColor("#131e30") if self.kind == "actuator" else QColor("#0f241f")
        border = QColor("#f8fafc") if self.isSelected() else accent
        painter.setBrush(QBrush(bg))
        painter.setPen(QPen(border, 2.5 if self.isSelected() else 1.6))
        painter.drawRoundedRect(rect, 9, 9)

        # Colored left accent stripe
        stripe = QRectF(rect.left() + 1, rect.top() + 1, 7, rect.height() - 2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(accent))
        painter.drawRoundedRect(stripe, 4, 4)

        # Title
        painter.setPen(QColor("#f1f5f9"))
        painter.setFont(QFont("PingFang SC", 10, QFont.Bold))
        painter.drawText(
            QRectF(rect.left() + 16, rect.top() + 7, rect.width() - 24, 22),
            Qt.AlignVCenter,
            self.meta["title"],
        )

        # Summary text
        painter.setPen(QColor("#94a3b8"))
        painter.setFont(QFont("Menlo", 9))
        painter.drawText(
            QRectF(rect.left() + 16, rect.top() + 31, rect.width() - 24, rect.height() - 36),
            Qt.AlignVCenter | Qt.TextWordWrap,
            format_block_summary(self.block_type, self.params),
        )

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.geometry_changed.emit()
        return super().itemChange(change, value)


# ---------------------------------------------------------------------------
# Pure Python Code Generator from Visual Block Layout
# ---------------------------------------------------------------------------


def _emit_actuator_stmt(block: TestbedBlockItem, indent: str = "    ") -> str:
    bt = block.block_type
    p = block.params
    if bt == "particle_source":
        return (
            f"{indent}actuator.particle_source("
            f"particle={p['particle']!r}, dose={p['dose']}, "
            f"duration_ns={p['duration_ns']}, energy_kev={p['energy_kev']}, "
            f"position=({p['pos_x']}, {p['pos_y']}, {p['pos_z']}))"
        )
    if bt == "ray_source":
        return (
            f"{indent}actuator.ray_source("
            f"ray_type={p['ray_type']!r}, dose={p['dose']}, "
            f"duration_ns={p['duration_ns']}, energy_kev={p['energy_kev']}, "
            f"position=({p['pos_x']}, {p['pos_y']}, {p['pos_z']}))"
        )
    if bt == "place_molecule":
        mol = p["custom_formula"].strip() or p["molecule"]
        return (
            f"{indent}actuator.place_molecule("
            f"{mol!r}, dose={p['dose']}, "
            f"position=({p['pos_x']}, {p['pos_y']}, {p['pos_z']}))"
        )
    if bt == "remove_molecule":
        mol = p["custom_formula"].strip() or p["molecule"]
        dose_expr = "None" if p.get("clear_all") else str(p["dose"])
        return (
            f"{indent}actuator.remove_molecule("
            f"{mol!r}, dose={dose_expr}, "
            f"position=({p['pos_x']}, {p['pos_y']}, {p['pos_z']}), radius={p['radius']})"
        )
    if bt == "set_ph":
        return f"{indent}actuator.set_ph({p['ph']})"
    if bt == "set_temperature":
        return f"{indent}actuator.set_temperature({p['temp_c']})"
    if bt == "delay":
        if float(p.get("duration_fs", 0.0)) > 0.0:
            return f"{indent}actuator.delay(duration_ns={p['duration_ns']}, duration_fs={p['duration_fs']})"
        return f"{indent}actuator.delay(duration_ns={p['duration_ns']})"
    return f"{indent}# Unknown actuator block: {bt}"


def _emit_judge_expr(block: TestbedBlockItem, idx: int) -> Tuple[str, str]:
    bt = block.block_type
    p = block.params
    var = f"check_{idx}"
    if bt == "judge_disintegrated":
        call = "judge.is_disintegrated()"
        expr = call if p["expect_disintegrated"] else f"not {call}"
        return var, f"    {var} = {expr}"
    if bt == "judge_deformed":
        call = f"judge.is_deformed(rmsd_threshold={p['rmsd_threshold']})"
        expr = call if p["expect_deformed"] else f"not {call}"
        return var, f"    {var} = {expr}"
    if bt == "judge_concentration":
        mol = p["custom_formula"].strip() or p["molecule"]
        mode = p["match_mode"]
        if mode == "fuzzy":
            call = (
                f"judge.has_molecule_concentration("
                f"{mol!r}, op={p['op']!r}, target={p['target']}, "
                f"match_mode='fuzzy', similarity_threshold={p['similarity_threshold']})"
            )
        else:
            call = (
                f"judge.has_molecule_concentration("
                f"{mol!r}, op={p['op']!r}, target={p['target']}, match_mode='exact')"
            )
        return var, f"    {var} = {call}"
    return var, f"    {var} = True"


def generate_testbed_python(
    blocks: List[TestbedBlockItem],
    testbed_name: str,
    description: str,
    combine_mode: str = "AND",
) -> str:
    """Compile visual blocks (including spatial `parallel` containment) into Python code."""
    containers = [b for b in blocks if b.is_container]
    actuators = [b for b in blocks if b.kind == "actuator"]
    judges = sorted([b for b in blocks if b.kind == "judge"], key=lambda b: (b.pos().y(), b.pos().x()))

    # Determine which actuators reside inside which parallel container box
    container_children: Dict[int, List[TestbedBlockItem]] = {c.block_id: [] for c in containers}
    standalone_actuators: List[TestbedBlockItem] = []

    for act in actuators:
        center = act.scene_center()
        assigned_container: Optional[TestbedBlockItem] = None
        for cont in containers:
            if cont.scene_rect().contains(center):
                assigned_container = cont
                break
        if assigned_container is not None:
            container_children[assigned_container.block_id].append(act)
        else:
            standalone_actuators.append(act)

    # Sort top-level execution nodes (containers + standalone actuators) top-to-bottom by Y
    top_nodes: List[Tuple[float, float, str, TestbedBlockItem]] = []
    for c in containers:
        top_nodes.append((c.pos().y(), c.pos().x(), "container", c))
    for a in standalone_actuators:
        top_nodes.append((a.pos().y(), a.pos().x(), "actuator", a))
    top_nodes.sort(key=lambda t: (t[0], t[1]))

    lines: List[str] = [
        f'"""Visual-Generated Testbed: {testbed_name}"""',
        "",
        "TESTBED_META = {",
        f"    'name': {testbed_name!r},",
        f"    'description': {description!r},",
        "}",
        "",
        "",
        "def run_testbed(actuator, judge):",
    ]

    if not top_nodes:
        lines.append("    # 尚未添加执行器框，默认推进 5 ns")
        lines.append("    actuator.delay(duration_ns=5.0)")
    else:
        for _, _, ntype, node in top_nodes:
            if ntype == "actuator":
                lines.append(_emit_actuator_stmt(node, indent="    "))
            else:
                children = sorted(
                    container_children[node.block_id], key=lambda b: (b.pos().y(), b.pos().x())
                )
                label = str(node.params.get("label", "Parallel Block"))
                lines.append(f"    # {label}")
                if not children:
                    lines.append("    with actuator.parallel():")
                    lines.append("        pass")
                else:
                    lines.append("    with actuator.parallel():")
                    for ch in children:
                        lines.append(_emit_actuator_stmt(ch, indent="        "))

    lines.append("")
    lines.append("    # 判定器验收条件 (返回 True/False 信号给引擎)")
    if not judges:
        lines.append("    return not judge.is_disintegrated()")
    else:
        vars_list: List[str] = []
        for idx, jblk in enumerate(judges, start=1):
            vname, stmt = _emit_judge_expr(jblk, idx)
            vars_list.append(vname)
            lines.append(stmt)
        joiner = " and " if combine_mode.upper() == "AND" else " or "
        lines.append(f"    return {joiner.join(vars_list)}")

    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Grid-Styled QGraphicsView
# ---------------------------------------------------------------------------


class _BlockCanvasView(QGraphicsView):
    def __init__(self, scene: QGraphicsScene, parent: QWidget = None) -> None:
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.Antialiasing, True)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, QColor("#0b111b"))
        grid_step = 24
        left = int(rect.left()) - (int(rect.left()) % grid_step)
        top = int(rect.top()) - (int(rect.top()) % grid_step)
        pen = QPen(QColor("#172233"), 1)
        painter.setPen(pen)
        for x in range(left, int(rect.right()), grid_step):
            painter.drawLine(x, int(rect.top()), x, int(rect.bottom()))
        for y in range(top, int(rect.bottom()), grid_step):
            painter.drawLine(int(rect.left()), y, int(rect.right()), y)


# ---------------------------------------------------------------------------
# Main Visual Testbed Editor Window / Dialog
# ---------------------------------------------------------------------------


class TestbedVisualEditorDialog(QDialog):
    """Drag-and-drop visual editor that generates plain-Python Testbed scripts."""

    testbed_saved = pyqtSignal(str)  # emits saved file path

    def __init__(self, parent: QWidget = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(i18n.t("tb_editor_title"))
        self.resize(1380, 820)
        self._blocks: List[TestbedBlockItem] = []
        self._arrows: List[QGraphicsPathItem] = []
        self._next_id = 1
        self._selected_block: Optional[TestbedBlockItem] = None

        self._build_ui()
        self._load_default_flow()
        i18n.subscribe(self._on_i18n_changed)

    def _on_i18n_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        self.setWindowTitle(i18n.t("tb_editor_title"))
        self.title_lbl.setText(i18n.t("tb_editor_banner"))
        self.btn_auto_layout.setText(i18n.t("ed_auto_layout"))
        self.btn_delete_block.setText(i18n.t("ed_delete_block"))
        self.btn_clear_canvas.setText(i18n.t("ed_clear_canvas"))
        self.btn_load_demo.setText(i18n.t("ed_reset_demo"))
        self.btn_save_usr.setText(i18n.t("ed_save_usr_tb"))
        self.btn_export_py.setText(i18n.t("ed_export_py"))

    def closeEvent(self, event) -> None:
        i18n.unsubscribe(self._on_i18n_changed)
        super().closeEvent(event)

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(10, 10, 10, 10)
        root_layout.setSpacing(8)

        # Top toolbar
        top_bar = QHBoxLayout()
        self.title_lbl = QLabel(i18n.t("tb_editor_banner"))
        self.title_lbl.setStyleSheet("color: #38bdf8; font-weight: bold; font-size: 13px;")
        top_bar.addWidget(self.title_lbl)
        top_bar.addStretch()

        self.btn_auto_layout = QPushButton(i18n.t("ed_auto_layout"))
        self.btn_auto_layout.clicked.connect(self._auto_layout_blocks)
        self.btn_delete_block = QPushButton(i18n.t("ed_delete_block"))
        self.btn_delete_block.clicked.connect(self._delete_selected_block)
        self.btn_clear_canvas = QPushButton(i18n.t("ed_clear_canvas"))
        self.btn_clear_canvas.clicked.connect(self._clear_all_blocks)
        self.btn_load_demo = QPushButton(i18n.t("ed_reset_demo"))
        self.btn_load_demo.clicked.connect(self._load_default_flow)

        for b in (self.btn_auto_layout, self.btn_delete_block, self.btn_clear_canvas, self.btn_load_demo):
            top_bar.addWidget(b)
        root_layout.addLayout(top_bar)

        # Three-pane splitter: Left Palette | Center Drag Canvas | Right Inspector + Code
        splitter = QSplitter(Qt.Horizontal, self)

        # --- Left Palette ---
        palette_widget = QWidget()
        pal_layout = QVBoxLayout(palette_widget)
        pal_layout.setContentsMargins(6, 6, 6, 6)
        pal_layout.setSpacing(6)

        pal_hdr = QLabel("1. 点击添加节点框")
        pal_hdr.setStyleSheet("color: #38bdf8; font-weight: bold;")
        pal_layout.addWidget(pal_hdr)

        act_lbl = QLabel("执行器 (Actuator) & 并行框:")
        act_lbl.setStyleSheet("color: #94a3b8; font-size: 11px;")
        pal_layout.addWidget(act_lbl)

        for key in (
            "parallel",
            "particle_source",
            "ray_source",
            "place_molecule",
            "remove_molecule",
            "set_ph",
            "set_temperature",
            "delay",
        ):
            meta = BLOCK_DEFINITIONS[key]
            btn = QPushButton(f"+ {meta['title']}")
            btn.setStyleSheet(
                f"QPushButton {{ text-align: left; border-left: 4px solid {meta['color']}; padding: 6px 8px; }}"
            )
            btn.clicked.connect(lambda _=False, k=key: self.add_block(k))
            pal_layout.addWidget(btn)

        pal_layout.addSpacing(8)
        jdg_lbl = QLabel("判定器 (Judge · True/False):")
        jdg_lbl.setStyleSheet("color: #94a3b8; font-size: 11px;")
        pal_layout.addWidget(jdg_lbl)

        for key in ("judge_disintegrated", "judge_deformed", "judge_concentration"):
            meta = BLOCK_DEFINITIONS[key]
            btn = QPushButton(f"+ {meta['title']}")
            btn.setStyleSheet(
                f"QPushButton {{ text-align: left; border-left: 4px solid {meta['color']}; padding: 6px 8px; }}"
            )
            btn.clicked.connect(lambda _=False, k=key: self.add_block(k))
            pal_layout.addWidget(btn)

        pal_layout.addStretch()
        splitter.addWidget(palette_widget)

        # --- Center Drag Canvas ---
        self.scene = QGraphicsScene(0, 0, 960, 1200, self)
        self.scene.selectionChanged.connect(self._on_selection_changed)
        self.canvas_view = _BlockCanvasView(self.scene, self)
        splitter.addWidget(self.canvas_view)

        # --- Right Inspector + Live Code ---
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(6, 6, 6, 6)
        right_layout.setSpacing(8)

        # Testbed metadata section
        meta_frame = QFrame()
        meta_frame.setObjectName("ActionBar")
        meta_form = QFormLayout(meta_frame)
        meta_form.setContentsMargins(8, 8, 8, 8)
        self.edit_tb_name = QLineEdit("自定义可视化测试床")
        self.edit_tb_name.textChanged.connect(self.refresh_generated_code)
        self.edit_tb_desc = QLineEdit("由可视化拖框编辑器生成的 Testbed")
        self.edit_tb_desc.textChanged.connect(self.refresh_generated_code)
        self.combo_combine = QComboBox()
        self.combo_combine.addItems(["AND (所有判定均为 True)", "OR (任一判定为 True)"])
        self.combo_combine.currentIndexChanged.connect(self.refresh_generated_code)

        meta_form.addRow("Testbed 名称:", self.edit_tb_name)
        meta_form.addRow("描述说明:", self.edit_tb_desc)
        meta_form.addRow("判定组合逻辑:", self.combo_combine)
        right_layout.addWidget(meta_frame)

        # Selected block dynamic parameter form
        insp_hdr = QLabel("2. 选中框参数属性 (Parameter Inspector)")
        insp_hdr.setStyleSheet("color: #fbbf24; font-weight: bold;")
        right_layout.addWidget(insp_hdr)

        self.inspector_container = QWidget()
        self.inspector_form = QFormLayout(self.inspector_container)
        self.inspector_form.setContentsMargins(6, 6, 6, 6)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.inspector_container)
        scroll.setMinimumHeight(200)
        right_layout.addWidget(scroll, stretch=2)

        # Live generated Python code preview
        code_hdr = QLabel("3. 实时生成的 Testbed Python 代码")
        code_hdr.setStyleSheet("color: #34d399; font-weight: bold;")
        right_layout.addWidget(code_hdr)

        self.code_preview = QPlainTextEdit()
        self.code_preview.setReadOnly(True)
        font = QFont("Menlo", 10)
        font.setStyleHint(QFont.Monospace)
        self.code_preview.setFont(font)
        self._highlighter = PythonSyntaxHighlighter(self.code_preview.document())
        right_layout.addWidget(self.code_preview, stretch=3)

        # Save / Export buttons
        save_row = QHBoxLayout()
        self.btn_save_usr = QPushButton(i18n.t("ed_save_usr_tb"))
        self.btn_save_usr.setObjectName("PrimaryButton")
        self.btn_save_usr.clicked.connect(self._on_save_to_usr)

        self.btn_export_py = QPushButton(i18n.t("ed_export_py"))
        self.btn_export_py.clicked.connect(self._on_export_file)

        save_row.addWidget(self.btn_save_usr)
        save_row.addWidget(self.btn_export_py)
        right_layout.addLayout(save_row)

        splitter.addWidget(right_widget)
        splitter.setSizes([240, 620, 480])
        root_layout.addWidget(splitter, stretch=1)

    # ------------------------------------------------------------------
    # Canvas Block Management
    # ------------------------------------------------------------------

    def add_block(
        self,
        block_type: str,
        params: Optional[Dict[str, Any]] = None,
        pos: Optional[QPointF] = None,
    ) -> TestbedBlockItem:
        if pos is None:
            # Place below lowest existing block cleanly
            y_next = 35.0
            for b in self._blocks:
                y_next = max(y_next, b.pos().y() + b.boundingRect().height() + 22.0)
            x_default = 70.0 if block_type == "parallel" else 105.0
            pos = QPointF(x_default, y_next)

        item = TestbedBlockItem(self._next_id, block_type, params=params, pos=pos)
        self._next_id += 1
        item.geometry_changed.connect(self._on_canvas_changed)
        self.scene.addItem(item)
        self._blocks.append(item)

        self.scene.clearSelection()
        item.setSelected(True)
        self._on_canvas_changed()
        return item

    def _clear_all_blocks(self) -> None:
        for b in list(self._blocks):
            self.scene.removeItem(b)
        self._blocks.clear()
        self._selected_block = None
        self._rebuild_inspector(None)
        self._on_canvas_changed()

    def _delete_selected_block(self) -> None:
        selected = [i for i in self.scene.selectedItems() if isinstance(i, TestbedBlockItem)]
        if not selected:
            return
        for item in selected:
            if item in self._blocks:
                self._blocks.remove(item)
            self.scene.removeItem(item)
        self._selected_block = None
        self._rebuild_inspector(None)
        self._on_canvas_changed()

    def _auto_layout_blocks(self) -> None:
        containers = [b for b in self._blocks if b.is_container]
        actuators = [b for b in self._blocks if b.kind == "actuator"]
        judges = sorted([b for b in self._blocks if b.kind == "judge"], key=lambda b: b.pos().y())

        # Group actuators currently inside containers
        in_cont: Dict[int, List[TestbedBlockItem]] = {c.block_id: [] for c in containers}
        standalone: List[TestbedBlockItem] = []
        for a in actuators:
            assigned = None
            for c in containers:
                if c.scene_rect().contains(a.scene_center()):
                    assigned = c
                    break
            if assigned is not None:
                in_cont[assigned.block_id].append(a)
            else:
                standalone.append(a)

        top_items = sorted(containers + standalone, key=lambda b: b.pos().y())
        y = 35.0
        for item in top_items:
            if item.is_container:
                children = sorted(in_cont[item.block_id], key=lambda b: b.pos().y())
                needed_h = max(140.0, 56.0 + len(children) * 86.0)
                item.params["box_height"] = needed_h
                item.update_box_size()
                item.setPos(70.0, y)
                cy = y + 36.0
                for ch in children:
                    ch.setPos(105.0, cy)
                    cy += ch.boundingRect().height() + 14.0
                y += item.boundingRect().height() + 28.0
            else:
                item.setPos(105.0, y)
                y += item.boundingRect().height() + 24.0

        # Place judge blocks on right or below
        jy = y + 10.0
        for j in judges:
            j.setPos(100.0, jy)
            jy += j.boundingRect().height() + 20.0

        self._on_canvas_changed()

    def _load_default_flow(self) -> None:
        self._clear_all_blocks()
        self.add_block("place_molecule", {"molecule": "H2O", "dose": 25.0, "pos_z": 0.5}, QPointF(105, 30))
        self.add_block("parallel", {"label": "同步温压与辐射冲击", "box_width": 320.0, "box_height": 235.0}, QPointF(70, 128))
        self.add_block("set_temperature", {"temp_c": 32.0}, QPointF(105, 166))
        self.add_block("ray_source", {"ray_type": "gamma", "dose": 12.0, "duration_ns": 6.0, "energy_kev": 511.0}, QPointF(105, 248))
        self.add_block("delay", {"duration_ns": 10.0}, QPointF(105, 390))
        self.add_block("judge_disintegrated", {"expect_disintegrated": False}, QPointF(100, 488))
        self.add_block(
            "judge_concentration",
            {"molecule": "O2", "op": ">=", "target": 0.3, "match_mode": "exact"},
            QPointF(100, 578),
        )
        self._on_canvas_changed()

    def _on_canvas_changed(self) -> None:
        self._redraw_flow_arrows()
        self.refresh_generated_code()

    def _redraw_flow_arrows(self) -> None:
        for arr in self._arrows:
            self.scene.removeItem(arr)
        self._arrows.clear()

        containers = [b for b in self._blocks if b.is_container]
        top_nodes: List[TestbedBlockItem] = []
        for b in self._blocks:
            if b.is_container or b.kind == "judge":
                top_nodes.append(b)
            elif b.kind == "actuator":
                if not any(c.scene_rect().contains(b.scene_center()) for c in containers):
                    top_nodes.append(b)

        top_nodes.sort(key=lambda b: (b.pos().y(), b.pos().x()))
        pen = QPen(QColor("#38bdf8"), 2.0)
        for a, b in zip(top_nodes, top_nodes[1:]):
            p1 = QPointF(a.pos().x() + a.boundingRect().width() / 2.0, a.pos().y() + a.boundingRect().height())
            p2 = QPointF(b.pos().x() + b.boundingRect().width() / 2.0, b.pos().y())
            path = QPainterPath(p1)
            mid_y = (p1.y() + p2.y()) / 2.0
            path.cubicTo(QPointF(p1.x(), mid_y), QPointF(p2.x(), mid_y), p2)
            # Arrowhead
            path.moveTo(p2)
            path.lineTo(QPointF(p2.x() - 6, p2.y() - 9))
            path.moveTo(p2)
            path.lineTo(QPointF(p2.x() + 6, p2.y() - 9))
            item = self.scene.addPath(path, pen)
            item.setZValue(0.5)
            self._arrows.append(item)

    # ------------------------------------------------------------------
    # Dynamic Parameter Inspector
    # ------------------------------------------------------------------

    def _on_selection_changed(self) -> None:
        sel = [i for i in self.scene.selectedItems() if isinstance(i, TestbedBlockItem)]
        self._selected_block = sel[0] if sel else None
        self._rebuild_inspector(self._selected_block)

    def _rebuild_inspector(self, block: Optional[TestbedBlockItem]) -> None:
        while self.inspector_form.count():
            child = self.inspector_form.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if block is None:
            self.inspector_form.addRow(QLabel("点击画布中的任意框框即可编辑参数。"))
            return

        p = block.params
        bt = block.block_type
        known_mols = list_known_molecules()

        def _add_spin(label: str, key: str, mn: float, mx: float, step: float = 1.0, dec: int = 2) -> None:
            sp = QDoubleSpinBox()
            sp.setDecimals(dec)
            sp.setRange(mn, mx)
            sp.setSingleStep(step)
            sp.setValue(float(p[key]))
            def _on_val(val: float) -> None:
                p[key] = float(val)
                block.update_box_size()
                self._on_canvas_changed()
            sp.valueChanged.connect(_on_val)
            self.inspector_form.addRow(label, sp)

        def _add_combo(label: str, key: str, choices: List[str]) -> None:
            cb = QComboBox()
            cb.addItems(choices)
            idx = cb.findText(str(p[key]))
            if idx >= 0:
                cb.setCurrentIndex(idx)
            def _on_txt(txt: str) -> None:
                p[key] = txt
                block.update()
                self.refresh_generated_code()
            cb.currentTextChanged.connect(_on_txt)
            self.inspector_form.addRow(label, cb)

        def _add_line(label: str, key: str, placeholder: str = "") -> None:
            le = QLineEdit(str(p.get(key, "")))
            le.setPlaceholderText(placeholder)
            def _on_txt(txt: str) -> None:
                p[key] = txt
                block.update()
                self.refresh_generated_code()
            le.textChanged.connect(_on_txt)
            self.inspector_form.addRow(label, le)

        def _add_check(label: str, key: str) -> None:
            chk = QCheckBox()
            chk.setChecked(bool(p[key]))
            def _on_chk(val: bool) -> None:
                p[key] = bool(val)
                block.update()
                self.refresh_generated_code()
            chk.toggled.connect(_on_chk)
            self.inspector_form.addRow(label, chk)

        if bt == "parallel":
            _add_line("并行块标题:", "label")
            _add_spin("框宽度 (px):", "box_width", 240, 640, 20, 0)
            _add_spin("框高度 (px):", "box_height", 120, 640, 20, 0)
        elif bt == "particle_source":
            _add_combo("粒子类型:", "particle", ["proton", "neutron", "alpha", "electron", "positron"])
            _add_spin("剂量 (dose):", "dose", 0.0, 500.0, 2.0)
            _add_spin("持续时间 (ns):", "duration_ns", 0.1, 1000.0, 1.0)
            _add_spin("粒子能量 (keV):", "energy_kev", 1.0, 5000.0, 20.0)
            _add_spin("位置 X (Å):", "pos_x", -50.0, 50.0, 0.5)
            _add_spin("位置 Y (Å):", "pos_y", -50.0, 50.0, 0.5)
            _add_spin("位置 Z (Å):", "pos_z", -50.0, 50.0, 0.5)
        elif bt == "ray_source":
            _add_combo("射线类型:", "ray_type", ["gamma", "xray", "uv", "thz", "microwave"])
            _add_spin("剂量 (dose):", "dose", 0.0, 500.0, 2.0)
            _add_spin("持续时间 (ns):", "duration_ns", 0.1, 1000.0, 1.0)
            _add_spin("光子能量 (keV):", "energy_kev", 0.01, 5000.0, 10.0)
            _add_spin("位置 X (Å):", "pos_x", -50.0, 50.0, 0.5)
            _add_spin("位置 Y (Å):", "pos_y", -50.0, 50.0, 0.5)
            _add_spin("位置 Z (Å):", "pos_z", -50.0, 50.0, 0.5)
        elif bt == "place_molecule":
            _add_combo("预设分子:", "molecule", known_mols)
            _add_line("或自定义化学式:", "custom_formula", "如 C2H5OH / H2SO4（留空则用预设）")
            _add_spin("投放剂量 (mM):", "dose", 0.01, 500.0, 2.0)
            _add_spin("位置 X (Å):", "pos_x", -50.0, 50.0, 0.5)
            _add_spin("位置 Y (Å):", "pos_y", -50.0, 50.0, 0.5)
            _add_spin("位置 Z (Å):", "pos_z", -50.0, 50.0, 0.5)
        elif bt == "remove_molecule":
            _add_combo("预设分子:", "molecule", known_mols)
            _add_line("或自定义化学式:", "custom_formula", "留空则使用上方预设分子")
            _add_check("全部清除 (dose=None):", "clear_all")
            _add_spin("清除剂量 (mM):", "dose", 0.0, 500.0, 1.0)
            _add_spin("清除半径 (Å):", "radius", 0.5, 100.0, 1.0)
            _add_spin("位置 X (Å):", "pos_x", -50.0, 50.0, 0.5)
            _add_spin("位置 Y (Å):", "pos_y", -50.0, 50.0, 0.5)
            _add_spin("位置 Z (Å):", "pos_z", -50.0, 50.0, 0.5)
        elif bt == "set_ph":
            _add_spin("目标 pH:", "ph", 0.0, 14.0, 0.2)
        elif bt == "set_temperature":
            _add_spin("目标温度 (°C):", "temp_c", -20.0, 180.0, 2.0)
        elif bt == "delay":
            _add_spin("延时 (ns):", "duration_ns", 0.0, 10000.0, 2.0)
            _add_spin("附加飞秒 (fs):", "duration_fs", 0.0, 10000.0, 10.0)
        elif bt == "judge_disintegrated":
            _add_check("期望发生解体 (勾选=要求解体):", "expect_disintegrated")
        elif bt == "judge_deformed":
            _add_spin("RMSD 变形阈值 (Å):", "rmsd_threshold", 0.5, 15.0, 0.2)
            _add_check("期望发生变形 (勾选=要求变形):", "expect_deformed")
        elif bt == "judge_concentration":
            _add_combo("预设目标分子:", "molecule", known_mols)
            _add_line("或自定义目标化学式:", "custom_formula", "如 C2H5OH（留空则用预设）")
            _add_combo("比较运算符:", "op", [">=", ">", "<=", "<", "=="])
            _add_spin("目标浓度 (mM):", "target", 0.0, 500.0, 0.1, 3)
            _add_combo("匹配模式:", "match_mode", ["exact", "fuzzy"])
            _add_spin("模糊相似度阈值:", "similarity_threshold", 0.10, 1.00, 0.05, 2)

    # ------------------------------------------------------------------
    # Live Python Generation & Save
    # ------------------------------------------------------------------

    def get_generated_code(self) -> str:
        mode = "AND" if self.combo_combine.currentIndex() == 0 else "OR"
        return generate_testbed_python(
            blocks=self._blocks,
            testbed_name=self.edit_tb_name.text().strip() or "CustomTestbed",
            description=self.edit_tb_desc.text().strip(),
            combine_mode=mode,
        )

    def refresh_generated_code(self) -> None:
        self.code_preview.setPlainText(self.get_generated_code())

    def _on_save_to_usr(self) -> None:
        filename, ok = QInputDialog.getText(
            self,
            "保存到 usr/testbed/",
            "输入 Testbed 文件名 (保存至 git 忽略的 usr/testbed/):",
            text="custom_visual_testbed.py",
        )
        if not ok or not filename.strip():
            return
        code = self.get_generated_code()
        try:
            saved = save_usr_testbed(filename.strip(), code)
        except Exception as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return
        self.testbed_saved.emit(str(saved))
        QMessageBox.information(
            self,
            "保存成功",
            f"Testbed Python 文件已生成并保存到:\n{saved}\n主窗口已自动刷新 Testbed 下拉列表。",
        )

    def _on_export_file(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 Testbed Python 文件", "my_testbed.py", "Python Files (*.py)"
        )
        if not path:
            return
        try:
            Path(path).write_text(self.get_generated_code(), encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        QMessageBox.information(self, "导出成功", f"已导出至:\n{path}")


def main() -> int:
    app = QApplication(sys.argv)
    dlg = TestbedVisualEditorDialog()
    dlg.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
