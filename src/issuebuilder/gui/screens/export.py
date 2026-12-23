"""Export screen (blueprint M13, M14): checks, outputs, progress."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QGridLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QPlainTextEdit, QProgressBar, QPushButton,
                               QSizePolicy, QSplitter, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ...checks.validation import check_issue
from ...outputs.export import run_export
from ...tools.ghostscript import pdfa_support
from ..common import AppState, Worker, ask, error, info, int_spin, open_file, open_folder


class ExportScreen(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.worker: Worker | None = None

        outputs = QGroupBox("Outputs")
        outputs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        outputs.setMaximumHeight(205)
        out_layout = QGridLayout(outputs)
        out_layout.setContentsMargins(10, 6, 10, 6)
        out_layout.setHorizontalSpacing(18)
        self.options = {}
        output_choices = [
            ("electronic_issue", "Electronic issue", "One PDF with bookmarks and links."),
            ("electronic_articles", "Article PDFs", "One PDF per article, with issue page numbers."),
            ("include_covers_in_electronic", "Include covers", "Add front and back covers to the electronic issue."),
            ("keep_blank_pages", "Keep blank pages", "Retain blank pages in the electronic issue."),
            ("pdfa_electronic", "PDF/A-2b copy", "Optional archival copy; needs Ghostscript and an sRGB ICC profile."),
            ("print_interior", "Print interior", "Create the print interior PDF."),
            ("print_cover", "Print cover", "Create the print cover PDF."),
            ("complete_cover", "Complete cover (front, spine, back on one sheet)",
             "Glue binding: the whole cover on one sheet with trim and fold marks. Off: separate pages."),
            ("proof_watermark", "PROOF watermark", "For author proofs; switch off for final export."),
            ("final_export", "Final export (published version)",
             "Marks the issue's articles as Published, with today's date, in the submission register. "
             "Leave off for trial and proof exports."),
            ("publishing_files", "Publishing and indexing files",
             "Zenodo upload sets (for DOIs), DOAJ XML, article list (CSV), RIS and BibTeX citations, JATS XML."),
        ]
        for index, (key, label, tooltip) in enumerate(output_choices):
            box = QCheckBox(label)
            box.setToolTip(tooltip)
            self.options[key] = box
            out_layout.addWidget(box, index // 4, index % 4)
            box.toggled.connect(self.save_options)
        self._pdfa_box = self.options["pdfa_electronic"]
        self.abstract_limit = int_spin(250, 1, 5000)
        self.image_dpi = int_spin(300, 72, 1200)
        limits = QHBoxLayout()
        limits.addWidget(QLabel("Maximum abstract length (words)"))
        limits.addWidget(self.abstract_limit)
        limits.addSpacing(16)
        limits.addWidget(QLabel("Minimum print image resolution (dpi)"))
        limits.addWidget(self.image_dpi)
        limits.addSpacing(16)
        limits.addStretch()
        out_layout.addLayout(limits, 3, 0, 1, 4)
        self.abstract_limit.valueChanged.connect(self.save_options)
        self.image_dpi.valueChanged.connect(self.save_options)

        checks = QGroupBox("Checks")
        checks_layout = QVBoxLayout(checks)
        self.findings = QTableWidget(0, 3)
        self.findings.setHorizontalHeaderLabels(["Level", "Where", "Message"])
        self.findings.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.findings.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.findings.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.findings.setColumnWidth(1, 260)
        self.findings.setWordWrap(True)
        self.findings.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.findings.verticalHeader().setMinimumSectionSize(28)
        self.findings.setMinimumHeight(90)
        self.findings.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.findings.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.findings.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        run_checks = QPushButton("Run checks")
        run_checks.clicked.connect(self.run_checks)
        checks_layout.addWidget(self.findings)
        checks_layout.addWidget(run_checks)

        self.export_button = QPushButton("Export")
        self.export_button.setDefault(True)
        self.export_button.clicked.connect(self.export)
        open_button = QPushButton("Open output folder")
        open_button.clicked.connect(lambda: self.state.issue and open_folder(self.state.issue.output))
        log_button = QPushButton("Open export log")
        log_button.clicked.connect(self.open_log)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setVisible(False)   # shown only while an export runs
        self.step = QLabel("")
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(70)
        buttons = QHBoxLayout()
        buttons.addWidget(self.export_button)
        buttons.addWidget(open_button)
        buttons.addWidget(log_button)
        buttons.addStretch()

        results = QGroupBox("Export results and messages")
        results_layout = QVBoxLayout(results)
        results_layout.addWidget(self.log)

        lower = QSplitter(Qt.Orientation.Horizontal)
        lower.setChildrenCollapsible(False)
        lower.setHandleWidth(8)
        lower.addWidget(checks)
        lower.addWidget(results)
        lower.setStretchFactor(0, 1)
        lower.setStretchFactor(1, 1)
        lower.setSizes([1, 1])

        self.sections = QSplitter(Qt.Orientation.Vertical)
        self.sections.setChildrenCollapsible(False)
        self.sections.setHandleWidth(8)
        self.sections.addWidget(outputs)
        self.sections.addWidget(lower)
        self.sections.setStretchFactor(0, 0)
        self.sections.setStretchFactor(1, 1)
        self.sections.setSizes([120, 500])

        layout = QVBoxLayout(self)
        layout.addWidget(self.sections, 1)
        layout.addLayout(buttons)
        layout.addWidget(self.progress)
        layout.addWidget(self.step)
        state.issue_changed.connect(self.load)

    def showEvent(self, event) -> None:
        """The binding (Cover and print) decides which choices apply, so read the settings again."""
        super().showEvent(event)
        if self.state.issue is not None and not (self.worker is not None and self.worker.isRunning()):
            self.load()

    def load(self) -> None:
        self.setEnabled(self.state.issue is not None)
        if self.state.issue is None:
            return
        available, reason = pdfa_support()
        self._pdfa_box.setEnabled(available)
        self._pdfa_box.setToolTip("Optional archival copy; needs Ghostscript and an sRGB ICC profile."
                                  if available else reason)
        settings = self.state.issue.load()
        export = settings.export
        if not available and export.pdfa_electronic:
            export.pdfa_electronic = False
            self.state.issue.save(settings)
        for key, box in self.options.items():
            box.blockSignals(True)
            box.setChecked(bool(getattr(export, key)))
            box.blockSignals(False)
        self.abstract_limit.blockSignals(True)
        self.image_dpi.blockSignals(True)
        self.abstract_limit.setValue(export.abstract_word_limit)
        self.image_dpi.setValue(export.min_image_dpi)
        from ...settings.models import STAPLE

        stapled = settings.printing.binding_mode == STAPLE
        self.options["complete_cover"].setEnabled(not stapled)
        self.options["complete_cover"].setToolTip(
            "Stapled issues always print back and front together on one sheet (A4 for A5, A3 for A4)."
            if stapled else "Glue binding: back, spine and front on one sheet with trim and fold marks "
            "(sheet chosen on Cover and print). Off: separate pages.")
        self.abstract_limit.blockSignals(False)
        self.image_dpi.blockSignals(False)
        self.findings.setRowCount(0)

    def save_options(self) -> None:
        if self.state.issue is None:
            return
        s = self.state.issue.load()
        for key, box in self.options.items():
            setattr(s.export, key, box.isChecked())
        s.export.abstract_word_limit = self.abstract_limit.value()
        s.export.min_image_dpi = self.image_dpi.value()
        self.state.issue.save(s)

    def show_findings(self, findings) -> None:
        self.findings.setRowCount(0)
        for f in findings:
            row = self.findings.rowCount()
            self.findings.insertRow(row)
            colour = QColor("#ffcdd2") if f.level == "error" else QColor("#fff9c4")
            for col, value in enumerate((f.level.capitalize(), f.where, f.message)):
                item = QTableWidgetItem(value)
                item.setBackground(QBrush(colour))
                self.findings.setItem(row, col, item)
        if not findings:
            self.findings.insertRow(0)
            self.findings.setItem(0, 0, QTableWidgetItem("OK"))
            self.findings.setItem(0, 2, QTableWidgetItem("No problems found."))
        self.findings.resizeRowsToContents()

    def run_checks(self):
        if self.state.issue is None:
            return []
        findings = check_issue(self.state.journal, self.state.issue)
        self.show_findings(findings)
        return findings

    def export(self) -> None:
        if self.state.issue is None or (self.worker is not None and self.worker.isRunning()):
            return
        self.save_options()
        final = self.options["final_export"].isChecked()
        if final and self.options["proof_watermark"].isChecked():
            info(self, "Final export", "Switch off the PROOF watermark for the final export.")
            return
        findings = self.run_checks()
        force = False
        if any(f.level == "error" for f in findings):
            if final:
                info(self, "Final export", "The checks found errors (red rows). Correct them before the final "
                                           "export, or untick 'Final export' to make a draft.")
                return
            if not ask(self, "Errors found", "The checks found errors (red rows). Export anyway, for a draft?"):
                return
            force = True
        if final and not ask(self, "Final export",
                             "This is the published version: the issue's articles will be marked Published, "
                             "with today's date, in the submission register.\n\nContinue?"):
            return
        journal, issue = self.state.journal, self.state.issue
        self.export_button.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)  # busy indicator
        self.log.clear()
        user = self.state.user_name

        def job(progress):
            from ...safety import BackupSettings, make_backup

            notes = []
            settings = BackupSettings.load()
            if settings.before_export:
                progress("Backing up the journal")
                try:
                    made, notes = make_backup(journal, "before-export", settings, user)
                    if made is None:
                        notes = []
                except Exception as problem:   # a failed backup must not stop the export
                    notes = [f"The backup before export failed: {problem}"]
            result = run_export(journal, issue, progress, force=force)
            result.notes = notes + result.notes
            return result

        self.state.log("Export", issue.load().label)
        self.worker = Worker(job, self)
        self.worker.progress.connect(self.step.setText)
        self.worker.finished_ok.connect(self.done)
        self.worker.failed.connect(self.failed)
        self.worker.start()

    def done(self, result) -> None:
        self.export_button.setEnabled(True)
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        self.show_findings(result.findings)
        lines = ["Export finished." if result.ok else "Export finished with problems."]
        lines += [f"• {n}" for n in result.notes]
        lines += [f"• {f.level.capitalize()}: {f.where}: {f.message}" for f in result.findings]
        lines.append("")
        lines.append("Files:")
        lines += [f"  {f}" for f in result.files]
        self.log.setPlainText("\n".join(lines))
        self.state.data_changed.emit()
        self.state.message.emit("Export finished" if result.ok else "Export finished with problems")
        if result.ok and result.files:
            open_folder(self.state.issue.output)

    def failed(self, text: str) -> None:
        self.export_button.setEnabled(True)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        error(self, "Export failed", text)

    def open_log(self) -> None:
        if self.state.issue is None:
            return
        log = self.state.issue.output / "export_log.txt"
        if log.is_file():
            open_file(log)
