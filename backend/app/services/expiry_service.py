"""Expiry, warranty and depreciation logic (BR-4)."""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.debug import debug_print
from app.logging_config import logger
from app.models import Asset, Notification, Product, Supplier, SupplierContract
from app.services.notification_service import add_notification


def expiry_status(end: date | None, warning_days: int, today: date | None = None) -> str:
    """ok / expiring / expired for a given end date."""
    if not end:
        return "ok"
    today = today or date.today()
    if today >= end:
        return "expired"
    if today >= end - timedelta(days=warning_days):
        return "expiring"
    return "ok"


def asset_expiry_status(asset: Asset) -> str:
    """Worst status of expiry_date and warranty_end."""
    states = [expiry_status(asset.expiry_date, asset.warning_days),
              expiry_status(asset.warranty_end, asset.warning_days)]
    for s in ("expired", "expiring"):
        if s in states:
            return s
    return "ok"


def current_value(asset: Asset, today: date | None = None) -> Decimal | None:
    """Straight-line depreciation: price x max(0, 1 - months_used / depreciation_months)."""
    if not (asset.purchase_price and asset.purchase_date and asset.depreciation_months):
        return None
    today = today or date.today()
    months = (today.year - asset.purchase_date.year) * 12 + today.month - asset.purchase_date.month
    ratio = max(Decimal(0), 1 - Decimal(months) / Decimal(asset.depreciation_months))
    return (Decimal(asset.purchase_price) * ratio).quantize(Decimal("0.01"))


def _already_notified_today(db: Session, title: str) -> bool:
    """Avoid duplicate notifications for the same item on the same day."""
    return bool(db.scalar(select(func.count()).select_from(Notification).where(
        Notification.title == title, func.date(Notification.created_at) == date.today())))


def run_expiry_check() -> int:
    """Scan assets, products and contracts; create notifications. Returns count created."""
    created = 0
    with SessionLocal() as db:
        items = []
        for a in db.scalars(select(Asset).where(Asset.is_active.is_(True))):
            for label, end in (("expiry", a.expiry_date), ("warranty", a.warranty_end)):
                st = expiry_status(end, a.warning_days)
                if st != "ok":
                    items.append((f"Asset {a.asset_tag} {label} {st}", f"{a.name}: {label} date {end}", "#/assets"))
        for p in db.scalars(select(Product).where(Product.is_active.is_(True))):
            st = expiry_status(p.expiry_date, p.warning_days)
            if st != "ok":
                items.append((f"Product {p.sku} {st}", f"{p.name}: expiry date {p.expiry_date}", "#/products"))
        for c, s in db.execute(select(SupplierContract, Supplier).join(Supplier)):
            st = expiry_status(c.end_date, c.warning_days)
            if st != "ok":
                items.append((f"Contract {c.contract_no} {st}", f"{s.name}: contract ends {c.end_date}", "#/suppliers"))

        for title, msg, link in items:
            if not _already_notified_today(db, title):
                add_notification(db, "expiry", title, msg, link=link)
                created += 1
        db.commit()
    debug_print("expiry check finished", created=created)
    logger.info("Expiry check: %s new notifications", created)
    return created
