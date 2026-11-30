"""v1.2: units (pack conversion, unit change) and asset owner switching."""
API = "/api/v1"


def _product(client, h, **kw):
    cat = client.post(f"{API}/categories", json={"name": "Cables"}, headers=h).json()["id"]
    body = {"name": "USB-C cable", "sku": "CAB-1", "category_id": cat, "unit": "pcs",
            "reorder_level": 20, "min_stock_level": 10, "price": "5.00", **kw}
    r = client.post(f"{API}/products", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _move(client, h, pid, type_, qty, unit=None, reason=None):
    return client.post(f"{API}/movements", json={"product_id": pid, "movement_type": type_, "quantity": qty,
                                                  "unit": unit, "reason": reason}, headers=h)


def test_unit_list_is_validated(client, manager):
    cat = client.post(f"{API}/categories", json={"name": "X"}, headers=manager).json()["id"]
    r = client.post(f"{API}/products", json={"name": "A", "sku": "A1", "category_id": cat, "unit": "liters"},
                    headers=manager)
    assert r.status_code == 422


def test_pack_must_be_complete(client, manager):
    cat = client.post(f"{API}/categories", json={"name": "X"}, headers=manager).json()["id"]
    bad = {"name": "A", "sku": "A1", "category_id": cat, "unit": "pcs", "pack_unit": "box"}
    assert client.post(f"{API}/products", json=bad, headers=manager).status_code == 422
    same = {**bad, "pack_unit": "pcs", "pack_size": 10}
    assert client.post(f"{API}/products", json=same, headers=manager).status_code == 422


def test_movement_in_packs(client, manager):
    p = _product(client, manager, pack_unit="box", pack_size=10, initial_stock=5)
    r = _move(client, manager, p["id"], "in", 2, unit="box", reason="Delivery")
    assert r.status_code == 201
    m = r.json()
    assert m["quantity"] == 20 and m["new_stock"] == 25 and "2 box × 10 = 20 pcs" in m["reason"]
    assert _move(client, manager, p["id"], "out", 3, unit="pcs").json()["new_stock"] == 22
    assert _move(client, manager, p["id"], "out", 1, unit="roll").status_code == 400  # not this product's unit


def test_change_unit_converts_stock_levels_price(client, manager):
    p = _product(client, manager, initial_stock=40)
    # PUT with another unit while stock exists is refused (would corrupt stock)
    body = {"name": p["name"], "category_id": p["category_id"], "unit": "box"}
    assert client.put(f"{API}/products/{p['id']}", json=body, headers=manager).status_code == 400

    r = client.post(f"{API}/products/{p['id']}/unit", json={"unit": "box", "old_units": 10, "new_units": 1},
                    headers=manager)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["unit"] == "box" and out["current_stock"] == 4
    assert out["reorder_level"] == 2 and out["min_stock_level"] == 1 and out["price"] == "50.00"
    last = client.get(f"{API}/products/{p['id']}/movements", headers=manager).json()["items"][0]
    assert last["movement_type"] == "adjustment" and last["previous_stock"] == 40 and last["new_stock"] == 4
    assert "pcs → box" in last["reason"]
    assert client.post(f"{API}/movements/{last['id']}/reverse", json={}, headers=manager).status_code == 400

    # back: 1 box = 10 pcs
    r = client.post(f"{API}/products/{p['id']}/unit", json={"unit": "pcs", "old_units": 1, "new_units": 10},
                    headers=manager)
    assert r.json()["current_stock"] == 40 and r.json()["price"] == "5.00"


def test_change_unit_must_give_whole_number(client, manager):
    p = _product(client, manager, initial_stock=45)
    r = client.post(f"{API}/products/{p['id']}/unit", json={"unit": "box", "old_units": 10, "new_units": 1},
                    headers=manager)
    assert r.status_code == 400 and "whole" in r.text


def test_unit_free_change_when_empty(client, manager):
    p = _product(client, manager)
    body = {"name": p["name"], "category_id": p["category_id"], "unit": "set"}
    r = client.put(f"{API}/products/{p['id']}", json=body, headers=manager)
    assert r.status_code == 200 and r.json()["unit"] == "set"


# ---------------------------------------------------------------- owner switching
def _setup_asset(client, admin):
    cat = client.post(f"{API}/categories", json={"name": "Laptops", "kind": "asset"}, headers=admin).json()["id"]
    room = client.post(f"{API}/locations", json={"name": "Room 2", "type": "room"}, headers=admin).json()["id"]
    users = {}
    for email, name in (("a@test.ge", "Anna"), ("b@test.ge", "Beka")):
        r = client.post(f"{API}/admin/users", json={"email": email, "full_name": name, "password": "GoodPass1!",
                                                    "location_id": room}, headers=admin)
        users[email] = r.json()["id"]
    return cat, room, users


def test_owner_switch_directly(client, admin):
    cat, room, users = _setup_asset(client, admin)
    a = client.post(f"{API}/assets", json={"asset_tag": "LAP-1", "name": "Dell", "category_id": cat,
                                           "owner_id": users["a@test.ge"]}, headers=admin).json()[0]
    assert a["owner_id"] == users["a@test.ge"]
    r = client.post(f"{API}/assets/{a['id']}/owner", json={"user_id": users["b@test.ge"], "note": "team change"},
                    headers=admin)
    assert r.status_code == 200 and r.json()["owner_id"] == users["b@test.ge"] and r.json()["location_id"] == room
    hist = client.get(f"{API}/assets/{a['id']}/history", headers=admin).json()
    assert hist[0]["movement_type"] == "assign" and hist[0]["from_user_name"] == "Anna" \
        and hist[0]["to_user_name"] == "Beka" and hist[0]["reason"] == "team change"
    # same owner again -> refused; back to stock -> return
    assert client.post(f"{API}/assets/{a['id']}/owner", json={"user_id": users["b@test.ge"]},
                       headers=admin).status_code == 400
    r = client.post(f"{API}/assets/{a['id']}/owner", json={"user_id": None}, headers=admin).json()
    assert r["owner_id"] is None and r["status"] == "in_stock"


def test_reassign_all_assets(client, admin):
    cat, room, users = _setup_asset(client, admin)
    for tag in ("LAP-1", "LAP-2"):
        client.post(f"{API}/assets", json={"asset_tag": tag, "name": "Dell", "category_id": cat,
                                           "owner_id": users["a@test.ge"]}, headers=admin)
    r = client.post(f"{API}/assets/reassign", json={"from_user_id": users["a@test.ge"],
                                                    "to_user_id": users["b@test.ge"]}, headers=admin)
    assert r.status_code == 200 and {a["owner_id"] for a in r.json()} == {users["b@test.ge"]}
    moves = client.get(f"{API}/movements", params={"kind": "asset", "user_id": users["b@test.ge"]},
                       headers=admin).json()
    assert moves["total"] == 2 and "Handover Anna → Beka" in moves["items"][0]["reason"]
    assert client.post(f"{API}/assets/reassign", json={"from_user_id": users["a@test.ge"]},
                       headers=admin).status_code == 400  # nothing left
