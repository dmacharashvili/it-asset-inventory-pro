"""Demo data for the presentation - small, realistic, safe to run again.

Usage (from backend folder):   python -m scripts.seed_demo
Docker on the server:          docker compose exec api python -m scripts.seed_demo

Adds only what is missing (matched by email / SKU / asset tag / name), so it never duplicates.
All demo users: password Demo1234!   (meets the policy: 9+ chars, uppercase, number, symbol)
"""
from datetime import date, timedelta

from sqlalchemy import select

from app.core.security import hash_password
from app.database import SessionLocal
from app.models import (Asset, Category, Department, Location, Product, Request, StockMovement, Supplier,
                        SupplierContract, User)
from app.services.movement_service import apply_asset_change, log_asset_movement
from scripts.create_admin import main as create_admin

TODAY = date.today()
PASSWORD = "Demo1234!"

DEPARTMENTS = ["IT", "Finance", "HR", "Sales", "Operations"]

# (name, type, parent name, address, lat, lng)
LOCATIONS = [
    ("Tbilisi HQ", "site", None, "Tbilisi, Georgia", 41.7151, 44.8271),
    ("Building A", "building", "Tbilisi HQ", None, None, None),
    ("Floor 1", "floor", "Building A", None, None, None),
    ("Room 101 - HR", "room", "Floor 1", None, None, None),
    ("Floor 2", "floor", "Building A", None, None, None),
    ("Room 204 - Finance", "room", "Floor 2", None, None, None),
    ("Room 210 - Sales", "room", "Floor 2", None, None, None),
    ("Room 215 - IT", "room", "Floor 2", None, None, None),
    ("IT Storage", "storage", "Building A", None, None, None),
    ("Batumi Office", "site", None, "Batumi, Georgia", 41.6168, 41.6367),
    ("Room B-12 - Operations", "room", "Batumi Office", None, None, None),
]

# (email, full name, role, department, location)
USERS = [
    ("manager@vlab.ge", "Nino Beridze", "manager", "IT", "Room 215 - IT"),
    ("staff@vlab.ge", "Giorgi Kapanadze", "staff", "Finance", "Room 204 - Finance"),
    ("mariam.lomidze@vlab.ge", "Mariam Lomidze", "staff", "Finance", "Room 204 - Finance"),
    ("levan.tsiklauri@vlab.ge", "Levan Tsiklauri", "staff", "IT", "Room 215 - IT"),
    ("ana.gelashvili@vlab.ge", "Ana Gelashvili", "staff", "HR", "Room 101 - HR"),
    ("ketevan.abashidze@vlab.ge", "Ketevan Abashidze", "manager", "HR", "Room 101 - HR"),
    ("sandro.chkheidze@vlab.ge", "Sandro Chkheidze", "staff", "Sales", "Room 210 - Sales"),
    ("tamar.japaridze@vlab.ge", "Tamar Japaridze", "staff", "Sales", "Room 210 - Sales"),
    ("irakli.mamaladze@vlab.ge", "Irakli Mamaladze", "staff", "Operations", "Room B-12 - Operations"),
    ("nika.gogoladze@vlab.ge", "Nika Gogoladze", "staff", "Operations", "Room B-12 - Operations"),
]

