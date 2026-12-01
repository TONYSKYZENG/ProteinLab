"""PyQt5 Visual Drag-and-Drop Block Editor for generating plain-Python Task files.

Allows users to drag boxes for:
- Material Constraints (`MATERIAL_CONSTRAINTS`)
- Initial Environment Conditions (`setup_initial_conditions(ops)` with `parallel` frames)
- Multi-Cycle Free-Interaction -> Testbed stages (`CYCLES`, picking any preset or `usr/testbed/` Testbed)
and generates clean, immediately loadable Task Python files saved to `usr/task/` or any `.py` path.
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
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core.molecules import list_known_molecules
from gui.code_editor import PythonSyntaxHighlighter
from localization import i18n
from task.loader import save_usr_task
from testbed.loader import scan_testbeds


TASK_BLOCK_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "material_constraints": {
        "title": "物料约束 (MATERIAL_CONSTRAINTS)",
        "kind": "constraint",
        "color": "#eab308",
        "width": 280.0,
        "height": 78.0,
        "defaults": {
            "max_batches": 5,
            "aliquots_per_batch": 5,
            "allowed_elements": "",
            "forbidden_elements": "Th, U",
            "max_domains": 4,
            "max_clusters": 2,
            "max_sequence_length": 250,
            "allowed_molecules": "",
            "max_particle_dose": 100.0,
            "max_ray_dose": 100.0,
        },
    },
    "parallel": {
        "title": "初始并行框 (ops.parallel)",
        "kind": "container",
        "color": "#7c3aed",
        "width": 320.0,
        "height": 200.0,
        "defaults": {
            "label": "Initial Parallel Ops",
            "box_width": 320.0,
            "box_height": 200.0,
        },
    },
    "particle_source": {
        "title": "初始粒子源 (particle_source)",
        "kind": "init_op",
        "color": "#0284c7",
        "width": 255.0,
        "height": 72.0,
        "defaults": {
            "particle": "proton",
            "dose": 10.0,
            "duration_ns": 4.0,
            "energy_kev": 100.0,
            "pos_x": 0.0,
            "pos_y": 0.0,
            "pos_z": 0.0,
        },
    },
    "ray_source": {
        "title": "初始射线源 (ray_source)",
        "kind": "init_op",
        "color": "#2563eb",
        "width": 255.0,
        "height": 72.0,
        "defaults": {
            "ray_type": "thz",
            "dose": 10.0,
            "duration_ns": 4.0,
            "energy_kev": 0.02,
            "pos_x": 0.0,
            "pos_y": 0.0,
            "pos_z": 0.0,
        },
    },
    "place_molecule": {
        "title": "初始放置分子 (place_molecule)",
        "kind": "init_op",
        "color": "#0d9488",
        "width": 255.0,
        "height": 72.0,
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
        "title": "初始清除分子 (remove_molecule)",
        "kind": "init_op",
        "color": "#0f766e",
        "width": 255.0,
        "height": 72.0,
        "defaults": {
            "molecule": "O_radical",
            "custom_formula": "",
            "clear_all": True,
            "dose": 5.0,
            "pos_x": 0.0,
            "pos_y": 0.0,
            "pos_z": 0.0,
            "radius": 10.0,
        },
    },
    "set_ph": {
        "title": "初始 pH (set_ph)",
        "kind": "init_op",
        "color": "#0891b2",
        "width": 255.0,
        "height": 66.0,
        "defaults": {"ph": 7.4},
    },
    "set_temperature": {
        "title": "初始温度 (set_temperature)",
        "kind": "init_op",
        "color": "#d97706",
        "width": 255.0,
        "height": 66.0,
        "defaults": {"temp_c": 26.0},
    },
    "delay": {
        "title": "初始延时 (delay)",
        "kind": "init_op",
        "color": "#475569",
        "width": 255.0,
        "height": 66.0,
        "defaults": {"duration_ns": 5.0, "duration_fs": 0.0},
    },
    "task_cycle": {
        "title": "自由交互-Testbed 周期 (Cycle)",
        "kind": "cycle",
        "color": "#10b981",
        "width": 280.0,
        "height": 74.0,
        "defaults": {
            "cycle_name": "周期 1：常规验收",
            "testbed": "preset::preset_hydrolysis_stress.py",
        },
    },
}


def _csv_to_list(text: str) -> List[str]:
    return [tok.strip() for tok in text.replace("，", ",").split(",") if tok.strip()]


def format_task_block_summary(block_type: str, p: Dict[str, Any]) -> str:
    if block_type == "material_constraints":
        forb = p.get("forbidden_elements", "").strip() or "无"
        allow = p.get("allowed_elements", "").strip() or "全元素"
        return f"批次≤{p['max_batches']} | 域≤{p['max_domains']} | 允许:{allow} | 禁用:{forb}"
    if block_type == "parallel":
        return "将初始环境操作框拖入此虚线框，将同时执行"
    if block_type == "particle_source":
        return f"{p['particle']} | dose={p['dose']} | t={p['duration_ns']}ns | {p['energy_kev']}keV"
    if block_type == "ray_source":
        return f"{p['ray_type']} | dose={p['dose']} | t={p['duration_ns']}ns | {p['energy_kev']}keV"
    if block_type == "place_molecule":
        mol = p["custom_formula"].strip() or p["molecule"]
        return f"{mol} | dose={p['dose']} @ ({p['pos_x']}, {p['pos_y']}, {p['pos_z']})"
    if block_type == "remove_molecule":
        mol = p["custom_formula"].strip() or p["molecule"]
        d_str = "ALL" if p.get("clear_all") else f"{p['dose']}"
        return f"{mol} | dose={d_str} | r={p['radius']}Å"
    if block_type == "set_ph":
        return f"pH = {p['ph']:.2f}"
    if block_type == "set_temperature":
        return f"T = {p['temp_c']:.1f} °C"
    if block_type == "delay":
        return f"Δt = {p['duration_ns']} ns + {p['duration_fs']} fs"
    if block_type == "task_cycle":
        return f"{p['cycle_name']} -> {p['testbed']}"
    return ""


class TaskBlockItem(QGraphicsObject):
    """Draggable, selectable Task node box on the QGraphicsScene canvas."""

    geometry_changed = pyqtSignal()

    def __init__(
        self,
        block_id: int,
        block_type: str,
        params: Optional[Dict[str, Any]] = None,
        pos: QPointF = QPointF(80, 40),
    ) -> None:
        super().__init__()
        self.block_id = block_id
        self.block_type = block_type
        self.meta = TASK_BLOCK_DEFINITIONS[block_type]
        self.params: Dict[str, Any] = copy.deepcopy(self.meta["defaults"])
        if params:
            self.params.update(params)

        self._width = float(self.params.get("box_width", self.meta["width"]))
        self._height = float(self.params.get("box_height", self.meta["height"]))

        self.setPos(pos)
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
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
            self._height = max(120.0, float(self.params.get("box_height", 200.0)))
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
            border = QColor("#c4b5fd") if self.isSelected() else accent
            painter.setBrush(QBrush(fill))
            painter.setPen(QPen(border, 2.4 if self.isSelected() else 1.8, Qt.DashLine))
            painter.drawRoundedRect(rect, 10, 10)

            hdr = QRectF(rect.left(), rect.top(), rect.width(), 28)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(accent.red(), accent.green(), accent.blue(), 110)))
            painter.drawRoundedRect(hdr, 8, 8)
            painter.setPen(QColor("#f8fafc"))
            painter.setFont(QFont("PingFang SC", 10, QFont.Bold))
            painter.drawText(hdr.adjusted(10, 0, -10, 0), Qt.AlignVCenter, f"⚡ {self.params['label']}  [with ops.parallel():]")

            painter.setPen(QColor("#cbd5e1"))
            painter.setFont(QFont("PingFang SC", 9))
            painter.drawText(
                QRectF(rect.left() + 10, rect.bottom() - 22, rect.width() - 20, 18),
                Qt.AlignVCenter,
                format_task_block_summary(self.block_type, self.params),
            )
            return

        bg_map = {
            "constraint": QColor("#29210c"),
            "init_op": QColor("#131e30"),
            "cycle": QColor("#0d2621"),
        }
        bg = bg_map.get(self.kind, QColor("#131e30"))
        border = QColor("#f8fafc") if self.isSelected() else accent
        painter.setBrush(QBrush(bg))
        painter.setPen(QPen(border, 2.4 if self.isSelected() else 1.6))
        painter.drawRoundedRect(rect, 9, 9)

        stripe = QRectF(rect.left() + 1, rect.top() + 1, 7, rect.height() - 2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(accent))
        painter.drawRoundedRect(stripe, 4, 4)

        painter.setPen(QColor("#f1f5f9"))
        painter.setFont(QFont("PingFang SC", 10, QFont.Bold))
        painter.drawText(QRectF(rect.left() + 16, rect.top() + 7, rect.width() - 24, 22), Qt.AlignVCenter, self.meta["title"])

        painter.setPen(QColor("#94a3b8"))
        painter.setFont(QFont("Menlo", 9))
        painter.drawText(
            QRectF(rect.left() + 16, rect.top() + 31, rect.width() - 24, rect.height() - 36),
            Qt.AlignVCenter | Qt.TextWordWrap,
            format_task_block_summary(self.block_type, self.params),
        )

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.geometry_changed.emit()
        return super().itemChange(change, value)


def _emit_init_op_stmt(block: TaskBlockItem, indent: str = "    ") -> str:
    bt = block.block_type
    p = block.params
    if bt == "particle_source":
        return (
            f"{indent}ops.particle_source(particle={p['particle']!r}, dose={p['dose']}, "
            f"duration_ns={p['duration_ns']}, energy_kev={p['energy_kev']}, "
            f"position=({p['pos_x']}, {p['pos_y']}, {p['pos_z']}))"
        )
    if bt == "ray_source":
        return (
            f"{indent}ops.ray_source(ray_type={p['ray_type']!r}, dose={p['dose']}, "
            f"duration_ns={p['duration_ns']}, energy_kev={p['energy_kev']}, "
            f"position=({p['pos_x']}, {p['pos_y']}, {p['pos_z']}))"
        )
    if bt == "place_molecule":
        mol = p["custom_formula"].strip() or p["molecule"]
        return f"{indent}ops.place_molecule({mol!r}, dose={p['dose']}, position=({p['pos_x']}, {p['pos_y']}, {p['pos_z']}))"
    if bt == "remove_molecule":
        mol = p["custom_formula"].strip() or p["molecule"]
        dose_expr = "None" if p.get("clear_all") else str(p["dose"])
        return (
            f"{indent}ops.remove_molecule({mol!r}, dose={dose_expr}, "
            f"position=({p['pos_x']}, {p['pos_y']}, {p['pos_z']}), radius={p['radius']})"
        )
    if bt == "set_ph":
        return f"{indent}ops.set_ph({p['ph']})"
    if bt == "set_temperature":
        return f"{indent}ops.set_temperature({p['temp_c']})"
    if bt == "delay":
        if float(p.get("duration_fs", 0.0)) > 0.0:
            return f"{indent}ops.delay(duration_ns={p['duration_ns']}, duration_fs={p['duration_fs']})"
        return f"{indent}ops.delay(duration_ns={p['duration_ns']})"
    return f"{indent}pass"


def generate_task_python(
    blocks: List[TaskBlockItem],
    task_name: str,
    description: str,
    scenario_id: str,
    starter_template: str,
) -> str:
    """Compile visual Task blocks into a standalone plain-Python Task module."""
    constraint_blocks = [b for b in blocks if b.kind == "constraint"]
    containers = [b for b in blocks if b.is_container]
    init_ops = [b for b in blocks if b.kind == "init_op"]
    cycles = sorted([b for b in blocks if b.kind == "cycle"], key=lambda b: (b.pos().y(), b.pos().x()))

    # Material constraints (use last/first constraint block or defaults)
    cp = constraint_blocks[-1].params if constraint_blocks else TASK_BLOCK_DEFINITIONS["material_constraints"]["defaults"]
    allowed_els = _csv_to_list(str(cp.get("allowed_elements", "")))
    forbidden_els = _csv_to_list(str(cp.get("forbidden_elements", "")))
    allowed_mols = _csv_to_list(str(cp.get("allowed_molecules", "")))

    lines: List[str] = [
        f'"""Visual-Generated Task: {task_name}"""',
        "",
        "TASK_META = {",
        f"    'name': {task_name!r},",
        f"    'description': {description!r},",
        f"    'scenario_id': {scenario_id!r},",
        f"    'starter_template': {starter_template!r},",
        "}",
        "",
        "# 1. 本任务的物料与资源约束",
        "MATERIAL_CONSTRAINTS = {",
        f"    'max_batches': {int(cp['max_batches'])},",
        f"    'aliquots_per_batch': {int(cp['aliquots_per_batch'])},",
        f"    'allowed_elements': {allowed_els!r} if {bool(allowed_els)} else None,",
        f"    'forbidden_elements': {forbidden_els!r},",
        f"    'max_domains': {int(cp['max_domains'])},",
        f"    'max_clusters': {int(cp['max_clusters'])},",
        f"    'max_sequence_length': {int(cp['max_sequence_length'])},",
        f"    'allowed_molecules': {allowed_mols!r} if {bool(allowed_mols)} else None,",
        f"    'max_particle_dose': {float(cp['max_particle_dose'])},",
        f"    'max_ray_dose': {float(cp['max_ray_dose'])},",
        "}",
        "",
        "",
        "# 2. 初始环境状态（统一调用 core.lab_ops 库函数）",
        "def setup_initial_conditions(ops):",
    ]

    # Map init_ops into parallel containers if spatially inside
    container_children: Dict[int, List[TaskBlockItem]] = {c.block_id: [] for c in containers}
    standalone_ops: List[TaskBlockItem] = []
    for op in init_ops:
        center = op.scene_center()
        owner = None
        for cont in containers:
            if cont.scene_rect().contains(center):
                owner = cont
                break
        if owner is not None:
            container_children[owner.block_id].append(op)
        else:
            standalone_ops.append(op)

    top_init: List[Tuple[float, float, str, TaskBlockItem]] = []
    for c in containers:
        top_init.append((c.pos().y(), c.pos().x(), "container", c))
    for o in standalone_ops:
        top_init.append((o.pos().y(), o.pos().x(), "op", o))
    top_init.sort(key=lambda t: (t[0], t[1]))

    if not top_init:
        lines.append("    ops.set_temperature(25.0)")
        lines.append("    ops.set_ph(7.4)")
    else:
        for _, _, kind, node in top_init:
            if kind == "op":
                lines.append(_emit_init_op_stmt(node, indent="    "))
            else:
                children = sorted(container_children[node.block_id], key=lambda b: (b.pos().y(), b.pos().x()))
                lines.append(f"    # {node.params.get('label', 'Parallel')}")
                lines.append("    with ops.parallel():")
                if not children:
                    lines.append("        pass")
                else:
                    for ch in children:
                        lines.append(_emit_init_op_stmt(ch, indent="        "))

    lines.append("")
    lines.append("")
    lines.append("# 3. 自由交互 -> Testbed 多周期验收序列")
    lines.append("CYCLES = [")
    if not cycles:
        lines.append("    {'name': '周期 1：默认验收', 'testbed': 'preset::preset_hydrolysis_stress.py'},")
    else:
        for cyc in cycles:
            lines.append(
                f"    {{'name': {cyc.params['cycle_name']!r}, 'testbed': {cyc.params['testbed']!r}}},"
            )
    lines.append("]")
    lines.append("")
    return "\n".join(lines)


class _TaskCanvasView(QGraphicsView):
    def __init__(self, scene: QGraphicsScene, parent: QWidget = None) -> None:
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.Antialiasing, True)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, QColor("#0b111b"))
        grid = 24
        left = int(rect.left()) - (int(rect.left()) % grid)
        top = int(rect.top()) - (int(rect.top()) % grid)
        painter.setPen(QPen(QColor("#172233"), 1))
        for x in range(left, int(rect.right()), grid):
            painter.drawLine(x, int(rect.top()), x, int(rect.bottom()))
        for y in range(top, int(rect.bottom()), grid):
            painter.drawLine(int(rect.left()), y, int(rect.right()), y)


class TaskVisualEditorDialog(QDialog):
    """Drag-and-drop visual editor for generating plain-Python Task files."""

    task_saved = pyqtSignal(str)

    def __init__(self, parent: QWidget = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(i18n.t("task_editor_title"))
        self.resize(1400, 840)
        self._blocks: List[TaskBlockItem] = []
        self._arrows: List[QGraphicsPathItem] = []
        self._next_id = 1
        self._selected_block: Optional[TaskBlockItem] = None

        self._build_ui()
        self._load_default_task_flow()
        i18n.subscribe(self._on_i18n_changed)

    def _on_i18n_changed(self, _lang: str) -> None:
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        self.setWindowTitle(i18n.t("task_editor_title"))
        self.hdr_lbl.setText(i18n.t("task_editor_banner"))
        self.btn_auto_layout.setText(i18n.t("ed_auto_layout"))
        self.btn_delete.setText(i18n.t("ed_delete_block"))
        self.btn_clear.setText(i18n.t("ed_clear_canvas"))
        self.btn_reset_demo.setText(i18n.t("ed_reset_demo"))
        self.btn_save_usr.setText(i18n.t("ed_save_usr_task"))
        self.btn_export.setText(i18n.t("ed_export_py"))

    def closeEvent(self, event) -> None:
        i18n.unsubscribe(self._on_i18n_changed)
        super().closeEvent(event)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        top_bar = QHBoxLayout()
        self.hdr_lbl = QLabel(i18n.t("task_editor_banner"))
        self.hdr_lbl.setStyleSheet("color: #38bdf8; font-weight: bold; font-size: 13px;")
        top_bar.addWidget(self.hdr_lbl)
        top_bar.addStretch()

        self.btn_auto_layout = QPushButton(i18n.t("ed_auto_layout"))
        self.btn_auto_layout.clicked.connect(self._auto_layout)
        self.btn_delete = QPushButton(i18n.t("ed_delete_block"))
        self.btn_delete.clicked.connect(self._delete_selected)
        self.btn_clear = QPushButton(i18n.t("ed_clear_canvas"))
        self.btn_clear.clicked.connect(self._clear_all)
        self.btn_reset_demo = QPushButton(i18n.t("ed_reset_demo"))
        self.btn_reset_demo.clicked.connect(self._load_default_task_flow)
        for b in (self.btn_auto_layout, self.btn_delete, self.btn_clear, self.btn_reset_demo):
            top_bar.addWidget(b)
        root.addLayout(top_bar)

        splitter = QSplitter(Qt.Horizontal, self)

        # Left Palette
        pal = QWidget()
        pl = QVBoxLayout(pal)
        pl.setContentsMargins(6, 6, 6, 6)
        pl.setSpacing(5)

        pl.addWidget(QLabel("1. 物料约束节点:"))
        self._add_palette_btn(pl, "material_constraints")

        pl.addSpacing(6)
        pl.addWidget(QLabel("2. 初始环境条件 (Core Ops):"))
        for k in (
            "parallel",
            "set_temperature",
            "set_ph",
            "place_molecule",
            "remove_molecule",
            "particle_source",
            "ray_source",
            "delay",
        ):
            self._add_palette_btn(pl, k)

        pl.addSpacing(6)
        pl.addWidget(QLabel("3. 自由交互-Testbed 周期:"))
        self._add_palette_btn(pl, "task_cycle")
        pl.addStretch()
        splitter.addWidget(pal)

        # Center Canvas
        self.scene = QGraphicsScene(0, 0, 960, 1400, self)
        self.scene.selectionChanged.connect(self._on_selection_changed)
        self.view = _TaskCanvasView(self.scene, self)
        splitter.addWidget(self.view)

        # Right Inspector + Live Code
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(6, 6, 6, 6)
        rl.setSpacing(8)

        meta_frame = QFrame()
        meta_frame.setObjectName("ActionBar")
        mf = QFormLayout(meta_frame)
        mf.setContentsMargins(8, 8, 8, 8)
        self.edit_task_name = QLineEdit("自定义多周期科研任务")
        self.edit_task_name.textChanged.connect(self.refresh_generated_code)
        self.edit_task_desc = QLineEdit("由可视化 Task 编辑器生成的多周期任务")
        self.edit_task_desc.textChanged.connect(self.refresh_generated_code)
        self.combo_scenario = QComboBox()
        self.combo_scenario.addItems(["hydrolysis", "pp_fusion"])
        self.combo_scenario.currentTextChanged.connect(self.refresh_generated_code)
        self.combo_starter = QComboBox()
        self.combo_starter.addItems(["hydrolysis", "pp_fusion", "lib::photosystem_ii", "lib::hemoglobin"])
        self.combo_starter.currentTextChanged.connect(self.refresh_generated_code)

        mf.addRow("Task 名称:", self.edit_task_name)
        mf.addRow("任务说明:", self.edit_task_desc)
        mf.addRow("默认场景:", self.combo_scenario)
        mf.addRow("初始代码模板:", self.combo_starter)
        rl.addWidget(meta_frame)

        insp_hdr = QLabel("选中框参数属性 (Inspector)")
        insp_hdr.setStyleSheet("color: #fbbf24; font-weight: bold;")
        rl.addWidget(insp_hdr)

        self.inspector_container = QWidget()
        self.inspector_form = QFormLayout(self.inspector_container)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.inspector_container)
        scroll.setMinimumHeight(200)
        rl.addWidget(scroll, stretch=2)

        code_hdr = QLabel("实时生成的 Task Python 代码")
        code_hdr.setStyleSheet("color: #34d399; font-weight: bold;")
        rl.addWidget(code_hdr)

        self.code_preview = QPlainTextEdit()
        self.code_preview.setReadOnly(True)
        font = QFont("Menlo", 10)
        font.setStyleHint(QFont.Monospace)
        self.code_preview.setFont(font)
        self._highlighter = PythonSyntaxHighlighter(self.code_preview.document())
        rl.addWidget(self.code_preview, stretch=3)

        save_row = QHBoxLayout()
        self.btn_save_usr = QPushButton(i18n.t("ed_save_usr_task"))
        self.btn_save_usr.setObjectName("PrimaryButton")
        self.btn_save_usr.clicked.connect(self._on_save_usr)
        self.btn_export = QPushButton(i18n.t("ed_export_py"))
        self.btn_export.clicked.connect(self._on_export)
        save_row.addWidget(self.btn_save_usr)
        save_row.addWidget(self.btn_export)
        rl.addLayout(save_row)

        splitter.addWidget(right)
        splitter.setSizes([240, 620, 490])
        root.addWidget(splitter, stretch=1)

    def _add_palette_btn(self, layout: QVBoxLayout, key: str) -> None:
        meta = TASK_BLOCK_DEFINITIONS[key]
        btn = QPushButton(f"+ {meta['title']}")
        btn.setStyleSheet(
            f"QPushButton {{ text-align: left; border-left: 4px solid {meta['color']}; padding: 5px 8px; }}"
        )
        btn.clicked.connect(lambda _=False, k=key: self.add_block(k))
        layout.addWidget(btn)

    def add_block(
        self,
        block_type: str,
        params: Optional[Dict[str, Any]] = None,
        pos: Optional[QPointF] = None,
    ) -> TaskBlockItem:
        if pos is None:
            y_next = 30.0
            for b in self._blocks:
                y_next = max(y_next, b.pos().y() + b.boundingRect().height() + 20.0)
            x_def = 70.0 if block_type == "parallel" else 95.0
            pos = QPointF(x_def, y_next)

        if block_type == "task_cycle" and params is None:
            cyc_num = sum(1 for b in self._blocks if b.kind == "cycle") + 1
            params = {"cycle_name": f"周期 {cyc_num}：阶段验收"}

        item = TaskBlockItem(self._next_id, block_type, params=params, pos=pos)
        self._next_id += 1
        item.geometry_changed.connect(self._on_canvas_changed)
        self.scene.addItem(item)
        self._blocks.append(item)
        self.scene.clearSelection()
        item.setSelected(True)
        self._on_canvas_changed()
        return item

    def _clear_all(self) -> None:
        for b in list(self._blocks):
            self.scene.removeItem(b)
        self._blocks.clear()
        self._selected_block = None
        self._rebuild_inspector(None)
        self._on_canvas_changed()

    def _delete_selected(self) -> None:
        sel = [i for i in self.scene.selectedItems() if isinstance(i, TaskBlockItem)]
        for item in sel:
            if item in self._blocks:
                self._blocks.remove(item)
            self.scene.removeItem(item)
        self._selected_block = None
        self._rebuild_inspector(None)
        self._on_canvas_changed()

    def _auto_layout(self) -> None:
        constraints = [b for b in self._blocks if b.kind == "constraint"]
        containers = [b for b in self._blocks if b.is_container]
        init_ops = [b for b in self._blocks if b.kind == "init_op"]
        cycles = sorted([b for b in self._blocks if b.kind == "cycle"], key=lambda b: b.pos().y())

        in_cont: Dict[int, List[TaskBlockItem]] = {c.block_id: [] for c in containers}
        standalone: List[TaskBlockItem] = []
        for op in init_ops:
            owner = None
            for c in containers:
                if c.scene_rect().contains(op.scene_center()):
                    owner = c
                    break
            if owner is not None:
                in_cont[owner.block_id].append(op)
            else:
                standalone.append(op)

        y = 25.0
        for c_blk in constraints:
            c_blk.setPos(90.0, y)
            y += c_blk.boundingRect().height() + 24.0

        for item in sorted(containers + standalone, key=lambda b: b.pos().y()):
            if item.is_container:
                ch_list = sorted(in_cont[item.block_id], key=lambda b: b.pos().y())
                item.params["box_height"] = max(140.0, 56.0 + len(ch_list) * 82.0)
                item.update_box_size()
                item.setPos(70.0, y)
                cy = y + 34.0
                for ch in ch_list:
                    ch.setPos(100.0, cy)
                    cy += ch.boundingRect().height() + 12.0
                y += item.boundingRect().height() + 24.0
            else:
                item.setPos(100.0, y)
                y += item.boundingRect().height() + 20.0

        for cyc in cycles:
            cyc.setPos(90.0, y)
            y += cyc.boundingRect().height() + 22.0

        self._on_canvas_changed()

    def _load_default_task_flow(self) -> None:
        self._clear_all()
        self.add_block("material_constraints", {"max_batches": 5, "forbidden_elements": "Th, U"}, QPointF(90, 25))
        self.add_block("place_molecule", {"molecule": "H2O", "dose": 20.0, "pos_z": 0.5}, QPointF(100, 128))
        self.add_block("parallel", {"label": "初始温压设定", "box_width": 320.0, "box_height": 215.0}, QPointF(70, 224))
        self.add_block("set_temperature", {"temp_c": 28.0}, QPointF(100, 260))
        self.add_block("set_ph", {"ph": 7.4}, QPointF(100, 340))
        self.add_block(
            "task_cycle",
            {"cycle_name": "周期 1：水解耐久初筛", "testbed": "preset::preset_hydrolysis_stress.py"},
            QPointF(90, 466),
        )
        self.add_block(
            "task_cycle",
            {"cycle_name": "周期 2：双场辐照终审", "testbed": "preset::preset_radiation_endurance.py"},
            QPointF(90, 564),
        )
        self._on_canvas_changed()

    def _on_canvas_changed(self) -> None:
        self._redraw_arrows()
        self.refresh_generated_code()

    def _redraw_arrows(self) -> None:
        for a in self._arrows:
            self.scene.removeItem(a)
        self._arrows.clear()

        containers = [b for b in self._blocks if b.is_container]
        top_nodes: List[TaskBlockItem] = []
        for b in self._blocks:
            if b.kind in ("constraint", "container", "cycle"):
                top_nodes.append(b)
            elif b.kind == "init_op":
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
            path.moveTo(p2)
            path.lineTo(QPointF(p2.x() - 6, p2.y() - 9))
            path.moveTo(p2)
            path.lineTo(QPointF(p2.x() + 6, p2.y() - 9))
            item = self.scene.addPath(path, pen)
            item.setZValue(0.5)
            self._arrows.append(item)

    def _on_selection_changed(self) -> None:
        sel = [i for i in self.scene.selectedItems() if isinstance(i, TaskBlockItem)]
        self._selected_block = sel[0] if sel else None
        self._rebuild_inspector(self._selected_block)

    def _rebuild_inspector(self, block: Optional[TaskBlockItem]) -> None:
        while self.inspector_form.count():
            ch = self.inspector_form.takeAt(0)
            if ch.widget():
                ch.widget().deleteLater()

        if block is None:
            self.inspector_form.addRow(QLabel("点击画布中的任意节点框即可调整参数。"))
            return

        p = block.params
        bt = block.block_type
        known_mols = list_known_molecules()

        def _spin_f(lbl: str, key: str, mn: float, mx: float, step: float = 1.0, dec: int = 2) -> None:
            sp = QDoubleSpinBox()
            sp.setDecimals(dec)
            sp.setRange(mn, mx)
            sp.setSingleStep(step)
            sp.setValue(float(p[key]))
            def _chg(v: float) -> None:
                p[key] = float(v)
                block.update_box_size()
                self._on_canvas_changed()
            sp.valueChanged.connect(_chg)
            self.inspector_form.addRow(lbl, sp)

        def _spin_i(lbl: str, key: str, mn: int, mx: int) -> None:
            sp = QSpinBox()
            sp.setRange(mn, mx)
            sp.setValue(int(p[key]))
            def _chg(v: int) -> None:
                p[key] = int(v)
                block.update()
                self.refresh_generated_code()
            sp.valueChanged.connect(_chg)
            self.inspector_form.addRow(lbl, sp)

        def _line(lbl: str, key: str, placeholder: str = "") -> None:
            le = QLineEdit(str(p.get(key, "")))
            le.setPlaceholderText(placeholder)
            def _chg(txt: str) -> None:
                p[key] = txt
                block.update()
                self.refresh_generated_code()
            le.textChanged.connect(_chg)
            self.inspector_form.addRow(lbl, le)

        def _combo(lbl: str, key: str, choices: List[str]) -> None:
            cb = QComboBox()
            cb.addItems(choices)
            idx = cb.findText(str(p[key]))
            if idx >= 0:
                cb.setCurrentIndex(idx)
            elif str(p[key]):
                cb.addItem(str(p[key]))
                cb.setCurrentIndex(cb.count() - 1)
            def _chg(txt: str) -> None:
                p[key] = txt
                block.update()
                self.refresh_generated_code()
            cb.currentTextChanged.connect(_chg)
            self.inspector_form.addRow(lbl, cb)

        def _check(lbl: str, key: str) -> None:
            chk = QCheckBox()
            chk.setChecked(bool(p[key]))
            def _chg(v: bool) -> None:
                p[key] = bool(v)
                block.update()
                self.refresh_generated_code()
            chk.toggled.connect(_chg)
            self.inspector_form.addRow(lbl, chk)

        if bt == "material_constraints":
            _spin_i("最大合成批次:", "max_batches", 1, 50)
            _spin_i("每批样品管数:", "aliquots_per_batch", 1, 12)
            _line("允许元素 (逗号分隔):", "allowed_elements", "留空表示全周期表元素开放")
            _line("禁用元素 (逗号分隔):", "forbidden_elements", "如 Th, U, Pu")
            _spin_i("最大多肽结构域数:", "max_domains", 1, 20)
            _spin_i("最大金属簇数:", "max_clusters", 1, 16)
            _spin_i("单域最大序列长度:", "max_sequence_length", 12, 300)
            _line("允许投放分子 (逗号分隔):", "allowed_molecules", "留空表示不限")
            _spin_f("最大粒子源剂量:", "max_particle_dose", 1.0, 1000.0, 10.0)
            _spin_f("最大射线源剂量:", "max_ray_dose", 1.0, 1000.0, 10.0)
        elif bt == "parallel":
            _line("并行框标题:", "label")
            _spin_f("宽度 (px):", "box_width", 240, 640, 20, 0)
            _spin_f("高度 (px):", "box_height", 120, 640, 20, 0)
        elif bt == "particle_source":
            _combo("粒子类型:", "particle", ["proton", "neutron", "alpha", "electron", "positron"])
            _spin_f("剂量:", "dose", 0.0, 500.0, 2.0)
            _spin_f("时长 (ns):", "duration_ns", 0.1, 1000.0, 1.0)
            _spin_f("能量 (keV):", "energy_kev", 1.0, 5000.0, 20.0)
            _spin_f("X (Å):", "pos_x", -50.0, 50.0, 0.5)
            _spin_f("Y (Å):", "pos_y", -50.0, 50.0, 0.5)
            _spin_f("Z (Å):", "pos_z", -50.0, 50.0, 0.5)
        elif bt == "ray_source":
            _combo("射线类型:", "ray_type", ["thz", "gamma", "xray", "uv", "microwave"])
            _spin_f("剂量:", "dose", 0.0, 500.0, 2.0)
            _spin_f("时长 (ns):", "duration_ns", 0.1, 1000.0, 1.0)
            _spin_f("能量 (keV):", "energy_kev", 0.01, 5000.0, 10.0)
            _spin_f("X (Å):", "pos_x", -50.0, 50.0, 0.5)
            _spin_f("Y (Å):", "pos_y", -50.0, 50.0, 0.5)
            _spin_f("Z (Å):", "pos_z", -50.0, 50.0, 0.5)
        elif bt == "place_molecule":
            _combo("预设分子:", "molecule", known_mols)
            _line("或自定义化学式:", "custom_formula", "如 C2H5OH（留空则用预设）")
            _spin_f("剂量 (mM):", "dose", 0.01, 500.0, 2.0)
            _spin_f("X (Å):", "pos_x", -50.0, 50.0, 0.5)
            _spin_f("Y (Å):", "pos_y", -50.0, 50.0, 0.5)
            _spin_f("Z (Å):", "pos_z", -50.0, 50.0, 0.5)
        elif bt == "remove_molecule":
            _combo("预设分子:", "molecule", known_mols)
            _line("或自定义化学式:", "custom_formula", "留空则用预设")
            _check("全部清除:", "clear_all")
            _spin_f("清除剂量 (mM):", "dose", 0.0, 500.0, 1.0)
            _spin_f("半径 (Å):", "radius", 0.5, 100.0, 1.0)
            _spin_f("X (Å):", "pos_x", -50.0, 50.0, 0.5)
            _spin_f("Y (Å):", "pos_y", -50.0, 50.0, 0.5)
            _spin_f("Z (Å):", "pos_z", -50.0, 50.0, 0.5)
        elif bt == "set_ph":
            _spin_f("初始 pH:", "ph", 0.0, 14.0, 0.2)
        elif bt == "set_temperature":
            _spin_f("初始温度 (°C):", "temp_c", -20.0, 180.0, 2.0)
        elif bt == "delay":
            _spin_f("延时 (ns):", "duration_ns", 0.0, 10000.0, 2.0)
            _spin_f("附加 fs:", "duration_fs", 0.0, 10000.0, 10.0)
        elif bt == "task_cycle":
            _line("周期名称:", "cycle_name")
            available_tbs = [e.key for e in scan_testbeds(include_usr=True) if e.is_valid]
            if not available_tbs:
                available_tbs = ["preset::preset_hydrolysis_stress.py"]
            _combo("本周期绑定 Testbed:", "testbed", available_tbs)

    def get_generated_code(self) -> str:
        return generate_task_python(
            blocks=self._blocks,
            task_name=self.edit_task_name.text().strip() or "CustomTask",
            description=self.edit_task_desc.text().strip(),
            scenario_id=self.combo_scenario.currentText(),
            starter_template=self.combo_starter.currentText(),
        )

    def refresh_generated_code(self) -> None:
        self.code_preview.setPlainText(self.get_generated_code())

    def _on_save_usr(self) -> None:
        filename, ok = QInputDialog.getText(
            self,
            "保存到 usr/task/",
            "输入 Task 文件名 (保存至 git 忽略的 usr/task/):",
            text="custom_visual_task.py",
        )
        if not ok or not filename.strip():
            return
        try:
            saved = save_usr_task(filename.strip(), self.get_generated_code())
        except Exception as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return
        self.task_saved.emit(str(saved))
        QMessageBox.information(
            self,
            "保存成功",
            f"Task Python 文件已生成并保存到:\n{saved}\n主窗口已自动刷新任务列表。",
        )

    def _on_export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "导出 Task Python 文件", "my_task.py", "Python Files (*.py)")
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
    dlg = TaskVisualEditorDialog()
    dlg.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
