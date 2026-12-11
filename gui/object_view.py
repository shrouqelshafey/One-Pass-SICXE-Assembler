"""Object program viewer: records table, raw text, copy and save."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QGroupBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
    QSplitter, QVBoxLayout, QWidget,
)

from . import theme
from .view_models import RECORD_HEADERS, record_rows
from .widgets import DataTable


class ObjectProgramView(QWidget):
    saveRequested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.result = None   # engine.AssemblyResult
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.spaced = QCheckBox("Blanks between fields (readable view; files are compact by default)")
        self.spaced.setChecked(False)
        self.spaced.toggled.connect(self._refresh_text)
        copy_btn = QPushButton("Copy to clipboard")
        copy_btn.clicked.connect(self.copy)
        save_btn = QPushButton("Save object program...")
        save_btn.clicked.connect(self.saveRequested.emit)
        legend = QLabel("Purple = correction record; mask is in half-byte units (hover a row).")
        legend.setObjectName("dim")
        bar.addWidget(self.spaced)
        bar.addStretch(1)
        bar.addWidget(legend)
        bar.addWidget(copy_btn)
        bar.addWidget(save_btn)
        layout.addLayout(bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = DataTable(RECORD_HEADERS, stretch_column=4, monospace_columns=(1, 2, 3, 4))
        box = QGroupBox("Records in production order (never sorted)")
        QVBoxLayout(box).addWidget(self.table)
        splitter.addWidget(box)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setFont(theme.mono_font(11))
        box = QGroupBox("Object file")
        QVBoxLayout(box).addWidget(self.text)
        splitter.addWidget(box)
        splitter.setSizes([380, 200])
        layout.addWidget(splitter, 1)

    def set_result(self, result) -> None:
        self.result = result
        final = result.history[-1].records if result.history else ()
        self.table.set_rows(record_rows(final))
        self._refresh_text()

    def object_text(self) -> str:
        return self.result.object_text(self.spaced.isChecked()) if self.result else ""

    def copy(self) -> None:
        QApplication.clipboard().setText(self.object_text())

    def _refresh_text(self, *_args) -> None:
        self.text.setPlainText(self.object_text())
