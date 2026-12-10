import json

import pytest

from issuebuilder.auth import Accounts


def _setup(path, name="shinoj", password="s3cret-pass"):
    accounts = Accounts.load(path)
    assert accounts.needs_setup, "there is no default account"
    code = accounts.create_first_admin(name, password, "Dr. Shinoj P.V.")
    return accounts, code


def test_first_run_creates_own_admin_and_recovery(tmp_path):
    path = tmp_path / "users.json"
    accounts = Accounts.load(path)
    assert accounts.needs_setup and accounts.login("admin", "admin") is None
    with pytest.raises(ValueError):
        accounts.create_first_admin("shinoj", "admin")         # too obvious
    code = accounts.create_first_admin("Shinoj", "s3cret-pass", "Dr. Shinoj P.V.")
    assert code and len(code.split("-")) == 4
    with pytest.raises(ValueError):
        accounts.create_first_admin("other", "s3cret-pass")    # only once
    again = Accounts.load(path)
    user = again.login("SHINOJ", "s3cret-pass")
    assert user is not None and user.is_admin and not user.must_change and user.full_name == "Dr. Shinoj P.V."
    assert again.owner_name() == "shinoj"
    assert "s3cret" not in path.read_text()                    # only hashes are stored

    # Forgotten password: the recovery code works once and is replaced.
    next_code = again.recover_admin(code.lower(), "another-pass")
    assert next_code != code
    assert again.login("shinoj", "another-pass") is not None
    with pytest.raises(ValueError):
        again.recover_admin(code, "third-pass")


def test_old_test_sign_ins_are_cleared_once(tmp_path):
    """users.json from 0.10–0.12 (default admin/admin, test users) is cleared once; the setup runs."""
    path = tmp_path / "users.json"
    old = {"users": {"admin": {"name": "admin", "salt": "x", "password_hash": "y", "is_admin": True}},
           "recovery_salt": "", "recovery_hash": ""}
    path.write_text(json.dumps(old))
    accounts = Accounts.load(path)
    assert accounts.needs_setup and accounts.cleared_old
    accounts.create_first_admin("shinoj", "s3cret-pass")
    again = Accounts.load(path)
    assert not again.needs_setup and not again.cleared_old and list(again.users) == ["shinoj"]


def test_admin_manages_users(tmp_path):
    accounts, _code = _setup(tmp_path / "users.json")
    accounts.add_user("Priya", "temp-1234")
    priya = accounts.login("priya", "temp-1234")
    assert priya is not None and priya.must_change and not priya.is_admin
    with pytest.raises(ValueError):
        accounts.add_user("priya", "temp-1234")
    accounts.reset_password("priya", "new-temp-99")
    assert accounts.login("priya", "new-temp-99").must_change
    accounts.remove_user("priya")
    assert accounts.login("priya", "new-temp-99") is None
    with pytest.raises(ValueError):
        accounts.remove_user("shinoj")                          # the first administrator stays


def test_roles_and_permissions(tmp_path):
    from issuebuilder.auth import ADMIN_ROLE, EDIT, NONE, OFFICE_ROLE, VIEW

    path = tmp_path / "users.json"
    accounts, _code = _setup(path)
    accounts.add_user("priya", "secret123", OFFICE_ROLE)
    priya = accounts.users["priya"]
    assert accounts.permission(priya, "submissions") == EDIT
    assert accounts.permission(priya, "export") == NONE
    role = accounts.add_role("Proof reader", "Viewer")
    accounts.set_role_permissions(role, accounts.role_permissions(role) | {"issues": EDIT})
    accounts.set_user_role("priya", role)
    accounts.set_password("priya", "another456")           # keeps the role
    again = Accounts.load(path)
    assert again.users["priya"].role == "Proof reader"
    assert again.permission(again.users["priya"], "issues") == EDIT
    assert again.permission(again.users["priya"], "design") == VIEW
    assert again.users["shinoj"].role == ADMIN_ROLE and again.users["shinoj"].is_admin
    with pytest.raises(ValueError):
        again.remove_role("Proof reader")                   # still in use
    with pytest.raises(ValueError):
        again.set_user_role("shinoj", "Viewer")
    again.add_user("second", "secret789", ADMIN_ROLE)       # more administrators are allowed
    assert again.users["second"].is_admin
