"""Products, movements, low-stock and supplier auto-reorder tests."""
from app.database import SessionLocal
from app.models import Notification, PurchaseOrder, StockMovement
from app.services.movement_service import calculate_new_stock

API = "/api/v1"


def new_product(client, headers, category, sku="TON-1", stock=0, **extra):
    body = {"name": "Toner", "sku": sku, "category_id": category, "initial_stock": stock,
            "reorder_level": 10, "min_stock_level": 5, **extra}
    r = client.post(f"{API}/products", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def move(client, headers, pid, type_, qty, reason=None, **extra):
    return client.post(f"{API}/movements", json={"product_id": pid, "movement_type": type_, "quantity": qty,
                                                 "reason": reason, **extra}, headers=headers)


def test_calculate_new_stock():
    assert calculate_new_stock(10, "in", 5) == 15
    assert calculate_new_stock(10, "out", 4) == 6
    assert calculate_new_stock(10, "adjustment", 3) == 3


def test_initial_stock_creates_movement(client, manager, category):
    p = new_product(client, manager, category, stock=20)
    assert p["current_stock"] == 20
    moves = client.get(f"{API}/products/{p['id']}/movements", headers=manager).json()
    assert moves["total"] == 1 and moves["items"][0]["movement_type"] == "in"


def test_duplicate_sku_409(client, manager, category):
    new_product(client, manager, category)
    r = client.post(f"{API}/products", json={"name": "B", "sku": "TON-1", "category_id": category}, headers=manager)
    assert r.status_code == 409


def test_in_out_adjustment(client, manager, category):
    pid = new_product(client, manager, category, stock=20)["id"]
    assert move(client, manager, pid, "out", 5).json()["new_stock"] == 15
    assert move(client, manager, pid, "in", 10).json()["new_stock"] == 25
    r = move(client, manager, pid, "adjustment", 0, reason="Inventory count")
    assert r.status_code == 201 and r.json()["new_stock"] == 0
    assert client.get(f"{API}/products/{pid}", headers=manager).json()["current_stock"] == 0


def test_out_below_zero_400(client, manager, category):
    pid = new_product(client, manager, category, stock=3)["id"]
    r = move(client, manager, pid, "out", 5)
    assert r.status_code == 400
    assert client.get(f"{API}/products/{pid}", headers=manager).json()["current_stock"] == 3


def test_adjustment_needs_reason(client, manager, category):
    pid = new_product(client, manager, category, stock=3)["id"]
    assert move(client, manager, pid, "adjustment", 1).status_code == 422


def test_current_stock_matches_last_movement(client, manager, category):
    pid = new_product(client, manager, category, stock=50)["id"]
    for q in (7, 3, 11):
        move(client, manager, pid, "out", q)
    with SessionLocal() as db:
        last = db.query(StockMovement).filter_by(product_id=pid).order_by(StockMovement.id.desc()).first()
    assert client.get(f"{API}/products/{pid}", headers=manager).json()["current_stock"] == last.new_stock == 29


def test_put_cannot_change_stock(client, manager, category):
    p = new_product(client, manager, category, stock=8)
    body = {"name": "Renamed", "category_id": category, "current_stock": 999}
    r = client.put(f"{API}/products/{p['id']}", json=body, headers=manager)
    assert r.status_code == 200 and r.json()["current_stock"] == 8 and r.json()["name"] == "Renamed"


def test_low_stock_route_not_shadowed(client, manager, category):
    new_product(client, manager, category, stock=2)
    r = client.get(f"{API}/products/low-stock", headers=manager)
    assert r.status_code == 200 and len(r.json()) == 1


def test_filters_and_pagination(client, manager, category):
    for i in range(5):
        new_product(client, manager, category, sku=f"SKU-{i}", stock=i * 3)
    r = client.get(f"{API}/products", params={"search": "SKU", "page_size": 2, "sort_by": "current_stock",
                                              "order": "desc"}, headers=manager).json()
    assert r["total"] == 5 and len(r["items"]) == 2 and r["items"][0]["current_stock"] == 12
    low = client.get(f"{API}/products", params={"low_stock": True}, headers=manager).json()
    assert low["total"] == 2  # stock 0 and 3


def test_notification_once_when_crossing(client, manager, category):
    pid = new_product(client, manager, category, stock=20)["id"]
    move(client, manager, pid, "out", 16)   # 20 -> 4 crosses min (5)
    move(client, manager, pid, "out", 1)    # 4 -> 3 already below, no new alert
    with SessionLocal() as db:
        assert db.query(Notification).filter_by(type="critical_stock").count() == 1


def test_auto_reorder_creates_po_when_toggle_on(client, manager, category):
    sup = client.post(f"{API}/suppliers", json={"name": "S1", "auto_reorder": True}, headers=manager).json()
    pid = new_product(client, manager, category, stock=20, supplier_id=sup["id"])["id"]
    move(client, manager, pid, "out", 18)
    with SessionLocal() as db:
        assert db.query(PurchaseOrder).filter_by(product_id=pid).count() == 1


def test_no_po_when_toggle_off(client, manager, category):
    sup = client.post(f"{API}/suppliers", json={"name": "S2", "auto_reorder": False}, headers=manager).json()
    pid = new_product(client, manager, category, stock=20, supplier_id=sup["id"])["id"]
    move(client, manager, pid, "out", 18)
    with SessionLocal() as db:
        assert db.query(PurchaseOrder).count() == 0
        assert db.query(Notification).filter_by(type="critical_stock").count() == 1


def test_staff_needs_approved_request(client, manager, staff, category):
    pid = new_product(client, manager, category, stock=20)["id"]
    assert move(client, staff, pid, "out", 2).status_code == 403
    req = client.post(f"{API}/requests", json={"type": "stock", "product_id": pid, "quantity": 2,
                                               "description": "For printer"}, headers=staff).json()
    assert move(client, staff, pid, "out", 2, request_id=req["id"]).status_code == 403  # not approved yet
    client.post(f"{API}/requests/{req['id']}/approve", json={}, headers=manager)
    r = move(client, staff, pid, "out", 2, request_id=req["id"])
    assert r.status_code == 201 and r.json()["new_stock"] == 18
    assert client.get(f"{API}/requests/{req['id']}", headers=staff).json()["status"] == "fulfilled"


def test_receive_po_adds_stock(client, manager, category):
    sup = client.post(f"{API}/suppliers", json={"name": "S3"}, headers=manager).json()
    pid = new_product(client, manager, category, stock=1)["id"]
    po = client.post(f"{API}/purchase-orders", json={"supplier_id": sup["id"], "product_id": pid, "quantity": 30},
                     headers=manager).json()
    assert client.post(f"{API}/purchase-orders/{po['id']}/send", headers=manager).json()["status"] == "sent"
    client.post(f"{API}/purchase-orders/{po['id']}/receive", json={"invoice_no": "INV-1"}, headers=manager)
    assert client.get(f"{API}/products/{pid}", headers=manager).json()["current_stock"] == 31


def test_stats(client, admin, category):
    new_product(client, admin, category, stock=2)
    r = client.get(f"{API}/admin/stats", headers=admin).json()
    assert r["total_products"] == 1 and r["low_stock"] == 1 and r["movements_today"] == 1
