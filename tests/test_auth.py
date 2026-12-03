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
