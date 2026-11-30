"""Notifications: terminal print (as in the spec), log file and in-app bell.

These functions run as FastAPI BackgroundTasks, AFTER the response is sent,
so they open their own database session.
"""
from datetime import datetime

from sqlalchemy import select

from app.database import SessionLocal
from app.debug import debug_print
from app.logging_config import logger
from app.models import Notification, Product, PurchaseOrder


def add_notification(db, type_: str, title: str, message: str, user_id: int | None = None,
                     link: str | None = None) -> None:
    """Add an in-app notification (user_id=None -> visible to all managers)."""
    db.add(Notification(user_id=user_id, type=type_, title=title, message=message, link=link))


def notify_low_stock(product_id: int, product_name: str, sku: str, current_stock: int,
                     min_stock_level: int, level: str = "critical") -> None:
    """Background task - low stock alert (print + log + bell + optional supplier reorder)."""
    # ---- exact print block from the requirements ----
    print("=" * 60)
    print("⚠ Low stock alert!" if level == "critical" else "ℹ Reorder level reached")
    print(f"Time: {datetime.now()}")
    print(f"Product: {product_name} (SKU: {sku})")
    print(f"Current stock: {current_stock}")
    print(f"Minimum level: {min_stock_level}")
    print("=" * 60, flush=True)

    logger.warning("LOW STOCK (%s) product=%s sku=%s stock=%s min=%s",
                   level, product_id, sku, current_stock, min_stock_level)

    with SessionLocal() as db:
        title = f"{'Critical' if level == 'critical' else 'Low'} stock: {product_name}"
        add_notification(db, f"{level}_stock", title,
                         f"SKU {sku}: {current_stock} left (minimum {min_stock_level}).",
                         link=f"#/products/{product_id}")

        if level == "critical":
            _auto_reorder(db, product_id)
        db.commit()


def _auto_reorder(db, product_id: int) -> None:
    """If supplier toggle is ON -> draft purchase order + 'email' supplier; else only managers know."""
    product = db.get(Product, product_id)
    supplier = product.supplier if product else None
    if not supplier or not supplier.auto_reorder:
        debug_print("auto-reorder OFF -> only stock managers notified", product_id=product_id)
        return

    open_po = db.scalar(select(PurchaseOrder).where(
        PurchaseOrder.product_id == product_id, PurchaseOrder.status.in_(("draft", "sent"))))
    if open_po:
        debug_print("open purchase order exists, skip", po_id=open_po.id)
        return

    qty = max(product.reorder_level * 2 - product.current_stock, 1)
    po = PurchaseOrder(supplier_id=supplier.id, product_id=product.id, quantity=qty,
                       status="sent", sent_at=datetime.now(), note="Automatic reorder (stock critical)")
    db.add(po)
    db.flush()
    notify_supplier(supplier.name, supplier.email, product.name, product.sku, qty, po.id)
    add_notification(db, "supplier", f"Supplier notified: {supplier.name}",
                     f"Invoice requested for {qty} x {product.name} (PO #{po.id}).", link="#/suppliers")


def notify_supplier(supplier_name: str, supplier_email: str | None, product_name: str,
                    sku: str, quantity: int, po_id: int) -> None:
    """Simulated e-mail to supplier asking for an invoice (print + log)."""
    print("-" * 60)
    print(f"✉ To supplier: {supplier_name} <{supplier_email or 'no email'}>")
    print(f"Please send an invoice for PO #{po_id}: {quantity} x {product_name} (SKU {sku})")
    print("-" * 60, flush=True)
    logger.info("SUPPLIER NOTIFIED supplier=%s po=%s qty=%s sku=%s", supplier_name, po_id, quantity, sku)
