"""Left panel: Scenario / usr selector, syntax-highlighted Python editor, and simulation controls."""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

from PyQt5.QtCore import QRect, QSize, Qt, pyqtSignal
from PyQt5.QtGui import (
    QColor,
    QFont,
    QPainter,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextDocument,
)
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from localization import i18n


class PythonSyntaxHighlighter(QSyntaxHighlighter):
    """Dark-theme syntax highlighter tuned for Python & ProteinLab schema classes."""

    def __init__(self, document: QTextDocument) -> None:
        super().__init__(document)
        self._rules: List[Tuple[re.Pattern, QTextCharFormat]] = []

        def _fmt(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            if bold:
                fmt.setFontWeight(QFont.Bold)
            if italic:
                fmt.setFontItalic(True)
            return fmt

        kw_fmt = _fmt("#c084fc", bold=True)
        keywords = [
            "class", "from", "import", "True", "False", "None",
            "and", "or", "not", "pass", "as",
        ]
        for kw in keywords:
            self._rules.append((re.compile(rf"\b{kw}\b"), kw_fmt))

        schema_fmt = _fmt("#38bdf8", bold=True)
        schema_classes = [
            "PeptideDomain", "MetalCluster", "PulseProtocol",
            "BufferConditions", "OxygenExhaustChannel", "SupramolecularAssembly",
        ]
        for sc in schema_classes:
            self._rules.append((re.compile(rf"\b{sc}\b"), schema_fmt))

        cls_name_fmt = _fmt("#fbbf24", bold=True)
        self._rules.append((re.compile(r"(?<=\bclass\s)[A-Za-z_][A-Za-z0-9_]*"), cls_name_fmt))

        num_fmt = _fmt("#fb923c")
        self._rules.append((re.compile(r"\b-?\d+(\.\d+)?([eE][+-]?\d+)?\b"), num_fmt))

        str_fmt = _fmt("#34d399")
        self._rules.append((re.compile(r'"[^"\\]*(\\.[^"\\]*)*"'), str_fmt))
        self._rules.append((re.compile(r"'[^'\\]*(\\.[^'\\]*)*'"), str_fmt))

        self._comment_fmt = _fmt("#64748b", italic=True)
        self._rules.append((re.compile(r"#[^\n]*"), self._comment_fmt))

        self._triple_double = re.compile(r'"""')
        self._triple_single = re.compile(r"'''")
        self._docstring_fmt = _fmt("#5eead4", italic=True)

    def highlightBlock(self, text: str) -> None:
        for pattern, fmt in self._rules:
            for match in pattern.finditer(text):
                self.setFormat(match.start(), match.end() - match.start(), fmt)

        # Multi-line triple-quoted docstrings
        self.setCurrentBlockState(0)
        for state_id, delim in ((1, '"""'), (2, "'''")):
            start = 0
            if self.previousBlockState() == state_id:
                end = text.find(delim)
                if end == -1:
                    self.setFormat(0, len(text), self._docstring_fmt)
                    self.setCurrentBlockState(state_id)
                    return
                self.setFormat(0, end + 3, self._docstring_fmt)
                start = end + 3

            while start < len(text):
                idx = text.find(delim, start)
                if idx == -1:
                    break
                end = text.find(delim, idx + 3)
                if end == -1:
                    self.setFormat(idx, len(text) - idx, self._docstring_fmt)
                    self.setCurrentBlockState(state_id)
                    return
                self.setFormat(idx, end - idx + 3, self._docstring_fmt)
                start = end + 3


class _LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditorWidget") -> None:
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event) -> None:
        self._editor.line_number_area_paint_event(event)


