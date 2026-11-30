"""v1.1 security: password policy, lockout, session revocation, forced password change."""
import pytest

from app.core.passwords import generate_temp_password, password_problems
from tests.conftest import PASSWORD, login, make_user

API = "/api/v1"


@pytest.mark.parametrize("pw,ok", [
    ("Short1!", False),          # 7 chars
    ("longpassword1!", False),   # no uppercase
    ("LongPassword!", False),    # no number
    ("LongPassword1", False),    # no symbol
    ("LongPass1!", True),
    ("Demo1234!", True),         # exactly 9
])
def test_password_policy(pw, ok):
    assert (password_problems(pw) == []) is ok


def test_temp_passwords_meet_policy():
    assert all(password_problems(generate_temp_password()) == [] for _ in range(50))


def test_weak_password_rejected_on_change(client, staff):
    r = client.patch(f"{API}/auth/me/password", json={"old_password": PASSWORD, "new_password": "weakpass1"},
                     headers=staff)
    assert r.status_code == 422 and "uppercase" in r.text


def test_password_is_hashed(client, admin):
    from app.database import SessionLocal
    from app.models import User
    with SessionLocal() as db:
        u = db.query(User).filter_by(email="admin@test.ge").one()
        assert u.hashed_password.startswith("$2b$") and PASSWORD not in u.hashed_password


def test_lockout_after_failed_logins(client):
    make_user("lock@test.ge", "staff")
    for _ in range(5):
        r = client.post(f"{API}/auth/login", data={"username": "lock@test.ge", "password": "Wrong123!"})
        assert r.status_code in (401, 429)
    from app.routers import auth as auth_router
    auth_router._failed.clear()  # isolate account lock from IP rate limit
    r = client.post(f"{API}/auth/login", data={"username": "lock@test.ge", "password": PASSWORD})
    assert r.status_code == 423 and "locked" in r.text.lower()


def test_logout_revokes_tokens(client, staff):
    assert client.get(f"{API}/auth/me", headers=staff).status_code == 200
    assert client.post(f"{API}/auth/logout", headers=staff).status_code == 204
    r = client.get(f"{API}/auth/me", headers=staff)
    assert r.status_code == 401 and "Session expired" in r.text


def test_refresh_token_revoked_after_logout(client):
    make_user("ref@test.ge", "staff")
    t = client.post(f"{API}/auth/login", data={"username": "ref@test.ge", "password": PASSWORD}).json()
    client.post(f"{API}/auth/logout", headers={"Authorization": f"Bearer {t['access_token']}"})
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 401


def test_role_change_ends_sessions(client, admin, manager):
    users = client.get(f"{API}/admin/users", headers=admin).json()
    mid = next(u["id"] for u in users if u["email"] == "manager@test.ge")
    client.patch(f"{API}/admin/users/{mid}/role", json={"role": "staff"}, headers=admin)
    assert client.get(f"{API}/auth/me", headers=manager).status_code == 401


def test_admin_created_user_must_change_password(client, admin):
    r = client.post(f"{API}/admin/users", json={"email": "new@test.ge", "full_name": "New Person"}, headers=admin)
    assert r.status_code == 201
    temp = r.json()["temp_password"]
    assert temp and password_problems(temp) == []
    t = client.post(f"{API}/auth/login", data={"username": "new@test.ge", "password": temp}).json()
    h = {"Authorization": f"Bearer {t['access_token']}"}
    assert t["user"]["must_change_password"] is True
    assert client.get(f"{API}/products", headers=h).status_code == 403          # blocked until changed
    r = client.patch(f"{API}/auth/me/password", json={"old_password": temp, "new_password": "MyOwnPass1!"}, headers=h)
    assert r.status_code == 200
    h2 = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get(f"{API}/products", headers=h2).status_code == 200


def test_reset_password_unlocks_and_forces_change(client, admin):
    make_user("reset@test.ge", "staff")
    users = client.get(f"{API}/admin/users", headers=admin).json()
    uid = next(u["id"] for u in users if u["email"] == "reset@test.ge")
    r = client.post(f"{API}/admin/users/{uid}/reset-password", headers=admin).json()
    assert r["must_change_password"] is True
    assert client.post(f"{API}/auth/login", data={"username": "reset@test.ge", "password": PASSWORD}).status_code == 401
    assert client.post(f"{API}/auth/login",
                       data={"username": "reset@test.ge", "password": r["temp_password"]}).status_code == 200


def test_security_headers(client):
    r = client.get(f"{API}/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["Cache-Control"] == "no-store"
    _ = login  # keep import used
