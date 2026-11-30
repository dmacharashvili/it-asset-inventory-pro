"""Auth and role tests."""
from tests.conftest import login, make_user


def test_register_is_always_staff(client):
    r = client.post("/api/v1/auth/register",
                    json={"email": "new@test.ge", "full_name": "New User", "password": "Secret123!"})
    assert r.status_code == 201
    assert r.json()["role"] == "staff"


def test_register_disabled_403(client, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "ALLOW_SELF_REGISTER", False)
    assert client.get("/api/v1/auth/settings").json()["allow_self_register"] is False
    r = client.post("/api/v1/auth/register",
                    json={"email": "no@test.ge", "full_name": "No", "password": "Secret123!"})
    assert r.status_code == 403


def test_duplicate_email_409(client):
    body = {"email": "dup@test.ge", "full_name": "Dup", "password": "Secret123!"}
    client.post("/api/v1/auth/register", json=body)
    assert client.post("/api/v1/auth/register", json=body).status_code == 409


def test_login_and_me(client, staff):
    r = client.get("/api/v1/auth/me", headers=staff)
    assert r.status_code == 200
    assert r.json()["email"] == "staff@test.ge"


def test_wrong_password_401(client):
    make_user("x@test.ge", "staff")
    r = client.post("/api/v1/auth/login", data={"username": "x@test.ge", "password": "wrong"})
    assert r.status_code == 401


def test_refresh_token(client):
    make_user("r@test.ge", "staff")
    tokens = client.post("/api/v1/auth/login", data={"username": "r@test.ge", "password": "Test1234!"}).json()
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200 and r.json()["access_token"]


def test_no_token_401(client):
    assert client.get("/api/v1/products").status_code == 401


def test_staff_cannot_create_category(client, staff):
    assert client.post("/api/v1/categories", json={"name": "X"}, headers=staff).status_code == 403


def test_manager_cannot_delete_category(client, manager, category):
    assert client.delete(f"/api/v1/categories/{category}", headers=manager).status_code == 403


def test_only_admin_changes_role(client, admin, manager):
    users = client.get("/api/v1/admin/users", headers=admin).json()
    mid = next(u["id"] for u in users if u["email"] == "manager@test.ge")
    assert client.patch(f"/api/v1/admin/users/{mid}/role", json={"role": "admin"}, headers=manager).status_code == 403
    r = client.patch(f"/api/v1/admin/users/{mid}/role", json={"role": "staff"}, headers=admin)
    assert r.status_code == 200 and r.json()["role"] == "staff"


def test_blocked_user_cannot_login(client, admin):
    make_user("b@test.ge", "staff")
    users = client.get("/api/v1/admin/users", headers=admin).json()
    bid = next(u["id"] for u in users if u["email"] == "b@test.ge")
    client.patch(f"/api/v1/admin/users/{bid}/status", json={"is_active": False}, headers=admin)
    r = client.post("/api/v1/auth/login", data={"username": "b@test.ge", "password": "Test1234!"})
    assert r.status_code == 403
    _ = login  # keep import used
