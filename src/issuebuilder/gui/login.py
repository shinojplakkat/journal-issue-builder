"""Sign-in, password change, recovery and user management windows."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QMessageBox, QPushButton, QVBoxLayout)

from ..auth import ADMIN, MIN_PASSWORD, Accounts, User


def _password_field() -> QLineEdit:
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    return field


def show_recovery_code(parent, code: str) -> None:
    box = QMessageBox(parent)
    box.setWindowTitle("Admin recovery code")
    box.setIcon(QMessageBox.Icon.Information)
    box.setText(f"<p>Write down this recovery code and keep it safe:</p>"
                f"<p style='font-size:16pt; font-family:monospace'><b>{code}</b></p>"
                "<p>If the admin password is ever forgotten, choose <i>Forgot admin password?</i> on the "
                "sign-in window and enter this code. Each code works once.</p>")
    box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    box.exec()


class LoginDialog(QDialog):
    def __init__(self, accounts: Accounts, parent=None):
        super().__init__(parent)
        self.accounts = accounts
        self.user: User | None = None
        self.setWindowTitle("Journal Issue Builder — sign in")
        self.name = QLineEdit()
        self.password = _password_field()
        self.message = QLabel("")
        self.message.setStyleSheet("color:#b00020;")
        form = QFormLayout()
        form.addRow("User name", self.name)
        form.addRow("Password", self.password)
        forgot = QPushButton("Forgot admin password?")
        forgot.setFlat(True)
        forgot.clicked.connect(self.recover)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Sign in")
        buttons.accepted.connect(self.sign_in)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.message)
        row = QHBoxLayout()
        row.addWidget(forgot)
        row.addStretch()
        row.addWidget(buttons)
        layout.addLayout(row)
        self.name.setText(ADMIN if list(accounts.users) == [ADMIN] else "")
        (self.password if self.name.text() else self.name).setFocus()

    def sign_in(self) -> None:
        user = self.accounts.login(self.name.text(), self.password.text())
        if user is None:
            self.message.setText("The user name or password is not correct.")
            self.password.clear()
            return
        self.user = user
        self.accept()

    def recover(self) -> None:
        code, ok = QInputDialog.getText(self, "Forgot admin password", "Recovery code:")
        if not ok or not code.strip():
            return
        dialog = ChangePasswordDialog(self.accounts, ADMIN, self, title="Set a new admin password",
                                      recovery_code=code.strip())
        if dialog.exec():
            self.name.setText(ADMIN)
            self.password.setFocus()
            self.message.setText("Admin password changed. Sign in with the new password.")


class ChangePasswordDialog(QDialog):
    """Change a password: forced on first sign-in, or by choice from the File menu."""

    def __init__(self, accounts: Accounts, name: str, parent=None, *, title: str = "Choose a new password",
                 explanation: str = "", recovery_code: str = ""):
        super().__init__(parent)
        self.accounts = accounts
        self.name = name
        self.recovery_code = recovery_code
        self.setWindowTitle(title)
        self.first = _password_field()
        self.second = _password_field()
        self.message = QLabel(explanation or f"At least {MIN_PASSWORD} characters.")
        self.message.setWordWrap(True)
        form = QFormLayout()
        form.addRow("New password", self.first)
        form.addRow("Repeat it", self.second)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.change)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.message)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def change(self) -> None:
        if self.first.text() != self.second.text():
            self.message.setText("The two passwords are not the same.")
            return
        try:
            if self.recovery_code:
                code = self.accounts.recover_admin(self.recovery_code, self.first.text())
            else:
                code = self.accounts.set_password(self.name, self.first.text())
        except ValueError as problem:
            self.message.setText(str(problem))
            return
        if code:
            show_recovery_code(self, code)
        self.accept()


class UsersDialog(QDialog):
    """Admin only: add, reset and remove users."""

    def __init__(self, accounts: Accounts, parent=None):
        super().__init__(parent)
        self.accounts = accounts
        self.setWindowTitle("Users")
        self.resize(420, 360)
        self.list = QListWidget()
        add = QPushButton("Add user…")
        add.clicked.connect(self.add)
        reset = QPushButton("Reset password…")
        reset.clicked.connect(self.reset)
        remove = QPushButton("Remove")
        remove.clicked.connect(self.remove)
        code = QPushButton("New recovery code…")
        code.clicked.connect(self.new_code)
        buttons = QVBoxLayout()
        for b in (add, reset, remove, code):
            buttons.addWidget(b)
        buttons.addStretch()
        row = QHBoxLayout()
        row.addWidget(self.list, 1)
        row.addLayout(buttons)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Other users can do everything except manage users. New users and reset "
                                "passwords must be changed at the next sign-in."))
        layout.addLayout(row)
        layout.addWidget(close)
        self.refresh()

    def refresh(self) -> None:
        self.list.clear()
        for name, user in sorted(self.accounts.users.items()):
            self.list.addItem(name + ("  (admin)" if user.is_admin else ""))

    def selected(self) -> str | None:
        item = self.list.currentItem()
        return item.text().split()[0] if item else None

    def add(self) -> None:
        name, ok = QInputDialog.getText(self, "Add user", "User name:")
        if not ok or not name.strip():
            return
        password, ok = QInputDialog.getText(self, "Add user", f"Temporary password for {name.strip()}:",
                                            QLineEdit.EchoMode.Password)
        if not ok:
            return
        try:
            self.accounts.add_user(name, password)
        except ValueError as problem:
            QMessageBox.warning(self, "Add user", str(problem))
        self.refresh()

    def reset(self) -> None:
        name = self.selected()
        if not name:
            return
        password, ok = QInputDialog.getText(self, "Reset password", f"Temporary password for {name}:",
                                            QLineEdit.EchoMode.Password)
        if ok:
            try:
                self.accounts.reset_password(name, password)
            except ValueError as problem:
                QMessageBox.warning(self, "Reset password", str(problem))

    def remove(self) -> None:
        name = self.selected()
        if not name:
            return
        if name == ADMIN:
            QMessageBox.information(self, "Remove", "The admin account cannot be removed.")
            return
        if QMessageBox.question(self, "Remove user", f"Remove the user '{name}'?") == QMessageBox.StandardButton.Yes:
            self.accounts.remove_user(name)
            self.refresh()

    def new_code(self) -> None:
        if QMessageBox.question(self, "New recovery code",
                                "Make a new admin recovery code? The old code stops working.") \
                == QMessageBox.StandardButton.Yes:
            show_recovery_code(self, self.accounts.new_recovery_code())


def sign_in(parent=None) -> tuple[Accounts, User] | None:
    """Show the sign-in window (and a forced password change). None if cancelled."""
    accounts = Accounts.load()
    dialog = LoginDialog(accounts, parent)
    if not dialog.exec() or dialog.user is None:
        return None
    user = dialog.user
    if user.must_change:
        change = ChangePasswordDialog(
            accounts, user.name, parent, title="Choose a new password",
            explanation=("Welcome. For safety, choose your own password now "
                         f"(at least {MIN_PASSWORD} characters)."))
        if not change.exec():
            return None
        user = accounts.users[user.name]
    return accounts, user