class CodeEditorWidget(QPlainTextEdit):
    """Monospace QPlainTextEdit with line numbers and Python syntax highlighting."""

    def __init__(self, parent: QWidget = None) -> None:
        super().__init__(parent)
        font = QFont("Menlo", 11)
        font.setStyleHint(QFont.Monospace)
        self.setFont(font)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)

        self._line_number_area = _LineNumberArea(self)
        self._highlighter = PythonSyntaxHighlighter(self.document())

        self.blockCountChanged.connect(self._update_line_number_area_width)
        self.updateRequest.connect(self._update_line_number_area)
        self._update_line_number_area_width(0)

    def line_number_area_width(self) -> int:
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_line_number_area_width(self, _: int) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self._line_number_area.scroll(0, dy)
        else:
            self._line_number_area.update(0, rect.y(), self._line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_line_number_area_width(0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._line_number_area.setGeometry(
            QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height())
        )

    def line_number_area_paint_event(self, event) -> None:
        painter = QPainter(self._line_number_area)
        painter.fillRect(event.rect(), QColor("#0d131c"))
        block = self.firstVisibleBlock()
        block_num = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())

        painter.setPen(QColor("#475569"))
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.drawText(
                    0,
                    top,
                    self._line_number_area.width() - 6,
                    self.fontMetrics().height(),
                    Qt.AlignRight,
                    str(block_num + 1),
                )
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            block_num += 1


