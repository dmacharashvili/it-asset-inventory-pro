"""v1.1 movement log: automatic asset movements, edit, reversal, bulk units, summary, purchase requests."""
API = "/api/v1"


def _cat(client, h, name="Laptops"):
    return client.post(f"{API}/categories", json={"name": name, "kind": "asset"}, headers=h).json()["id"]


def _loc(client, h, name):
    return client.post(f"{API}/locations", json={"name": name, "type": "room"}, headers=h).json()["id"]


def _me(client, h):
    return client.get(f"{API}/auth/me", headers=h).json()["id"]


def test_bulk_units_and_summary(client, admin):
    cat = _cat(client, admin)
    r = client.post(f"{API}/assets", json={"tag_prefix": "LAP", "name": "Dell 5440", "category_id": cat,
                                           "quantity": 3}, headers=admin)
    assert r.status_code == 201 and [a["asset_tag"] for a in r.json()] == ["LAP-0001", "LAP-0002", "LAP-0003"]
    r = client.post(f"{API}/assets", json={"tag_prefix": "LAP", "name": "Dell 5440", "category_id": cat,
                                           "quantity": 1}, headers=admin)
    assert r.json()[0]["asset_tag"] == "LAP-0004"  # numbering continues
    s = client.get(f"{API}/assets/summary", headers=admin).json()
    assert s["items"][0] == {"name": "Dell 5440", "category": "Laptops", "total": 4, "in_stock": 4,
                             "assigned": 0, "in_repair": 0, "retired": 0}
    created = client.get(f"{API}/movements", params={"kind": "asset"}, headers=admin).json()
    assert created["total"] == 4 and {m["movement_type"] for m in created["items"]} == {"created"}


def test_serial_count_must_match(client, admin):
    cat = _cat(client, admin)
    r = client.post(f"{API}/assets", json={"tag_prefix": "MON", "name": "Dell 24", "category_id": cat,
                                           "quantity": 2, "serial_numbers": ["S1"]}, headers=admin)
    assert r.status_code == 400


def test_every_asset_change_is_logged(client, admin, staff):
    cat, room, store = _cat(client, admin), _loc(client, admin, "Room 1"), _loc(client, admin, "Storage")
    a = client.post(f"{API}/assets", json={"asset_tag": "LAP-9", "name": "Dell", "category_id": cat,
                                           "location_id": store}, headers=admin).json()[0]
    sid = _me(client, staff)
    client.post(f"{API}/assets/{a['id']}/transfer", json={"user_id": sid, "location_id": room, "note": "new hire"},
                headers=admin)
    base = {"name": "Dell", "category_id": cat, "status": "in_repair", "location_id": room}
    client.put(f"{API}/assets/{a['id']}", json=base, headers=admin)          # status change via edit
    client.post(f"{API}/assets/{a['id']}/return", json={"location_id": store}, headers=admin)

    hist = client.get(f"{API}/assets/{a['id']}/history", headers=admin).json()
    assert [h["movement_type"] for h in hist] == ["return", "status", "assign", "created"]
    assign = hist[2]
    assert assign["to_user_id"] == sid and assign["to_location_name"] == "Room 1" and assign["reason"] == "new hire"
    assert hist[1]["from_status"] == "assigned" and hist[1]["to_status"] == "in_repair"
    assert hist[0]["to_location_name"] == "Storage" and hist[0]["to_status"] == "in_stock"

    # staff sees asset movements that concern them, not other people's
    mine = client.get(f"{API}/movements", params={"kind": "asset"}, headers=staff).json()
    assert {m["asset_id"] for m in mine["items"]} == {a["id"]}
    other = client.post(f"{API}/assets", json={"asset_tag": "LAP-10", "name": "Dell", "category_id": cat},
                        headers=admin).json()[0]
    mine = client.get(f"{API}/movements", params={"kind": "asset"}, headers=staff).json()
    assert other["id"] not in {m["asset_id"] for m in mine["items"]}


def test_edit_comment_and_reverse(client, manager):
    cat = client.post(f"{API}/categories", json={"name": "Toner"}, headers=manager).json()["id"]
    p = client.post(f"{API}/products", json={"name": "Toner", "sku": "T1", "category_id": cat, "initial_stock": 10},
                    headers=manager).json()
    m = client.post(f"{API}/movements", json={"product_id": p["id"], "movement_type": "out", "quantity": 4},
                    headers=manager).json()
    r = client.patch(f"{API}/movements/{m['id']}", json={"reason": "Issued to Finance"}, headers=manager)
    assert r.json()["reason"] == "Issued to Finance" and r.json()["edited_at"]
    assert r.json()["quantity"] == 4  # quantity never edited

    rev = client.post(f"{API}/movements/{m['id']}/reverse", json={}, headers=manager)
    assert rev.status_code == 201 and rev.json()["movement_type"] == "in" and rev.json()["reverses_id"] == m["id"]
    assert client.get(f"{API}/products/{p['id']}", headers=manager).json()["current_stock"] == 10
    assert client.post(f"{API}/movements/{m['id']}/reverse", json={}, headers=manager).status_code == 400


def test_staff_cannot_edit_movements(client, manager, staff):
    cat = client.post(f"{API}/categories", json={"name": "Toner"}, headers=manager).json()["id"]
    p = client.post(f"{API}/products", json={"name": "Toner", "sku": "T2", "category_id": cat, "initial_stock": 2},
                    headers=manager).json()
    mid = client.get(f"{API}/products/{p['id']}/movements", headers=manager).json()["items"][0]["id"]
    assert client.patch(f"{API}/movements/{mid}", json={"reason": "x"}, headers=staff).status_code == 403


def test_unit_must_be_known(client, manager):
    cat = client.post(f"{API}/categories", json={"name": "Paper"}, headers=manager).json()["id"]
    r = client.post(f"{API}/products", json={"name": "A4", "sku": "P1", "category_id": cat, "unit": "kg"},
                    headers=manager)
    assert r.status_code == 422
    r = client.post(f"{API}/products", json={"name": "A4", "sku": "P1", "category_id": cat, "unit": "box"},
                    headers=manager)
    assert r.status_code == 201 and r.json()["unit"] == "box"


def test_purchase_request_flow(client, manager, staff):
    r = client.post(f"{API}/requests", json={"type": "purchase", "description": "Need a projector"}, headers=staff)
    assert r.status_code == 400  # title required
    body = {"type": "purchase", "title": "Epson EF-21 projector", "description": "Client presentations",
            "estimated_cost": "1650.00", "vendor": "TechSupply", "link": "https://example.com/ef21"}
    req = client.post(f"{API}/requests", json=body, headers=staff).json()
    assert req["title"] == "Epson EF-21 projector" and req["estimated_cost"] == "1650.00"
    client.post(f"{API}/requests/{req['id']}/approve", json={"comment": "OK, budget Q1"}, headers=manager)

    # bought + registered -> fulfil by giving the new unit (logged movement linked to request)
    cat = _cat(client, manager, "Projectors")
    unit = client.post(f"{API}/assets", json={"asset_tag": "PRJ-1", "name": "Epson EF-21", "category_id": cat},
                       headers=manager).json()[0]
    done = client.post(f"{API}/requests/{req['id']}/fulfil", json={"asset_id": unit["id"]}, headers=manager)
    assert done.json()["status"] == "fulfilled"
    hist = client.get(f"{API}/assets/{unit['id']}/history", headers=manager).json()
    assert hist[0]["movement_type"] == "assign" and hist[0]["request_id"] == req["id"]
