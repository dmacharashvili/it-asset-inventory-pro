"""Test setup: separate PostgreSQL test database, fresh tables for every test."""
import os

from dotenv_loader import load_test_db_url  # small helper below

os.environ["DATABASE_URL"] = load_test_db_url()
os.environ["DEBUG_PRINT"] = "false"
os.environ["ALLOW_SELF_REGISTER"] = "true"
os.environ["EXPIRY_CHECK_HOURS"] = "0"
os.environ["SERVE_FRONTEND"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.routers import auth as auth_router  # noqa: E402

PASSWORD = "Test1234!"


@pytest.fixture(scope="session", autouse=True)
def clean_schema():
    """Start from an empty schema once per test run (removes tables of older versions)."""
    from sqlalchemy import text
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    yield


@pytest.fixture(autouse=True)
def fresh_db(clean_schema):
    """Drop and create all tables before each test."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    auth_router._failed.clear()
    yield


@pytest.fixture
def client():
    return TestClient(app)


def make_user(email: str, role: str) -> None:
    with SessionLocal() as db:
        db.add(User(email=email, full_name=role.title(), role=role, hashed_password=hash_password(PASSWORD)))
        db.commit()


def login(client, email: str) -> dict:
    r = client.post("/api/v1/auth/login", data={"username": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def admin(client):
    make_user("admin@test.ge", "admin")
    return login(client, "admin@test.ge")


@pytest.fixture
def manager(client):
    make_user("manager@test.ge", "manager")
    return login(client, "manager@test.ge")


@pytest.fixture
def staff(client):
    make_user("staff@test.ge", "staff")
    return login(client, "staff@test.ge")


@pytest.fixture
def category(client, manager):
    r = client.post("/api/v1/categories", json={"name": "Toner"}, headers=manager)
    return r.json()["id"]
