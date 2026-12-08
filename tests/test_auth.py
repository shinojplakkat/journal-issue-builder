import pytest

from issuebuilder.auth import ADMIN, Accounts


def test_first_start_admin_and_recovery(tmp_path):
    path = tmp_path / "users.json"
    accounts = Accounts.load(path)
    admin = accounts.login("admin", "admin")
    assert admin is not None and admin.must_change and admin.is_admin
    with pytest.raises(ValueError):
        accounts.set_password(ADMIN, "admin")      # too obvious
    code = accounts.set_password(ADMIN, "s3cret-pass")
    assert code and len(code.split("-")) == 4
    again = Accounts.load(path)
    assert again.login("admin", "admin") is None
    user = again.login("ADMIN", "s3cret-pass")
    assert user is not None and not user.must_change
    assert "s3cret" not in path.read_text()        # only hashes are stored

    # Forgotten password: the recovery code works once and is replaced.
    next_code = again.recover_admin(code.lower(), "another-pass")
    assert next_code != code
    assert again.login("admin", "another-pass") is not None
    with pytest.raises(ValueError):
        again.recover_admin(code, "third-pass")


def test_admin_manages_users(tmp_path):
    accounts = Accounts.load(tmp_path / "users.json")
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
        accounts.remove_user(ADMIN)


def test_roles_and_permissions(tmp_path):
    from issuebuilder.auth import ADMIN_ROLE, EDIT, NONE, OFFICE_ROLE, VIEW, Accounts

    path = tmp_path / "users.json"
    accounts = Accounts.load(path)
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
    assert again.users["admin"].role == ADMIN_ROLE and again.users["admin"].is_admin
    import pytest
    with pytest.raises(ValueError):
        again.remove_role("Proof reader")                   # still in use
    with pytest.raises(ValueError):
        again.set_user_role("admin", "Viewer")


def test_old_users_file_keeps_access(tmp_path):
    """users.json from 0.10/0.11 has no roles: the admin stays Admin, others become Editors."""
    import json

    from issuebuilder.auth import Accounts

    path = tmp_path / "users.json"
    accounts = Accounts.load(path)
    accounts.add_user("old", "secret123")
    data = json.loads(path.read_text())
    for user in data["users"].values():
        user.pop("role"), user.pop("full_name")
    data.pop("roles")
    path.write_text(json.dumps(data))
    again = Accounts.load(path)
    assert again.users["admin"].role == "Admin" and again.users["old"].role == "Editor"
