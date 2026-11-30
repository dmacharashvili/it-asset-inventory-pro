"""Asset, expiry and depreciation tests."""
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.services.expiry_service import current_value, expiry_status

API = "/api/v1"


def test_expiry_status():
    today = date(2026, 1, 1)
    assert expiry_status(None, 30, today) == "ok"
    assert expiry_status(date(2026, 3, 1), 30, today) == "ok"
    assert expiry_status(date(2026, 1, 20), 30, today) == "expiring"
    assert expiry_status(date(2025, 12, 1), 30, today) == "expired"


def test_depreciation():
    a = SimpleNamespace(purchase_price=Decimal("1200"), purchase_date=date(2025, 1, 1), depreciation_months=12)
    assert current_value(a, date(2025, 7, 1)) == Decimal("600.00")
    assert current_value(a, date(2027, 1, 1)) == Decimal("0.00")


def test_asset_assign_and_visibility(client, admin, staff):
    cat = client.post(f"{API}/categories", json={"name": "Laptops", "kind": "asset"}, headers=admin).json()["id"]
    soon = (date.today() + timedelta(days=10)).isoformat()
    a = client.post(f"{API}/assets", json={"asset_tag": "LAP-1", "name": "Dell", "category_id": cat,
                                           "warranty_end": soon}, headers=admin).json()[0]
    assert a["expiry_status"] == "expiring"
    assert client.get(f"{API}/assets", headers=staff).json()["total"] == 0  # staff sees only own

    me = client.get(f"{API}/auth/me", headers=staff).json()
    r = client.post(f"{API}/assets/{a['id']}/assign", json={"user_id": me["id"]}, headers=admin)
    assert r.json()["status"] == "assigned"
    assert client.get(f"{API}/assets/my", headers=staff).json()[0]["asset_tag"] == "LAP-1"
    hist = client.get(f"{API}/assets/{a['id']}/history", headers=admin).json()
    assert [h["movement_type"] for h in hist] == ["assign", "created"]
    assert hist[0]["to_user_id"] == me["id"] and hist[0]["to_status"] == "assigned"


def test_duplicate_asset_tag(client, admin):
    cat = client.post(f"{API}/categories", json={"name": "Mon", "kind": "asset"}, headers=admin).json()["id"]
    body = {"asset_tag": "MON-1", "name": "Dell", "category_id": cat}
    client.post(f"{API}/assets", json=body, headers=admin)
    assert client.post(f"{API}/assets", json=body, headers=admin).status_code == 409


def test_health(client):
    assert client.get(f"{API}/health").json()["status"] == "ok"
