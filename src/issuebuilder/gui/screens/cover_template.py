"""Unified cover, template and print workspace."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QListWidget, QSplitter, QStackedWidget, QVBoxLayout, QWidget

from ..common import AppState
from .cover_print import CoverPrintScreen
from .template import TemplateScreen


class CoverTemplateScreen(QWidget):
    """Keep template presets, cover controls and print settings in one workspace.

    The navigation rail is deliberately fixed on the left.  Each destination
    keeps its own editor, while the template destination retains its live page
    preview on the right.
    """

    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.template_screen = TemplateScreen(state)
        self.cover_print_screen = CoverPrintScreen(state)

        self.navigation = QListWidget()
        self.navigation.setObjectName("workspaceNavigation")
        self.navigation.addItems(["Template presets", "Cover and print"])
        self.navigation.setCurrentRow(0)
        self.navigation.setFixedWidth(190)
        self.navigation.currentRowChanged.connect(self._select_page)

        self.pages = QStackedWidget()
        self.pages.addWidget(self.template_screen)
        self.pages.addWidget(self.cover_print_screen)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.navigation)
        splitter.addWidget(self.pages)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([190, 1050])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(splitter)

    def _select_page(self, row: int) -> None:
        if row >= 0:
            self.pages.setCurrentIndex(row)

    def load(self) -> None:
        self.template_screen.load()
        self.cover_print_screen.load()

    def calculate(self) -> None:
        self.cover_print_screen.calculate()

    @property
    def result(self):
        """Keep the old screen API available to integrations and tests."""
        return self.cover_print_screen.result

    def save(self) -> None:
        self.template_screen.save()
        self.cover_print_screen.save()