# (tag, name, category, serial, owner email or None, purchase days ago, price, warranty days left, months)
ASSETS = [
    # laptops - one per person
    ("LAP-0001", "Dell Latitude 5440", "Laptops", "DL5440-A1", "staff@vlab.ge", 400, 1250, 15, 36),
    ("LAP-0003", "Dell Latitude 5440", "Laptops", "DL5440-A3", "mariam.lomidze@vlab.ge", 400, 1250, 330, 36),
    ("LAP-0004", "Dell Latitude 5440", "Laptops", "DL5440-A4", "ana.gelashvili@vlab.ge", 380, 1250, 350, 36),
    ("LAP-0005", "Dell Latitude 5440", "Laptops", "DL5440-A5", "sandro.chkheidze@vlab.ge", 200, 1290, 530, 36),
    ("LAP-0006", "Dell Latitude 5440", "Laptops", "DL5440-A6", "tamar.japaridze@vlab.ge", 200, 1290, 530, 36),
    ("LAP-0007", "Lenovo ThinkPad T14", "Laptops", "LT14-B7", "manager@vlab.ge", 150, 1400, 940, 36),
    ("LAP-0008", "Lenovo ThinkPad T14", "Laptops", "LT14-B8", "levan.tsiklauri@vlab.ge", 150, 1400, 940, 36),
    ("LAP-0009", "Lenovo ThinkPad T14", "Laptops", "LT14-B9", "ketevan.abashidze@vlab.ge", 120, 1400, 970, 36),
    ("LAP-0010", "Lenovo ThinkPad T14", "Laptops", "LT14-B10", "irakli.mamaladze@vlab.ge", 90, 1400, 1000, 36),
    ("LAP-0011", "Lenovo ThinkPad T14", "Laptops", "LT14-B11", "nika.gogoladze@vlab.ge", 90, 1400, 1000, 36),
    # monitors for desk workers
    ("MON-0001", "Dell P2422H 24\"", "Monitors", "DP24-C3", "staff@vlab.ge", 800, 260, -30, 48),
    ("MON-0002", "Dell P2422H 24\"", "Monitors", "DP24-C2", "mariam.lomidze@vlab.ge", 300, 260, 430, 48),
    ("MON-0003", "Dell P2422H 24\"", "Monitors", "DP24-C1", "levan.tsiklauri@vlab.ge", 300, 260, 430, 48),
    # phones for sales
    ("PHN-0001", "iPhone 15", "Phones", "IP15-D1", "sandro.chkheidze@vlab.ge", 100, 2400, 265, 24),
    ("PHN-0002", "iPhone 15", "Phones", "IP15-D2", "tamar.japaridze@vlab.ge", 100, 2400, 265, 24),
    # free units in IT Storage - ready to assign during the demo
    ("LAP-0002", "Lenovo ThinkPad T14", "Laptops", "LT14-B2", None, 90, 1400, 640, 36),
    ("LAP-0012", "Dell Latitude 5440", "Laptops", "DL5440-A12", None, 30, 1290, 700, 36),
    ("MON-0004", "Dell P2422H 24\"", "Monitors", "DP24-C4", None, 30, 260, 700, 48),
    ("MON-0005", "Dell P2422H 24\"", "Monitors", "DP24-C5", None, 30, 260, 700, 48),
    ("PHN-0003", "iPhone 15", "Phones", "IP15-D3", None, 30, 2400, 700, 24),
]

# (name, sku, category, supplier, stock, reorder, minimum, price, unit)
PRODUCTS = [
    ("HP 59A Toner", "TON-HP59A", "Consumables", "TechSupply LLC", 3, 10, 4, 189.0, "pcs"),
    ("USB-C Cable 1m", "CAB-USBC-1M", "Accessories", "OfficeLine", 40, 15, 5, 12.5, "pcs"),
    ("Wireless Mouse Logitech M185", "MOU-M185", "Accessories", "TechSupply LLC", 12, 10, 5, 35.0, "pcs"),
    ("A4 Paper (box)", "PAP-A4", "Consumables", "OfficeLine", 6, 8, 3, 45.0, "box"),
    ("Cat6 Patch Cord 2m", "NET-CAT6-2M", "Accessories", "TechSupply LLC", 25, 10, 5, 6.0, "pcs"),
]


def get_or_create(db, model, lookup: dict, **values):
    """Return the existing row or create it."""
    obj = db.scalar(select(model).filter_by(**lookup))
    if obj:
        return obj, False
    obj = model(**lookup, **values)
    db.add(obj)
    db.flush()
    return obj, True


