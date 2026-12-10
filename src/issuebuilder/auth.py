"""User accounts for this computer (one list for every journal on it).

- There is no default account: the first start asks the person setting up the
  program to choose their own user name and password; that first account is
  the Admin (the "owner"), and a one-time recovery code is shown.
- Sign-ins made by versions before 0.13 (the default admin/admin and test
  accounts) are cleared once, so the setup runs again.
- Only Admins manage users. The roles decide what everybody else may do.
- Passwords are stored only as salted PBKDF2 hashes.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

ADMIN = "admin"          # the account name versions before 0.13 created
FORMAT = 2               # users.json written by 0.13 or later
ITERATIONS = 200_000
MIN_PASSWORD = 6


def accounts_file() -> Path:
    """Per-user application data folder, the same for every journal."""
    override = os.environ.get("ISSUEBUILDER_ACCOUNTS")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "JournalIssueBuilder" / "users.json"


# --------------------------------------------------------------------------- roles

NONE, VIEW, EDIT = "none", "view", "edit"
LEVELS = {NONE: "No access", VIEW: "View only", EDIT: "View and change"}
AREAS = {
    "journal": "Journal details",
    "submissions": "Submissions, peer review and letters",
    "issues": "Issues, articles and review",
    "design": "Design, layout and covers",
    "export": "Export, offprints and books",
    "past": "Past issues",
    "statistics": "Statistics and authors",
    "backups": "Backup settings and restore",
}
ADMIN_ROLE, EDITOR_ROLE, OFFICE_ROLE, VIEWER_ROLE = "Admin", "Editor", "Office staff", "Viewer"
BUILT_IN_ROLES: dict[str, dict[str, str]] = {
    ADMIN_ROLE: {area: EDIT for area in AREAS},
    EDITOR_ROLE: {area: EDIT for area in AREAS},
    OFFICE_ROLE: {"journal": VIEW, "submissions": EDIT, "issues": VIEW, "design": NONE, "export": NONE,
                  "past": VIEW, "statistics": VIEW, "backups": NONE},
    VIEWER_ROLE: {area: VIEW for area in AREAS} | {"backups": NONE},
}


def _hash(secret: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), bytes.fromhex(salt), ITERATIONS).hex()


@dataclass
class User:
    name: str
    salt: str
    password_hash: str
    must_change: bool = False
    is_admin: bool = False
    role: str = ""          # empty in files from 0.10/0.11: admin → Admin, others → Editor
    full_name: str = ""

    def __post_init__(self) -> None:
        if not self.role:
            self.role = ADMIN_ROLE if self.is_admin else EDITOR_ROLE
        self.is_admin = self.role == ADMIN_ROLE

    def check(self, password: str) -> bool:
        return hmac.compare_digest(self.password_hash, _hash(password, self.salt))


@dataclass
class Accounts:
    users: dict[str, User] = field(default_factory=dict)
    recovery_salt: str = ""
    recovery_hash: str = ""
    roles: dict[str, dict[str, str]] = field(default_factory=dict)   # changed built-ins and own roles
    owner: str = ""          # the first Admin, made by the setup; cannot be removed or demoted
    cleared_old: bool = False   # True when this load removed sign-ins from before 0.13
    setup: dict = field(default_factory=dict)   # choices made in the first-run setup (not saved)
    path: Path | None = None

    @property
    def needs_setup(self) -> bool:
        return not self.users

    # ------------------------------------------------------------------ storage

    @classmethod
    def load(cls, path: Path | None = None) -> "Accounts":
        path = path or accounts_file()
        accounts = cls(path=path)
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("format", 1) < FORMAT:
                # Sign-ins from before 0.13 (default admin/admin, test accounts): cleared once,
                # so the first-run setup asks for the real administrator.
                accounts.cleared_old = bool(data.get("users"))
                accounts.roles = data.get("roles", {}) or {}
                accounts.save()
                return accounts
            accounts.users = {name: User(**{k: v for k, v in values.items() if k in User.__dataclass_fields__})
                              for name, values in data.get("users", {}).items()}
            accounts.roles = data.get("roles", {}) or {}
            accounts.recovery_salt = data.get("recovery_salt", "")
            accounts.recovery_hash = data.get("recovery_hash", "")
            accounts.owner = data.get("owner", "")
        return accounts

    def create_first_admin(self, name: str, password: str, full_name: str = "") -> str:
        """The first-run setup: the person's own Admin account. Returns the recovery code."""
        if not self.needs_setup:
            raise ValueError("The program already has users.")
        name = _clean_name(name)
        _check_password(password)
        self.users[name] = _new_user(name, password, role=ADMIN_ROLE, full_name=full_name)
        self.owner = name
        return self.new_recovery_code()

    def save(self) -> None:
        assert self.path is not None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"format": FORMAT, "owner": self.owner,
                "users": {name: asdict(user) for name, user in self.users.items()},
                "recovery_salt": self.recovery_salt, "recovery_hash": self.recovery_hash,
                "roles": self.roles}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    # ------------------------------------------------------------------ actions

    def login(self, name: str, password: str) -> User | None:
        user = self.users.get(name.strip().lower())
        return user if user is not None and user.check(password) else None

    def set_password(self, name: str, password: str) -> str | None:
        """Change a password. For the admin's first change, returns a new recovery code."""
        _check_password(password)
        user = self.users[name]
        replaced = _new_user(name, password, role=user.role, full_name=user.full_name)
        self.users[name] = replaced
        code = None
        if user.is_admin and not self.recovery_hash:
            code = self.new_recovery_code()
        self.save()
        return code

    def new_recovery_code(self) -> str:
        """A one-time code that lets the admin set a new password if it is forgotten."""
        code = "-".join(secrets.token_hex(2).upper() for _ in range(4))
        self.recovery_salt = secrets.token_hex(16)
        self.recovery_hash = _hash(code.replace("-", "").upper(), self.recovery_salt)
        self.save()
        return code

    def recover_admin(self, code: str, new_password: str) -> str:
        """Use the recovery code; returns the NEXT recovery code (each code works once)."""
        cleaned = code.replace("-", "").replace(" ", "").upper()
        if not self.recovery_hash or not hmac.compare_digest(self.recovery_hash, _hash(cleaned, self.recovery_salt)):
            raise ValueError("The recovery code is not correct.")
        self.recovery_hash = ""
        code = self.set_password(self.owner_name(), new_password)  # makes a fresh code
        return code or self.new_recovery_code()

    def owner_name(self) -> str:
        """The setup's Admin; for files without one, the first Admin found."""
        if self.owner in self.users:
            return self.owner
        admins = sorted(n for n, u in self.users.items() if u.is_admin)
        return admins[0] if admins else ""

    # ------------------------------------------------------------------ roles

    def role_names(self) -> list[str]:
        own = [r for r in self.roles if r not in BUILT_IN_ROLES]
        return list(BUILT_IN_ROLES) + sorted(own)

    def role_permissions(self, role: str) -> dict[str, str]:
        if role == ADMIN_ROLE:
            return dict(BUILT_IN_ROLES[ADMIN_ROLE])
        base = dict(BUILT_IN_ROLES.get(role, {area: NONE for area in AREAS}))
        base.update({k: v for k, v in self.roles.get(role, {}).items() if k in AREAS and v in LEVELS})
        return base

    def permission(self, user: User | None, area: str) -> str:
        """NONE, VIEW or EDIT. No user (sign-in off) means full access."""
        if user is None:
            return EDIT
        return self.role_permissions(user.role).get(area, NONE)

    def set_role_permissions(self, role: str, permissions: dict[str, str]) -> None:
        if role == ADMIN_ROLE:
            raise ValueError("The Admin role always has every permission.")
        self.roles[role] = {k: v for k, v in permissions.items() if k in AREAS and v in LEVELS}
        self.save()

    def add_role(self, name: str, copy_from: str = VIEWER_ROLE) -> str:
        name = " ".join(name.split())
        if not name:
            raise ValueError("Type a name for the role.")
        if name.casefold() in {r.casefold() for r in self.role_names()}:
            raise ValueError(f"The role '{name}' already exists.")
        self.roles[name] = self.role_permissions(copy_from)
        self.save()
        return name

    def remove_role(self, name: str) -> None:
        if name in BUILT_IN_ROLES:
            raise ValueError("The built-in roles cannot be removed.")
        used = [u.name for u in self.users.values() if u.role == name]
        if used:
            raise ValueError(f"The role is still given to: {', '.join(used)}. Give them another role first.")
        self.roles.pop(name, None)
        self.save()

    def set_user_role(self, name: str, role: str) -> None:
        if role not in self.role_names():
            raise ValueError(f"There is no role '{role}'.")
        if name == self.owner_name() and role != ADMIN_ROLE:
            raise ValueError("The first administrator account always keeps the Admin role.")
        user = self.users[name]
        user.role = role
        user.is_admin = role == ADMIN_ROLE
        self.save()

    def add_user(self, name: str, password: str, role: str = EDITOR_ROLE, full_name: str = "") -> None:
        name = _clean_name(name)
        if name in self.users:
            raise ValueError(f"The user '{name}' already exists.")
        if len(password) < MIN_PASSWORD:
            raise ValueError(f"The password must have at least {MIN_PASSWORD} characters.")
        if role not in self.role_names():
            raise ValueError(f"There is no role '{role}'.")
        self.users[name] = _new_user(name, password, must_change=True, role=role, full_name=full_name)
        self.save()

    def remove_user(self, name: str) -> None:
        if name == self.owner_name():
            raise ValueError("The first administrator account cannot be removed.")
        self.users.pop(name, None)
        self.save()

    def reset_password(self, name: str, temporary: str) -> None:
        """Admin sets a temporary password; the user must change it at the next login."""
        if len(temporary) < MIN_PASSWORD:
            raise ValueError(f"The password must have at least {MIN_PASSWORD} characters.")
        user = self.users[name]
        self.users[name] = _new_user(name, temporary, must_change=True, role=user.role, full_name=user.full_name)
        self.save()


def _clean_name(name: str) -> str:
    name = name.strip().lower()
    if not name or not name.replace(".", "").replace("_", "").replace("-", "").isalnum():
        raise ValueError("Use letters, digits, dot, dash or underscore for the user name.")
    return name


def _check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"The password must have at least {MIN_PASSWORD} characters.")
    if password.lower() in ("admin", "password", "123456", "1234567", "12345678", "qwerty"):
        raise ValueError("Choose a less obvious password.")


def _new_user(name: str, password: str, *, must_change: bool = False, is_admin: bool = False,
              role: str = "", full_name: str = "") -> User:
    salt = secrets.token_hex(16)
    return User(name=name, salt=salt, password_hash=_hash(password, salt), must_change=must_change,
                is_admin=is_admin, role=role or (ADMIN_ROLE if is_admin else EDITOR_ROLE), full_name=full_name)
