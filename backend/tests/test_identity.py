"""v1.1 user creation methods: CSV import and LDAP directory sync (mock LDAP server)."""
import pytest
from ldap3 import MOCK_SYNC, OFFLINE_AD_2012_R2, Connection, Server
from ldap3.core.exceptions import LDAPBindError

from app.config import settings
from app.services import ldap_service

API = "/api/v1"
BASE = "dc=vlab,dc=local"
SVC = f"cn=svc,{BASE}"


# ---------------------------------------------------------------- CSV
def _upload(client, headers, text, dry_run=False):
    return client.post(f"{API}/admin/users/import", params={"dry_run": dry_run}, headers=headers,
                       files={"file": ("users.csv", text.encode(), "text/csv")})


def test_csv_template(client, admin):
    r = client.get(f"{API}/admin/users/import/template", headers=admin)
    assert r.status_code == 200 and r.text.startswith("email,full_name,role")


def test_csv_import(client, admin):
    csv = ("email,full_name,role,department,location,password\n"
           "eka@test.ge,Eka Beridze,staff,Finance,,\n"
           "luka@test.ge,Luka Maisuradze,manager,IT,Nowhere,GoodPass1!\n"
           "bad-email,Bad Row,staff,,,\n"
           "weak@test.ge,Weak Pass,staff,,,weak\n"
           "admin@test.ge,Already There,staff,,,\n")
    preview = _upload(client, admin, csv, dry_run=True).json()
    assert preview["dry_run"] and len(preview["created"]) == 2
    assert len(client.get(f"{API}/admin/users", headers=admin).json()) == 1  # nothing written

    r = _upload(client, admin, csv).json()
    assert [c["email"] for c in r["created"]] == ["eka@test.ge", "luka@test.ge"]
    assert "temp_password" in r["created"][0] and "temp_password" not in r["created"][1]
    assert "not found" in r["created"][1]["warning"]
    assert len(r["errors"]) == 2 and r["skipped"][0]["email"] == "admin@test.ge"
    users = {u["email"]: u for u in client.get(f"{API}/admin/users", headers=admin).json()}
    assert users["luka@test.ge"]["role"] == "manager" and users["eka@test.ge"]["must_change_password"]
    deps = {d["name"] for d in client.get(f"{API}/departments", headers=admin).json()}
    assert {"Finance", "IT"} <= deps


def test_csv_requires_admin(client, manager):
    assert _upload(client, manager, "email,full_name\n").status_code == 403


# ---------------------------------------------------------------- LDAP
@pytest.fixture
def ldap(monkeypatch):
    """In-memory directory with a service account, an admin and a staff member."""
    server = Server("mock", get_info=OFFLINE_AD_2012_R2)
    seed = Connection(server, user=SVC, password="svc", client_strategy=MOCK_SYNC)
    seed.strategy.add_entry(SVC, {"objectClass": "person", "userPassword": "svc", "sn": "svc"})
    seed.strategy.add_entry(f"cn=Tea,ou=people,{BASE}", {
        "objectClass": "person", "sn": "T", "userPassword": "TeaPass1!", "mail": "tea@vlab.ge",
        "displayName": "Tea Kobakhidze", "department": "Finance", "memberOf": [f"cn=it-admins,{BASE}"]})
    seed.strategy.add_entry(f"cn=Dato,ou=people,{BASE}", {
        "objectClass": "person", "sn": "D", "userPassword": "DatoPass1!", "mail": "dato@vlab.ge",
        "displayName": "Dato Lomidze", "department": "Sales"})

    def fake_connect(user, password):
        conn = Connection(server, user=user, password=password, client_strategy=MOCK_SYNC)
        if not conn.bind():
            raise LDAPBindError("invalid credentials")
        return conn

    for k, v in {"LDAP_ENABLED": True, "LDAP_BIND_DN": SVC, "LDAP_BIND_PASSWORD": "svc", "LDAP_BASE_DN": BASE,
                 "LDAP_ADMIN_GROUP_DN": f"cn=it-admins,{BASE}"}.items():
        monkeypatch.setattr(settings, k, v)
    monkeypatch.setattr(ldap_service, "_connect", fake_connect)
    return seed


def test_ldap_disabled_by_default(client, admin):
    assert client.post(f"{API}/admin/ldap/test", headers=admin).status_code == 400


def test_ldap_test_connection(client, admin, ldap):
    r = client.post(f"{API}/admin/ldap/test", headers=admin)
    assert r.status_code == 200 and r.json()["users_found"] == 2


def test_ldap_sync_and_login(client, admin, ldap):
    r = client.post(f"{API}/admin/ldap/sync", headers=admin).json()
    assert sorted(c["email"] for c in r["created"]) == ["dato@vlab.ge", "tea@vlab.ge"]
    users = {u["email"]: u for u in client.get(f"{API}/admin/users", headers=admin).json()}
    assert users["tea@vlab.ge"]["role"] == "admin" and users["tea@vlab.ge"]["auth_source"] == "ldap"
    assert users["dato@vlab.ge"]["role"] == "staff"

    # directory password works, wrong one does not
    ok = client.post(f"{API}/auth/login", data={"username": "dato@vlab.ge", "password": "DatoPass1!"})
    assert ok.status_code == 200
    assert client.post(f"{API}/auth/login", data={"username": "dato@vlab.ge", "password": "Wrong1!x"}).status_code == 401

    # second sync: nothing new; removed from directory -> deactivated
    ldap.strategy.remove_entry(f"cn=Dato,ou=people,{BASE}")
    r2 = client.post(f"{API}/admin/ldap/sync", headers=admin).json()
    assert r2["created"] == [] and r2["deactivated"] == [{"email": "dato@vlab.ge"}]
    users = {u["email"]: u for u in client.get(f"{API}/admin/users", headers=admin).json()}
    assert users["dato@vlab.ge"]["is_active"] is False
    assert client.post(f"{API}/auth/login",
                       data={"username": "dato@vlab.ge", "password": "DatoPass1!"}).status_code in (401, 403)
    src = client.get(f"{API}/admin/identity-sources", headers=admin).json()
    assert src["ldap"]["users"] == 2 and src["ldap"]["last_sync"]["deactivated"] == 1


def test_ldap_never_takes_over_local_account(client, admin, ldap):
    client.post(f"{API}/admin/users", json={"email": "tea@vlab.ge", "full_name": "Local Tea",
                                            "password": "LocalPass1!"}, headers=admin)
    r = client.post(f"{API}/admin/ldap/sync", headers=admin).json()
    assert r["skipped"][0]["email"] == "tea@vlab.ge"
