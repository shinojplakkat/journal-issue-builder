"""Unified cover, template and print workspace."""

from __future__ import annotations

from PySide6.QtWidgets import QTabWidget, QVBoxLayout, QWidget

from ..common import AppState
from .cover_print import CoverPrintScreen
from .template import TemplateScreen


class CoverTemplateScreen(QWidget):
    """Keep template presets, cover controls and print settings in one workspace.

    Destinations share a horizontal tab bar while each keeps its own editor.
    """

    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.template_screen = TemplateScreen(state)
        self.cover_print_screen = CoverPrintScreen(state)

        self.navigation = QTabWidget()
        self.navigation.setObjectName("workspaceNavigation")
        self.navigation.setTabPosition(QTabWidget.TabPosition.North)
        self.navigation.setDocumentMode(True)
        self.navigation.addTab(self.template_screen, "Template presets")
        self.navigation.addTab(self.cover_print_screen, "Cover and print")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self.navigation)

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
