"""Main window: wires the views to the real assembler pipeline.

The window never computes object code itself: every table, record and trace
step it shows comes from :func:`assembler.pipeline.run_pipeline`, the same
function the command line uses.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QPushButton, QSplitter, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

from assembler.pipeline import print_diagnostics, run_pipeline, write_outputs

from . import theme
from .error_view import ErrorView
from .execution_view import ExecutionView
from .literal_view import LiteralTableView
from .object_view import ObjectProgramView
from .rearrangement_view import RearrangementView
from .source_view import CodeEditor
from .symbol_view import SymbolTableView
from .view_models import error_report_text, literal_table_text, summary_lines, symbol_table_text
from .widgets import Badge

PROJECT_DIR = Path(__file__).resolve().parents[1]
SAMPLES_DIR = PROJECT_DIR / "samples"
INPUT_DIR = PROJECT_DIR / "input"


class MainWindow(QMainWindow):
    TAB_SOURCE, TAB_R1, TAB_TRACE, TAB_TABLES, TAB_OBJECT, TAB_ERRORS, TAB_SUMMARY = range(7)

    def __init__(self, out_dir: Path) -> None:
        super().__init__()
        self.out_dir = out_dir
        self.source_path: Path | None = None
        self.result = None   # pipeline.PipelineResult
        self.setWindowTitle("One-Pass SIC/XE Assembler")
        self.resize(1400, 880)

        self._build_toolbar()
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(self._build_header())
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central)

        self.tabs.addTab(self._build_source_tab(), "Source")
        self.rearrangement_view = RearrangementView()
        self.tabs.addTab(self.rearrangement_view, "Rearrangement (R1)")
        self.execution_view = ExecutionView()
        self.tabs.addTab(self.execution_view, "Execution trace (R7)")
        self.tabs.addTab(self._build_tables_tab(), "Symbol && literal tables")
        self.object_view = ObjectProgramView()
        self.object_view.saveRequested.connect(self.save_object_program)
        self.tabs.addTab(self.object_view, "Object program")
        self.error_view = ErrorView()
        self.error_view.lineActivated.connect(self._show_line_in_trace)
        self.tabs.addTab(self.error_view, "Errors")
        self.tabs.addTab(self._build_summary_tab(), "Summary && export")
        self._set_results_available(False)
        self.statusBar().showMessage("Open a source file (Ctrl+O) or load a sample, then press F5.")

    # ================================================================= layout
    def _build_toolbar(self) -> None:
        bar = self.addToolBar("Main")
        bar.setMovable(False)
        open_action = QAction("Open...", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.choose_file)
        bar.addAction(open_action)

        samples = QMenu(self)
        for path in sorted(SAMPLES_DIR.glob("*.txt")) + sorted(INPUT_DIR.glob("*.txt")):
            action = samples.addAction(f"{path.parent.name}/{path.name}")
            action.triggered.connect(lambda _checked=False, p=path: self.open_file(p))
        samples_button = QToolButton()
        samples_button.setText("Samples")
        samples_button.setMenu(samples)
        samples_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        bar.addWidget(samples_button)

        bar.addSeparator()
        self.assemble_action = QAction("Assemble (F5)", self)
        self.assemble_action.setShortcut(QKeySequence("F5"))
        self.assemble_action.triggered.connect(self.assemble)
        bar.addAction(self.assemble_action)
        bar.addSeparator()
        self.export_action = QAction("Export outputs...", self)
        self.export_action.setShortcut(QKeySequence("Ctrl+E"))
        self.export_action.triggered.connect(self.export_outputs)
        bar.addAction(self.export_action)
        self.copy_action = QAction("Copy object program", self)
        self.copy_action.setShortcut(QKeySequence("Ctrl+Shift+C"))
        self.copy_action.triggered.connect(lambda: self.object_view.copy())
        bar.addAction(self.copy_action)

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.file_label = QLabel("No file loaded")
        self.file_label.setObjectName("cardTitle")
        self.state_badge = Badge("not assembled", "muted")
        self.error_badge = Badge("", "ok")
        self.program_label = QLabel("")
        self.program_label.setObjectName("dim")
        self.program_label.setFont(theme.mono_font())
        row.addWidget(self.file_label)
        row.addWidget(self.state_badge)
        row.addWidget(self.error_badge)
        row.addStretch(1)
        row.addWidget(self.program_label)
        return row

    def _build_source_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        bar = QHBoxLayout()
        hint = QLabel("You can edit the source here; Assemble uses the editor contents.")
        hint.setObjectName("dim")
        assemble_btn = QPushButton("Assemble")
        assemble_btn.setObjectName("primary")
        assemble_btn.clicked.connect(self.assemble)
        bar.addWidget(hint)
        bar.addStretch(1)
        bar.addWidget(assemble_btn)
        layout.addLayout(bar)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.source_editor = CodeEditor()
        self.source_editor.setPlaceholderText("Open a SIC/XE source file (for example TESTFW.txt).")
        self.source_editor.textChanged.connect(self._source_edited)
        self.rearranged_preview = CodeEditor(read_only=True)
        self.rearranged_preview.setPlaceholderText("The rearranged source appears after assembly.")
        for title, editor in (("Original source", self.source_editor),
                              ("Rearranged source (R1)", self.rearranged_preview)):
            box = QGroupBox(title)
            QVBoxLayout(box).addWidget(editor)
            splitter.addWidget(box)
        layout.addWidget(splitter, 1)
        return page

    def _build_tables_tab(self) -> QWidget:
        page = QSplitter(Qt.Orientation.Horizontal)
        self.symbol_view = SymbolTableView()
        self.literal_view = LiteralTableView()
        page.addWidget(self.symbol_view)
        page.addWidget(self.literal_view)
        return page

    def _build_summary_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.summary_text = QPlainTextEdit()
        self.summary_text.setReadOnly(True)
        self.summary_text.setFont(theme.mono_font(11))
        layout.addWidget(self.summary_text, 1)
        buttons = QHBoxLayout()
        exports = [
            ("Export all outputs...", self.export_outputs),
            ("Save object program...", self.save_object_program),
            ("Save rearranged source...", lambda: self._save_text(
                "rearranged", self.result.rearrangement.rearranged_text if self.result else "")),
            ("Save error report...", lambda: self._save_text(
                "errors", error_report_text(self.result) if self.result else "")),
            ("Save symbol table...", lambda: self._save_text(
                "symtab", symbol_table_text(self.result) if self.result else "")),
            ("Save literal table...", lambda: self._save_text(
                "littab", literal_table_text(self.result) if self.result else "")),
        ]
        self.export_buttons = []
        for text, handler in exports:
            button = QPushButton(text)
            button.clicked.connect(handler)
            buttons.addWidget(button)
            self.export_buttons.append(button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        return page

    # ================================================================ actions
    def choose_file(self) -> None:
        start = str(INPUT_DIR if INPUT_DIR.exists() else PROJECT_DIR)
        path, _ = QFileDialog.getOpenFileName(self, "Open SIC/XE source", start,
                                              "Assembly source (*.txt *.asm *.sic);;All files (*)")
        if path:
            self.open_file(Path(path))

    def open_file(self, path: Path) -> bool:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = path.read_text(encoding="latin-1")
        except OSError as exc:
            QMessageBox.warning(self, "Cannot open file", f"{path}\n\n{exc}")
            return False
        self.source_path = path
        self.source_editor.blockSignals(True)
        self.source_editor.setPlainText(text)
        self.source_editor.blockSignals(False)
        self.source_editor.mark_lines({})
        self.file_label.setText(path.name)
        self.state_badge.set_status("not assembled", "muted")
        self.tabs.setCurrentIndex(self.TAB_SOURCE)
        self.statusBar().showMessage(f"Loaded {path} - press F5 to assemble.")
        return True

    def assemble(self) -> None:
        text = self.source_editor.toPlainText()
        if not text.strip():
            QMessageBox.information(self, "Nothing to assemble", "Open or type a source program first.")
            return
        name = self.source_path.name if self.source_path else "untitled"
        try:
            result = run_pipeline(text, name)
        except Exception:  # an engine bug must never take the GUI down
            QMessageBox.critical(self, "Internal error", traceback.format_exc())
            return
        self.result = result
        print(f"--- assembling {name} ---")
        print_diagnostics(result)  # R8: errors are also reported on the console
        self._show_result(result)

    def _show_result(self, result) -> None:
        assembly = result.assembly
        self.rearranged_preview.setPlainText(result.rearrangement.rearranged_text.rstrip("\n"))
        error_marks = {e.original_line_no: "error" for e in assembly.errors
                       if not e.warning and e.original_line_no}
        self.source_editor.mark_lines(error_marks)
        self.rearranged_preview.mark_lines({e.line_no: "error" for e in assembly.errors
                                            if not e.warning})
        self.rearrangement_view.set_result(result.rearrangement)
        self.execution_view.set_result(assembly)
        final = assembly.history[-1] if assembly.history else None
        self.symbol_view.set_rows(final.symbols if final else ())
        self.literal_view.set_rows(final.literals if final else ())
        self.object_view.set_result(assembly)
        self.error_view.set_errors(assembly.errors)
        self.summary_text.setPlainText("\n".join(
            summary_lines(result) + ["", "Rearrangement report", "-" * 20]
            + result.rearrangement.report_lines()[2:] + ["", "Object program", "-" * 14]
            + assembly.object_lines()))

        n_errors, n_warnings = assembly.error_count, assembly.warning_count
        self.tabs.setTabText(self.TAB_ERRORS, f"Errors ({n_errors + n_warnings})")
        if n_errors:
            self.state_badge.set_status("assembled with errors", "error")
            self.error_badge.set_status(f"{n_errors} error(s)", "error")
        else:
            self.state_badge.set_status("assembled", "ok")
            self.error_badge.set_status(f"{n_warnings} warning(s)" if n_warnings else "no errors",
                                        "warn" if n_warnings else "ok")
        self.program_label.setText(
            f"{assembly.program_name or '(no name)'}  start {assembly.start_address:06X}  "
            f"length {assembly.program_length:06X}  entry {assembly.entry_address:06X}")
        self._set_results_available(True)
        if self.tabs.currentIndex() == self.TAB_SOURCE:
            self.tabs.setCurrentIndex(self.TAB_TRACE)
        self.statusBar().showMessage(
            f"Assembled {result.source_name}: {len(assembly.history)} trace steps, "
            f"{len(assembly.records)} T records, {n_errors} error(s).")

    def export_outputs(self) -> None:
        if self.result is None:
            return
        folder = QFileDialog.getExistingDirectory(self, "Export outputs to folder", str(self.out_dir))
        if not folder:
            return
        stem = Path(self.result.source_name).stem or "untitled"
        try:
            paths = write_outputs(self.result, Path(folder), stem,
                                  spaced=self.object_view.spaced.isChecked())
            for suffix, text in (("errors", error_report_text(self.result)),
                                 ("symtab", symbol_table_text(self.result)),
                                 ("littab", literal_table_text(self.result)),
                                 ("summary", "\n".join(summary_lines(self.result)) + "\n")):
                path = Path(folder) / f"{stem}_student_{suffix}.txt"
                path.write_text(text, encoding="utf-8")
                paths[suffix] = path
        except OSError as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Export complete",
                                "\n".join(f"{kind}: {path}" for kind, path in paths.items()))

    def save_object_program(self) -> None:
        if self.result is not None:
            self._save_text("obj", self.object_view.object_text())

    def _save_text(self, kind: str, text: str) -> None:
        if self.result is None:
            return
        stem = Path(self.result.source_name).stem or "untitled"
        default = self.out_dir / f"{stem}_student_{kind}.txt"
        path, _ = QFileDialog.getSaveFileName(self, "Save", str(default), "Text (*.txt);;All files (*)")
        if not path:
            return
        try:
            Path(path).write_text(text, encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Save failed", str(exc))
            return
        self.statusBar().showMessage(f"Saved {path}")

    # ================================================================ helpers
    def _source_edited(self) -> None:
        if self.result is not None:
            self.state_badge.set_status("source changed - press F5", "warn")

    def _show_line_in_trace(self, line_no: int) -> None:
        self.tabs.setCurrentIndex(self.TAB_TRACE)
        self.execution_view.go_to_line(line_no)

    def _set_results_available(self, available: bool) -> None:
        self.export_action.setEnabled(available)
        self.copy_action.setEnabled(available)
        for button in self.export_buttons:
            button.setEnabled(available)
        for index in range(self.TAB_R1, self.TAB_SUMMARY + 1):
            self.tabs.setTabEnabled(index, available)


def launch(source: Path | None = None, out_dir: Path | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("One-Pass SIC/XE Assembler")
    app.setStyleSheet(theme.STYLE_SHEET)
    window = MainWindow(out_dir or PROJECT_DIR / "output")
    if source is not None and window.open_file(source):
        window.assemble()
    window.show()
    return app.exec()
