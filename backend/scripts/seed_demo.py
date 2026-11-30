"""Fill the database with demo data for the presentation.

Usage (from backend folder):  python -m scripts.seed_demo
Demo users (password for all: Demo1234!):
  manager@vlab.ge  (Stock Admin)
  staff@vlab.ge    (Asset Owner)
"""
from datetime import date, timedelta

from sqlalchemy import select

from app.core.security import hash_password
from app.database import SessionLocal
from app.models import (Asset, AssetHistory, Category, Department, Location, Product, StockMovement, Supplier,
                        SupplierContract, User)
from scripts.create_admin import main as create_admin


def get_or_create(db, model, lookup: dict, **values):
    """Return existing row or create it."""
    obj = db.scalar(select(model).filter_by(**lookup))
    if obj:
        return obj
    obj = model(**lookup, **values)
    db.add(obj)
    db.flush()
    return obj


def main() -> None:
    create_admin()
    today = date.today()
    with SessionLocal() as db:
        if db.scalar(select(Product).limit(1)):
            print("Demo data already present - skipped.")
            return

        it = get_or_create(db, Department, {"name": "IT"})
        fin = get_or_create(db, Department, {"name": "Finance"})
        get_or_create(db, Department, {"name": "HR"})

        pw = hash_password("Demo1234!")
        manager = get_or_create(db, User, {"email": "manager@vlab.ge"}, full_name="Nino Beridze",
                                hashed_password=pw, role="manager", department_id=it.id)
        staff = get_or_create(db, User, {"email": "staff@vlab.ge"}, full_name="Giorgi Kapanadze",
                              hashed_password=pw, role="staff", department_id=fin.id)

        site = get_or_create(db, Location, {"name": "Tbilisi HQ"}, type="site", address="Tbilisi, Georgia",
                             latitude=41.7151, longitude=44.8271)
        bld = get_or_create(db, Location, {"name": "Building A"}, type="building", parent_id=site.id)
        fl2 = get_or_create(db, Location, {"name": "Floor 2"}, type="floor", parent_id=bld.id)
        room = get_or_create(db, Location, {"name": "Room 204 - Finance"}, type="room", parent_id=fl2.id)
        store = get_or_create(db, Location, {"name": "IT Storage"}, type="storage", parent_id=bld.id)
        get_or_create(db, Location, {"name": "Batumi Office"}, type="site", address="Batumi, Georgia",
                      latitude=41.6168, longitude=41.6367)

        sup1 = get_or_create(db, Supplier, {"name": "TechSupply LLC"}, contact_name="Levan", email="sales@techsupply.ge",
                             phone="+995 555 000 111", auto_reorder=True)
        sup2 = get_or_create(db, Supplier, {"name": "OfficeLine"}, contact_name="Ana", email="orders@officeline.ge",
                             auto_reorder=False)
        db.add(SupplierContract(supplier_id=sup1.id, contract_no="TS-2026-01", start_date=today - timedelta(days=330),
                                end_date=today + timedelta(days=20), warning_days=30))

        c_cons = get_or_create(db, Category, {"name": "Consumables"}, kind="consumable", description="Toner, cables, ...")
        c_acc = get_or_create(db, Category, {"name": "Accessories"}, kind="consumable")
        c_lap = get_or_create(db, Category, {"name": "Laptops"}, kind="asset")
        c_mon = get_or_create(db, Category, {"name": "Monitors"}, kind="asset")
        get_or_create(db, Category, {"name": "Network"}, kind="asset")

        products = [
            ("HP 59A Toner", "TON-HP59A", c_cons, sup1, 3, 10, 4, 189.0),
            ("USB-C Cable 1m", "CAB-USBC-1M", c_acc, sup2, 40, 15, 5, 12.5),
            ("Wireless Mouse Logitech M185", "MOU-M185", c_acc, sup1, 12, 10, 5, 35.0),
            ("A4 Paper (box)", "PAP-A4", c_cons, sup2, 6, 8, 3, 45.0),
            ("Cat6 Patch Cord 2m", "NET-CAT6-2M", c_acc, sup1, 25, 10, 5, 6.0),
        ]
        for name, sku, cat, sup, stock, reorder, minimum, price in products:
            p = Product(name=name, sku=sku, category_id=cat.id, supplier_id=sup.id, location_id=store.id,
                        current_stock=stock, reorder_level=reorder, min_stock_level=minimum, price=price)
            db.add(p)
            db.flush()
            db.add(StockMovement(product_id=p.id, movement_type="in", quantity=stock, previous_stock=0,
                                 new_stock=stock, reason="Initial stock (demo)", performed_by=manager.id))

        assets = [
            ("LAP-0001", "Dell Latitude 5440", c_lap, "DL5440-A1", staff, room, today - timedelta(days=400), 1250,
             today + timedelta(days=15), 36),
            ("LAP-0002", "Lenovo ThinkPad T14", c_lap, "LT14-B2", None, store, today - timedelta(days=90), 1400,
             today + timedelta(days=640), 36),
            ("MON-0001", "Dell P2422H 24\"", c_mon, "DP24-C3", staff, room, today - timedelta(days=800), 260,
             today - timedelta(days=30), 48),
        ]
        for tag, name, cat, serial, owner, loc, bought, price, warranty, dep in assets:
            a = Asset(asset_tag=tag, name=name, category_id=cat.id, serial_number=serial,
                      status="assigned" if owner else "in_stock", owner_id=owner.id if owner else None,
                      location_id=loc.id, department_id=fin.id if owner else it.id, supplier_id=sup1.id,
                      purchase_date=bought, purchase_price=price, warranty_end=warranty, depreciation_months=dep)
            db.add(a)
            db.flush()
            db.add(AssetHistory(asset_id=a.id, action="created", to_user_id=a.owner_id, to_location_id=loc.id,
                                performed_by=manager.id))
        db.commit()
        print("Demo data created. Users: manager@vlab.ge / staff@vlab.ge  password: Demo1234!")


if __name__ == "__main__":
    main()