class DesignCodePanel(QWidget):
    """Left column widget: scenario/usr switcher, Python editor, and simulation triggers."""

    synthesize_requested = pyqtSignal(str)
    advance_time_requested = pyqtSignal(float)
    reset_budget_requested = pyqtSignal()
    usr_scan_toggled = pyqtSignal(bool)
    usr_refresh_requested = pyqtSignal()
    save_usr_requested = pyqtSignal(str, str)

    def __init__(self, parent: QWidget = None) -> None:
        super().__init__(parent)
        self._templates: Dict[str, str] = {}
        self._descriptions: Dict[str, str] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.header = QLabel(i18n.t("code_header"))
        self.header.setObjectName("PanelHeader")
        layout.addWidget(self.header)

        # Scenario selector row
        sel_row = QHBoxLayout()
        self.sel_label = QLabel(i18n.t("scenario_tpl_label"))
        self.scenario_combo = QComboBox()
        self.scenario_combo.currentIndexChanged.connect(self._on_template_selected)
        sel_row.addWidget(self.sel_label)
        sel_row.addWidget(self.scenario_combo, stretch=1)
        layout.addLayout(sel_row)

        # usr/ scanning & saving controls
        usr_row = QHBoxLayout()
        self.usr_scan_checkbox = QCheckBox(i18n.t("usr_scan_chk"))
        self.usr_scan_checkbox.setChecked(True)
        self.usr_scan_checkbox.toggled.connect(self.usr_scan_toggled.emit)
        self.btn_refresh_usr = QPushButton(i18n.t("usr_refresh_btn"))
        self.btn_refresh_usr.setObjectName("SecondaryButton")
        self.btn_refresh_usr.clicked.connect(self.usr_refresh_requested.emit)
        self.btn_save_usr = QPushButton(i18n.t("usr_save_btn"))
        self.btn_save_usr.setObjectName("SecondaryButton")
        self.btn_save_usr.clicked.connect(self._on_save_usr_clicked)
        usr_row.addWidget(self.usr_scan_checkbox)
        usr_row.addStretch()
        usr_row.addWidget(self.btn_refresh_usr)
        usr_row.addWidget(self.btn_save_usr)
        layout.addLayout(usr_row)

        # Scenario brief banner
        self.desc_label = QLabel("")
        self.desc_label.setWordWrap(True)
        self.desc_label.setObjectName("ScenarioBrief")
        layout.addWidget(self.desc_label)

        # Syntax-highlighted Python code editor
        self.editor = CodeEditorWidget()
        layout.addWidget(self.editor, stretch=1)

        # Action buttons frame
        btn_frame = QFrame()
        btn_frame.setObjectName("ActionBar")
        btn_layout = QVBoxLayout(btn_frame)
        btn_layout.setContentsMargins(8, 8, 8, 8)
        btn_layout.setSpacing(6)

        self.btn_synthesize = QPushButton(i18n.t("synth_btn"))
        self.btn_synthesize.setObjectName("PrimaryButton")
        self.btn_synthesize.clicked.connect(lambda: self.synthesize_requested.emit(self.editor.toPlainText()))
        btn_layout.addWidget(self.btn_synthesize)

        time_row = QHBoxLayout()
        self.btn_step_fs = QPushButton(i18n.t("step_fs_btn"))
        self.btn_step_fs.setObjectName("AccentButton")
        self.btn_step_fs.setToolTip("飞秒尺度：推演太赫兹锁相双级镊波包压缩与自旋阻挫量子演化")
        self.btn_step_fs.clicked.connect(lambda: self.advance_time_requested.emit(10.0))

        self.btn_step_ns = QPushButton(i18n.t("step_ns_btn"))
        self.btn_step_ns.setObjectName("AccentButton")
        self.btn_step_ns.setToolTip("纳秒尺度：推演催化放氧、O*自由基氧化累积与511 keV辐射损伤演化")
        self.btn_step_ns.clicked.connect(lambda: self.advance_time_requested.emit(1.0e7))

        time_row.addWidget(self.btn_step_fs)
        time_row.addWidget(self.btn_step_ns)
        btn_layout.addLayout(time_row)

        self.btn_reset = QPushButton(i18n.t("reset_btn"))
        self.btn_reset.setObjectName("DangerButton")
        self.btn_reset.clicked.connect(self.reset_budget_requested.emit)
        btn_layout.addWidget(self.btn_reset)

        layout.addWidget(btn_frame)

    def retranslate_ui(self) -> None:
        self.header.setText(i18n.t("code_header"))
        self.sel_label.setText(i18n.t("scenario_tpl_label"))
        self.usr_scan_checkbox.setText(i18n.t("usr_scan_chk"))
        self.btn_refresh_usr.setText(i18n.t("usr_refresh_btn"))
        self.btn_save_usr.setText(i18n.t("usr_save_btn"))
        self.btn_synthesize.setText(i18n.t("synth_btn"))
        self.btn_step_fs.setText(i18n.t("step_fs_btn"))
        self.btn_step_ns.setText(i18n.t("step_ns_btn"))
        self.btn_reset.setText(i18n.t("reset_btn"))

    def populate_templates(
        self,
        items: List[Tuple[str, str, str, str]],
        preserve_code: bool = False,
    ) -> None:
        """Populate selector with list of (key, title, description, source_code)."""
        current_key = self.scenario_combo.currentData()
        self.scenario_combo.blockSignals(True)
        self.scenario_combo.clear()
        self._templates.clear()
        self._descriptions.clear()

        for key, title, desc, code in items:
            self._templates[key] = code
            self._descriptions[key] = desc
            self.scenario_combo.addItem(title, key)

        if current_key and current_key in self._templates:
            idx = self.scenario_combo.findData(current_key)
            if idx >= 0:
                self.scenario_combo.setCurrentIndex(idx)
        self.scenario_combo.blockSignals(False)

        if not preserve_code and self.scenario_combo.count() > 0:
            self._on_template_selected(self.scenario_combo.currentIndex())

    def _on_template_selected(self, index: int) -> None:
        if index < 0:
            return
        key = self.scenario_combo.itemData(index)
        if key in self._templates:
            self.editor.setPlainText(self._templates[key])
            self.desc_label.setText(self._descriptions.get(key, ""))

    def _on_save_usr_clicked(self) -> None:
        filename, ok = QInputDialog.getText(
            self,
            "保存到 usr/ 目录",
            "输入自定义设计文件名 (将保存至 git 忽略的 usr/ 目录):",
            text="my_custom_design.py",
        )
        if not ok or not filename.strip():
            return
        code = self.editor.toPlainText()
        if not code.strip():
            QMessageBox.warning(self, "空代码", "编辑器内容为空，无法保存。")
            return
        self.save_usr_requested.emit(filename.strip(), code)
