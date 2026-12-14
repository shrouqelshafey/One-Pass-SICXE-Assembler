

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGroupBox, QLabel, QPlainTextEdit, QSplitter, QVBoxLayout, QWidget

from . import theme
from .source_view import CodeEditor
from .view_models import DECISION_HEADERS, decision_detail, decision_rows
from .widgets import DataTable


class RearrangementView(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.result = None   # rearrange.RearrangementResult
        layout = QVBoxLayout(self)
        self.summary = QLabel("Assemble a program to see the rearrangement report.")
        self.summary.setObjectName("dim")
        layout.addWidget(self.summary)

        vertical = QSplitter(Qt.Orientation.Vertical) #divides the screen
        sources = QSplitter(Qt.Orientation.Horizontal)
        self.original = CodeEditor(read_only=True)
        self.rearranged = CodeEditor(read_only=True)
        sources.addWidget(self._boxed("Original source", self.original))
        sources.addWidget(self._boxed("Rearranged source (what the one-pass assembler reads)",
                                      self.rearranged))
        vertical.addWidget(sources)

        self.table = DataTable(DECISION_HEADERS, stretch_column=7, monospace_columns=(3, 6)) #Creates a table showing the variables and their rearrangement decisions.
        self.table.itemSelectionChanged.connect(self._selection_changed) #It means whenever the user selects a row in the table, the function _selection_changed() runs
        vertical.addWidget(self._boxed("Variable definitions (R1 rules 2 and 3)", self.table))
        #It displays the explanation of why a selected variable moved or did not move.
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setFont(theme.mono_font())
        self.detail.setPlaceholderText("Select a variable to see why it was or was not moved.")
        vertical.addWidget(self._boxed("Decision details", self.detail))
        vertical.setSizes([320, 220, 110])
        layout.addWidget(vertical, 1)

    @staticmethod
    def _boxed(title: str, widget: QWidget) -> QGroupBox:
        box = QGroupBox(title)
        QVBoxLayout(box).addWidget(widget)
        return box

    def set_result(self, result) -> None:
        self.result = result
        self.original.setPlainText("\n".join(line.raw for line in result.original_lines)) #Display both versions of the code
        self.rearranged.setPlainText(result.rearranged_text.rstrip("\n"))
        moved_new = {d.new_line_no: "ok" for d in result.moved if d.new_line_no} #Gets the new line numbers of moved variables and highlights them in green.
        self.rearranged.mark_lines(moved_new)
        self.original.mark_lines({d.original_line_no: "ok" if d.moved else "warn"
                                  for d in result.decisions})
        self.table.set_rows(decision_rows(result.decisions))
        self.summary.setText(f"{len(result.moved)} of {len(result.decisions)} labeled data "
                             f"definitions moved to just after START. Green = moved, "
                             f"amber = kept in place.")
        self.detail.clear()

    def _selection_changed(self) -> None: #Displays details when the user selects a variable.
        if self.result is None:
            return
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        decision = self.result.decisions[rows[0].row()]
        self.detail.setPlainText(decision_detail(decision))
        self.original.go_to_line(decision.original_line_no)
        if decision.new_line_no:
            self.rearranged.go_to_line(decision.new_line_no)
