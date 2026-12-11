"""Source editor with line numbers and SIC/XE syntax highlighting."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QSyntaxHighlighter, QTextCharFormat, QTextFormat
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from assembler.optab import OPTAB
from assembler.parser import parse_line

from . import theme


def _fmt(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
    fmt = QTextCharFormat()
    fmt.setForeground(QColor(color))
    if bold:
        fmt.setFontWeight(QFont.Weight.Bold)
    fmt.setFontItalic(italic)
    return fmt


class SicHighlighter(QSyntaxHighlighter):
    """Colours each field using the real parser, so highlighting matches assembly."""

    def __init__(self, document) -> None:
        super().__init__(document)
        c = theme.SYNTAX_COLORS
        self.formats = {
            "label": _fmt(c["label"], bold=True), "mnemonic": _fmt(c["mnemonic"], bold=True),
            "directive": _fmt(c["directive"], bold=True), "prefix": _fmt(c["prefix"], bold=True),
            "operand": _fmt(c["operand"]), "literal": _fmt(c["literal"]),
            "comment": _fmt(c["comment"], italic=True),
        }

    def highlightBlock(self, text: str) -> None:  # noqa: N802 (Qt override)
        line = parse_line(0, text)
        if line.is_comment:
            self.setFormat(0, len(text), self.formats["comment"])
            return
        if not line.is_statement:
            return
        cursor = 0
        if line.label:
            self.setFormat(0, len(line.label), self.formats["label"])
            cursor = len(line.label)
        if line.op:
            op_text = line.op_text
            start = text.upper().find(op_text.upper(), cursor)
            if start >= 0:
                if line.prefix:
                    self.setFormat(start, len(line.prefix), self.formats["prefix"])
                kind = "mnemonic" if line.op in OPTAB else "directive"
                self.setFormat(start + len(line.prefix), len(line.op), self.formats[kind])
                cursor = start + len(op_text)
        if line.operand:
            first = line.operand.split(",")[0]
            start = text.find(first, cursor)
            if start >= 0:
                style = "literal" if "'" in line.operand else "operand"
                self.setFormat(start, len(text) - start, self.formats[style])
                cursor = start + len(line.operand)
        if line.comment:
            start = text.rfind(line.comment)
            if start >= cursor:
                self.setFormat(start, len(line.comment), self.formats["comment"])


class _LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor") -> None:
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event) -> None:  # noqa: N802
        self.editor.paint_line_numbers(event)


class CodeEditor(QPlainTextEdit):
    """QPlainTextEdit with a line-number gutter and current-line highlight."""

    def __init__(self, read_only: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setFont(theme.mono_font(11))
        self.setReadOnly(read_only)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._gutter = _LineNumberArea(self)
        self._marked_lines: dict[int, str] = {}
        self.highlighter = SicHighlighter(self.document())
        self.blockCountChanged.connect(self._update_gutter_width)
        self.updateRequest.connect(self._update_gutter)
        self.cursorPositionChanged.connect(self._refresh_selections)
        self._update_gutter_width()
        self._refresh_selections()

    # ----------------------------------------------------------------- gutter
    def line_number_width(self) -> int:
        digits = max(3, len(str(max(1, self.blockCount()))))
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_gutter_width(self, *_args) -> None:
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def _update_gutter(self, rect: QRect, dy: int) -> None:
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._gutter.setGeometry(QRect(cr.left(), cr.top(), self.line_number_width(), cr.height()))

    def paint_line_numbers(self, event) -> None:
        painter = QPainter(self._gutter)
        painter.fillRect(event.rect(), QColor(theme.PANEL_ALT))
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        height = self.fontMetrics().height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                status = self._marked_lines.get(number + 1)
                painter.setPen(theme.color(status) if status else QColor(theme.TEXT_DIM))
                painter.drawText(0, top, self._gutter.width() - 6, height,
                                 Qt.AlignmentFlag.AlignRight, str(number + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            number += 1
        painter.end()

    # ------------------------------------------------------------ highlighting
    def mark_lines(self, marks: dict[int, str]) -> None:
        """Colour line numbers / backgrounds, e.g. {12: "error"}."""
        self._marked_lines = dict(marks)
        self._refresh_selections()
        self._gutter.update()

    def go_to_line(self, line_no: int) -> None:
        block = self.document().findBlockByNumber(max(0, line_no - 1))
        cursor = self.textCursor()
        cursor.setPosition(block.position())
        self.setTextCursor(cursor)
        self.centerCursor()

    def _refresh_selections(self) -> None:
        selections = []
        for line_no, status in self._marked_lines.items():
            background = theme.STATUS_BACKGROUNDS.get(status)
            if not background:
                continue
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(QColor(background))
            selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            cursor = self.textCursor()
            cursor.setPosition(self.document().findBlockByNumber(line_no - 1).position())
            selection.cursor = cursor
            selections.append(selection)
        current = QTextEdit.ExtraSelection()
        current.format.setBackground(QColor(theme.PANEL_ALT))
        current.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        current.cursor = self.textCursor()
        current.cursor.clearSelection()
        selections.append(current)
        self.setExtraSelections(selections)
