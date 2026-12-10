"""Users screen (admin only): the users with their roles, and what each role may do."""

from __future__ import annotations

from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QSplitter, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)
from PySide6.QtCore import Qt

from ...auth import ADMIN_ROLE, AREAS, BUILT_IN_ROLES, LEVELS, Accounts
from ..common import AppState, note


class UsersScreen(QWidget):
    def __init__(self, state: AppState, accounts: Accounts, change_my_password):
        super().__init__()
        self.state = state
        self.accounts = accounts
        self.change_my_password = change_my_password
        self.loading = False

        root = QVBoxLayout(self)
        root.addWidget(QLabel("<h2>Users</h2>"))
        root.addWidget(note("Everyone signs in with their own name. The role decides what each person may see "
                            "and change. Users are kept on this computer and are the same for every journal. "
                            "New users and reset passwords must be changed at the next sign-in."))

        users_box = QGroupBox("Users")
        users_layout = QVBoxLayout(users_box)
        self.users = QTableWidget(0, 4)
        self.users.setHorizontalHeaderLabels(["User name", "Full name", "Role", "Password"])
        self.users.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.users.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.users.verticalHeader().setVisible(False)
        self.users.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.users.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.users.itemChanged.connect(self._name_changed)
        users_layout.addWidget(self.users, 1)
        row = QHBoxLayout()
        for text, slot in (("Add user…", self.add_user), ("Reset password…", self.reset_password),
                           ("Remove user", self.remove_user), ("Change my password…", self.change_my_password),
                           ("New recovery code…", self.new_code)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addStretch()
        users_layout.addLayout(row)

        roles_box = QGroupBox("Roles: what each role may do")
        roles_layout = QVBoxLayout(roles_box)
        self.roles = QTableWidget(len(AREAS), 0)
        self.roles.setVerticalHeaderLabels(list(AREAS.values()))
        self.roles.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.roles.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        roles_layout.addWidget(self.roles, 1)
        row = QHBoxLayout()
        add_role = QPushButton("Add role…")
        add_role.clicked.connect(self.add_role)
        remove_role = QPushButton("Remove role…")
        remove_role.clicked.connect(self.remove_role)
        row.addWidget(add_role)
        row.addWidget(remove_role)
        row.addWidget(note("Admin always has every permission and is the only role that manages users and "
                           "reads the activity log. Changes take effect at the next sign-in."), 1)
        roles_layout.addLayout(row)

        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        split.addWidget(users_box)
        split.addWidget(roles_box)
        split.setSizes([300, 360])
        root.addWidget(split, 1)
        self.refresh()

    # ------------------------------------------------------------------ users

    def refresh(self) -> None:
        self.loading = True
        roles = self.accounts.role_names()
        self.users.setRowCount(0)
        for name, user in sorted(self.accounts.users.items()):
            row = self.users.rowCount()
            self.users.insertRow(row)
            item = QTableWidgetItem(name)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.users.setItem(row, 0, item)
            self.users.setItem(row, 1, QTableWidgetItem(user.full_name))
            box = QComboBox()
            box.addItems(roles)
            box.setCurrentText(user.role)
            box.setEnabled(name != self.accounts.owner_name())
            box.currentTextChanged.connect(lambda role, n=name: self._role_changed(n, role))
            self.users.setCellWidget(row, 2, box)
            status = QTableWidgetItem("must change at next sign-in" if user.must_change else "set")
            status.setFlags(status.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.users.setItem(row, 3, status)
        self._fill_roles()
        self.loading = False

    def selected(self) -> str | None:
        row = self.users.currentRow()
        item = self.users.item(row, 0) if row >= 0 else None
        return item.text() if item else None

    def _role_changed(self, name: str, role: str) -> None:
        if self.loading:
            return
        try:
            self.accounts.set_user_role(name, role)
            self.state.log("User role changed", f"{name}: {role}")
        except ValueError as problem:
            QMessageBox.warning(self, "Role", str(problem))
            self.refresh()

    def _name_changed(self, item: QTableWidgetItem) -> None:
        if self.loading or item.column() != 1:
            return
        name = self.users.item(item.row(), 0).text()
        self.accounts.users[name].full_name = item.text().strip()
        self.accounts.save()

    def add_user(self) -> None:
        name, ok = QInputDialog.getText(self, "Add user", "User name (for signing in):")
        if not ok or not name.strip():
            return
        role, ok = QInputDialog.getItem(self, "Add user", "Role:", self.accounts.role_names(), 1, False)
        if not ok:
            return
        password, ok = QInputDialog.getText(self, "Add user", f"Temporary password for {name.strip()} "
                                                              "(changed at the first sign-in):",
                                            QLineEdit.EchoMode.Password)
        if not ok:
            return
        try:
            self.accounts.add_user(name, password, role)
            self.state.log("User added", f"{name.strip().lower()} ({role})")
        except ValueError as problem:
            QMessageBox.warning(self, "Add user", str(problem))
        self.refresh()

    def reset_password(self) -> None:
        name = self.selected()
        if not name:
            QMessageBox.information(self, "Reset password", "Select a user first.")
            return
        password, ok = QInputDialog.getText(self, "Reset password", f"Temporary password for {name}:",
                                            QLineEdit.EchoMode.Password)
        if ok:
            try:
                self.accounts.reset_password(name, password)
                self.state.log("Password reset", name)
            except ValueError as problem:
                QMessageBox.warning(self, "Reset password", str(problem))
            self.refresh()

    def remove_user(self) -> None:
        name = self.selected()
        if not name:
            return
        if name == self.accounts.owner_name():
            QMessageBox.information(self, "Remove", "The first administrator account cannot be removed.")
            return
        if QMessageBox.question(self, "Remove user", f"Remove the user '{name}'?") == QMessageBox.StandardButton.Yes:
            self.accounts.remove_user(name)
            self.state.log("User removed", name)
            self.refresh()

    def new_code(self) -> None:
        from ..login import show_recovery_code

        if QMessageBox.question(self, "New recovery code",
                                "Make a new admin recovery code? The old code stops working.") \
                == QMessageBox.StandardButton.Yes:
            show_recovery_code(self, self.accounts.new_recovery_code())

    # ------------------------------------------------------------------ roles

    def _fill_roles(self) -> None:
        roles = self.accounts.role_names()
        self.roles.setColumnCount(len(roles))
        self.roles.setHorizontalHeaderLabels(roles)
        for col, role in enumerate(roles):
            permissions = self.accounts.role_permissions(role)
            for row, area in enumerate(AREAS):
                box = QComboBox()
                for key, label in LEVELS.items():
                    box.addItem(label, key)
                box.setCurrentIndex(box.findData(permissions.get(area, "none")))
                box.setEnabled(role != ADMIN_ROLE)
                box.currentIndexChanged.connect(lambda _i, r=role, a=area, b=box: self._permission_changed(r, a, b))
                self.roles.setCellWidget(row, col, box)

    def _permission_changed(self, role: str, area: str, box: QComboBox) -> None:
        if self.loading:
            return
        permissions = self.accounts.role_permissions(role)
        permissions[area] = box.currentData()
        self.accounts.set_role_permissions(role, permissions)
        self.state.log("Role changed", f"{role}: {AREAS[area]} = {LEVELS[box.currentData()]}")

    def add_role(self) -> None:
        name, ok = QInputDialog.getText(self, "Add role", "Name of the new role:")
        if not ok or not name.strip():
            return
        base, ok = QInputDialog.getItem(self, "Add role", "Start from the permissions of:",
                                        self.accounts.role_names()[1:], len(BUILT_IN_ROLES) - 2, False)
        if not ok:
            return
        try:
            role = self.accounts.add_role(name, base)
            self.state.log("Role added", role)
        except ValueError as problem:
            QMessageBox.warning(self, "Add role", str(problem))
        self.refresh()

    def remove_role(self) -> None:
        own = [r for r in self.accounts.role_names() if r not in BUILT_IN_ROLES]
        if not own:
            QMessageBox.information(self, "Remove role", "Only roles you added can be removed.")
            return
        role, ok = QInputDialog.getItem(self, "Remove role", "Role to remove:", own, 0, False)
        if not ok:
            return
        try:
            self.accounts.remove_role(role)
            self.state.log("Role removed", role)
        except ValueError as problem:
            QMessageBox.warning(self, "Remove role", str(problem))
        self.refresh()
