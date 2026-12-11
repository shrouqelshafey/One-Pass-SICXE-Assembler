"""Final LITTAB viewer."""

from __future__ import annotations

from PySide6.QtWidgets import QGroupBox, QVBoxLayout, QWidget

from .view_models import LITERAL_HEADERS, literal_rows
from .widgets import DataTable


class LiteralTableView(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.table = DataTable(LITERAL_HEADERS, stretch_column=5, monospace_columns=(1, 3))
        box = QGroupBox("LITTAB (final state; pool order = order of first use)")
        QVBoxLayout(box).addWidget(self.table)
        QVBoxLayout(self).addWidget(box)

    def set_rows(self, rows) -> None:
        self.table.set_rows(literal_rows(rows))
