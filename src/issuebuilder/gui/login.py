"""Sign-in, password change, recovery and user management windows."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QMessageBox, QPushButton, QVBoxLayout)

from ..auth import MIN_PASSWORD, Accounts, User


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
        self.name.setText(accounts.owner_name() if len(accounts.users) == 1 else "")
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
        owner = self.accounts.owner_name()
        dialog = ChangePasswordDialog(self.accounts, owner, self, title="Set a new admin password",
                                      recovery_code=code.strip())
        if dialog.exec():
            self.name.setText(owner)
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
        if name == self.accounts.owner_name():
            QMessageBox.information(self, "Remove", "The first administrator account cannot be removed.")
            return
        if QMessageBox.question(self, "Remove user", f"Remove the user '{name}'?") == QMessageBox.StandardButton.Yes:
            self.accounts.remove_user(name)
            self.refresh()

    def new_code(self) -> None:
        if QMessageBox.question(self, "New recovery code",
                                "Make a new admin recovery code? The old code stops working.") \
                == QMessageBox.StandardButton.Yes:
            show_recovery_code(self, self.accounts.new_recovery_code())


class SetupDialog(QDialog):
    """First run: the person's own Admin sign-in, then (optional) the journal's details."""

    def __init__(self, accounts: Accounts, parent=None, cleared_old: bool = False):
        from PySide6.QtWidgets import QPlainTextEdit, QRadioButton, QStackedWidget

        super().__init__(parent)
        self.accounts = accounts
        self.user: User | None = None
        self.journal_choice = "keep"          # "keep" the current journal or start a "new" one
        self.details: dict[str, str] = {}     # journal details typed in the setup (may be empty)
        self.logo = ""
        self.setWindowTitle("Journal Issue Builder — first-time setup")
        self.resize(620, 520)
        self.pages = QStackedWidget()

        # 1. Administrator
        admin = QDialog()
        form = QFormLayout(admin)
        intro = QLabel("<h3>Welcome</h3><p>Choose the user name and password of the administrator — "
                       "usually yourself. This account manages the other users and the backups. "
                       "There is no default password.</p>"
                       + ("<p><i>The sign-ins of the earlier test version were removed.</i></p>"
                          if cleared_old else ""))
        intro.setWordWrap(True)
        form.addRow(intro)
        self.user_name = QLineEdit()
        self.user_name.setPlaceholderText("e.g. shinoj (letters, digits, dot, dash)")
        self.full_name = QLineEdit()
        self.password = _password_field()
        self.password_again = _password_field()
        form.addRow("User name", self.user_name)
        form.addRow("Full name (optional)", self.full_name)
        form.addRow("Password", self.password)
        form.addRow("Repeat the password", self.password_again)
        form.addRow(QLabel(f"At least {MIN_PASSWORD} characters."))
        self.pages.addWidget(admin)

        # 2. Journal
        journal = QDialog()
        jform = QFormLayout(journal)
        jintro = QLabel("<h3>The journal</h3><p>Fill in what you know now; everything can be added or "
                        "changed later on the Journal screen. Press <b>Skip</b> to leave it for later.</p>")
        jintro.setWordWrap(True)
        jform.addRow(jintro)
        self.keep = QRadioButton("Keep using the journal folder already on this computer")
        self.new = QRadioButton("Start a new, empty journal (the old folder stays as it is)")
        self.keep.setChecked(True)
        jform.addRow(self.keep)
        jform.addRow(self.new)
        self.fields = {}
        for key, label, hint in (("title", "Journal title", ""), ("short_title", "Short title", "headers, spine"),
                                 ("publisher", "Publisher", ""), ("address", "Address", ""),
                                 ("print_issn", "p-ISSN", "1234-567X"), ("e_issn", "e-ISSN", "1234-567X"),
                                 ("website", "Website", "www.example.ac.in"), ("email", "E-mail", ""),
                                 ("editor_in_chief", "Editor-in-Chief", "")):
            field = QLineEdit()
            field.setPlaceholderText(hint)
            self.fields[key] = field
            jform.addRow(label, field)
        self.board = QPlainTextEdit()
        self.board.setPlaceholderText("Editorial board: one person per line — Name, role, institution")
        self.board.setFixedHeight(70)
        jform.addRow("Editorial board", self.board)
        logo_row = QHBoxLayout()
        self.logo_label = QLabel("No logo")
        choose = QPushButton("Choose logo…")
        choose.clicked.connect(self.choose_logo)
        logo_row.addWidget(self.logo_label, 1)
        logo_row.addWidget(choose)
        jform.addRow("Logo", logo_row)
        self.pages.addWidget(journal)

        self.message = QLabel("")
        self.message.setStyleSheet("color:#b00020;")
        self.message.setWordWrap(True)
        self.back = QPushButton("Back")
        self.skip = QPushButton("Skip")
        self.next = QPushButton("Next")
        self.next.setDefault(True)
        self.back.clicked.connect(lambda: self._go(0))
        self.skip.clicked.connect(self.finish_without_details)
        self.next.clicked.connect(self.advance)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addWidget(cancel)
        buttons.addStretch()
        for b in (self.back, self.skip, self.next):
            buttons.addWidget(b)
        layout = QVBoxLayout(self)
        layout.addWidget(self.pages, 1)
        layout.addWidget(self.message)
        layout.addLayout(buttons)
        self._go(0)

    def _go(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.back.setVisible(index == 1)
        self.skip.setVisible(index == 1)
        self.next.setText("Next" if index == 0 else "Finish")
        self.message.clear()

    def choose_logo(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(self, "Journal logo", "", "Pictures (*.png *.jpg *.jpeg)")
        if path:
            self.logo = path
            self.logo_label.setText(path)

    def advance(self) -> None:
        if self.pages.currentIndex() == 0:
            if self.user is None:
                if self.password.text() != self.password_again.text():
                    self.message.setText("The two passwords are not the same.")
                    return
                try:
                    code = self.accounts.create_first_admin(self.user_name.text(), self.password.text(),
                                                            self.full_name.text().strip())
                except ValueError as problem:
                    self.message.setText(str(problem))
                    return
                self.user = self.accounts.users[self.accounts.owner]
                show_recovery_code(self, code)
                for field in (self.user_name, self.full_name, self.password, self.password_again):
                    field.setEnabled(False)
            self._go(1)
            return
        self.journal_choice = "new" if self.new.isChecked() else "keep"
        self.details = {key: field.text().strip() for key, field in self.fields.items() if field.text().strip()}
        if self.board.toPlainText().strip():
            self.details["board"] = self.board.toPlainText().strip()
        self.accept()

    def finish_without_details(self) -> None:
        self.journal_choice = "new" if self.new.isChecked() else "keep"
        self.details = {}
        self.logo = ""
        self.accept()


def apply_setup_details(journal_folder, details: dict[str, str], logo: str = "") -> None:
    """Write what the setup collected into the journal (only the fields filled in)."""
    from pathlib import Path

    from ..settings.models import BoardMember

    journal = journal_folder.load_journal()
    for key, value in details.items():
        if key == "board":
            members = []
            for line in value.splitlines():
                parts = [p.strip() for p in line.split(",")]
                if parts and parts[0]:
                    members.append(BoardMember(parts[0], parts[1] if len(parts) > 1 else "",
                                               ", ".join(parts[2:]) if len(parts) > 2 else ""))
            journal.board = members
        elif hasattr(journal, key):
            setattr(journal, key, value)
    if logo and Path(logo).is_file():
        journal_folder.set_logo(journal, Path(logo))
    if journal.print_issn.strip() or journal.e_issn.strip():
        journal.issn_known = True
    from ..settings.models import copyright_statement

    journal.copyright_text = copyright_statement(journal)
    journal_folder.save_journal(journal)


def sign_in(parent=None) -> tuple[Accounts, User] | None:
    """Show the sign-in window (and a forced password change). None if cancelled.

    On the first run there are no users: the setup window creates the
    administrator instead; its journal choices are kept on the accounts object
    (accounts.setup) for the main window."""
    accounts = Accounts.load()
    if accounts.needs_setup:
        setup = SetupDialog(accounts, parent, accounts.cleared_old)
        if not setup.exec() or setup.user is None:
            return None
        accounts.setup = {"journal": setup.journal_choice, "details": setup.details, "logo": setup.logo}
        return accounts, setup.user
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