def main() -> None:
    create_admin()
    added = {"users": 0, "assets": 0, "products": 0, "requests": 0}
    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.role == "admin").order_by(User.id))
        deps = {name: get_or_create(db, Department, {"name": name})[0] for name in DEPARTMENTS}

        locs: dict[str, Location] = {}
        for name, typ, parent, address, lat, lng in LOCATIONS:
            locs[name], _ = get_or_create(db, Location, {"name": name}, type=typ,
                                          parent_id=locs[parent].id if parent else None,
                                          address=address, latitude=lat, longitude=lng)

        users: dict[str, User] = {}
        for email, name, role, dep, loc in USERS:
            user, new = get_or_create(db, User, {"email": email}, full_name=name, role=role,
                                      hashed_password=hash_password(PASSWORD))
            user.department_id, user.location_id = deps[dep].id, locs[loc].id  # also fixes older demo rows
            users[email] = user
            added["users"] += new

        sup1, _ = get_or_create(db, Supplier, {"name": "TechSupply LLC"}, contact_name="Levan",
                                email="sales@techsupply.ge", phone="+995 555 000 111", auto_reorder=True)
        sup2, _ = get_or_create(db, Supplier, {"name": "OfficeLine"}, contact_name="Ana",
                                email="orders@officeline.ge", auto_reorder=False)
        suppliers = {"TechSupply LLC": sup1, "OfficeLine": sup2}
        get_or_create(db, SupplierContract, {"contract_no": "TS-2026-01"}, supplier_id=sup1.id,
                      start_date=TODAY - timedelta(days=330), end_date=TODAY + timedelta(days=20), warning_days=30)

        cats = {}
        for name, kind in (("Consumables", "consumable"), ("Accessories", "consumable"), ("Laptops", "asset"),
                           ("Monitors", "asset"), ("Phones", "asset"), ("Network", "asset")):
            cats[name], _ = get_or_create(db, Category, {"name": name}, kind=kind)

        for name, sku, cat, sup, stock, reorder, minimum, price, unit in PRODUCTS:
            p, new = get_or_create(db, Product, {"sku": sku}, name=name, category_id=cats[cat].id,
                                   supplier_id=suppliers[sup].id, location_id=locs["IT Storage"].id,
                                   current_stock=stock, reorder_level=reorder, min_stock_level=minimum,
                                   price=price, unit=unit)
            if sku == "CAB-USBC-1M" and not p.pack_unit:   # cables arrive in boxes of 10
                p.pack_unit, p.pack_size = "box", 10
            if new:
                db.add(StockMovement(product_id=p.id, movement_type="in", quantity=stock, previous_stock=0,
                                     new_stock=stock, reason="Initial stock", performed_by=admin.id))
                added["products"] += 1

        for tag, name, cat, serial, owner, days_ago, price, warranty_left, months in ASSETS:
            asset = db.scalar(select(Asset).where(Asset.asset_tag == tag))
            if asset is None:
                if db.scalar(select(Asset.id).where(Asset.serial_number == serial)):
                    serial = None  # serial already used by another unit in this database
                asset = Asset(asset_tag=tag, name=name, category_id=cats[cat].id, serial_number=serial,
                              status="in_stock", location_id=locs["IT Storage"].id, department_id=deps["IT"].id,
                              supplier_id=sup1.id, purchase_date=TODAY - timedelta(days=days_ago),
                              purchase_price=price, warranty_end=TODAY + timedelta(days=warranty_left),
                              depreciation_months=months)
                db.add(asset)
                db.flush()
                log_asset_movement(db, asset, admin, "created", to_location_id=asset.location_id,
                                   to_status="in_stock", reason="New unit registered")
                added["assets"] += 1
            if owner and asset.owner_id != users[owner].id:  # assign -> logged as movement
                person = users[owner]
                asset.department_id = person.department_id
                apply_asset_change(db, asset, admin, owner_id=person.id, location_id=person.location_id,
                                   status="assigned", reason="Workplace equipment")

        def add_request(title_or_desc: str, **kw):
            key = kw.get("title") or title_or_desc
            exists = db.scalar(select(Request).where((Request.title == key) | (Request.description == key)))
            if not exists:
                db.add(Request(description=title_or_desc, **kw))
                added["requests"] += 1

        sandro, mariam, ana = (users["sandro.chkheidze@vlab.ge"], users["mariam.lomidze@vlab.ge"],
                               users["ana.gelashvili@vlab.ge"])
        add_request("Client presentations at partner offices need a portable projector; "
                    "currently we borrow one from HR every week.",
                    type="purchase", title="Portable projector Epson EF-21", category_id=cats["Network"].id,
                    quantity=1, estimated_cost=1650, vendor="TechSupply LLC", priority="normal",
                    requested_by=sandro.id, requested_for=sandro.id)
        add_request("Printer in Room 204 is out of toner, month-end reports must be printed.",
                    type="stock", product_id=db.scalar(select(Product.id).where(Product.sku == "TON-HP59A")),
                    quantity=1, priority="high", requested_by=mariam.id, requested_for=mariam.id)
        laptop = db.scalar(select(Asset).where(Asset.asset_tag == "LAP-0004"))
        add_request("Battery lasts less than one hour, laptop shuts down during meetings.",
                    type="repair", asset_id=laptop.id, quantity=1, priority="normal",
                    requested_by=ana.id, requested_for=ana.id)
        db.commit()
    print(f"Demo data ready. Added: {added}. Users log in with password {PASSWORD} "
          "(manager@vlab.ge = Stock Admin, staff@vlab.ge = Asset Owner).")


if __name__ == "__main__":
    main()
