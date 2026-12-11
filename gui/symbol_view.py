"""Final SYMTAB viewer with reference details."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGroupBox, QPlainTextEdit, QSplitter, QVBoxLayout, QWidget

from . import theme
from .view_models import SYMBOL_HEADERS, symbol_rows
from .widgets import DataTable


class SymbolTableView(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.rows = ()
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = DataTable(SYMBOL_HEADERS, stretch_column=3, monospace_columns=(1,))
        self.table.itemSelectionChanged.connect(self._show_detail)
        box = QGroupBox("SYMTAB (final state; undefined symbols in red)")
        QVBoxLayout(box).addWidget(self.table)
        splitter.addWidget(box)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setFont(theme.mono_font())
        self.detail.setPlaceholderText("Select a symbol to see its references.")
        splitter.addWidget(self.detail)
        splitter.setSizes([400, 120])
        QVBoxLayout(self).addWidget(splitter)

    def set_rows(self, rows) -> None:
        self.rows = rows
        self.table.set_rows(symbol_rows(rows))
        self.detail.clear()

    def _show_detail(self) -> None:
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            return
        row = self.rows[selected[0].row()]
        address = f"{row.address:06X}" if row.address is not None else "(none)"
        text = [f"{row.name}: address {address}, {'defined' if row.defined else 'UNDEFINED'}"]
        if row.pending:
            text.append("Pending forward references (oldest first):")
            text += [f"  {ref}" for ref in row.pending]
        else:
            text.append("No pending forward references.")
        self.detail.setPlainText("\n".join(text))
