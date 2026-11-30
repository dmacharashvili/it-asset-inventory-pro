"""/admin - stats, audit log, checks, notifications (users live in routers/users.py)."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.pagination import paginate
from app.core.security import get_current_active_user, is_manager, require_admin, require_manager_or_above
from app.database import get_db
from app.models import Asset, AuditLog, Notification, Product, Request, StockMovement, User
from app.schemas.common import Page
from app.schemas.request import AuditOut, NotificationOut
from app.services.expiry_service import asset_expiry_status, run_expiry_check

router = APIRouter(tags=["Admin"])


# ---------- stats ----------
@router.get("/admin/stats")
def stats(db: Session = Depends(get_db), _: User = Depends(require_manager_or_above)):
    """Dashboard numbers."""
    today = datetime.combine(date.today(), time.min)
    week = today - timedelta(days=6)
    count = lambda q: db.scalar(q) or 0  # noqa: E731

    top = db.execute(
        select(Product.id, Product.name, Product.sku, func.sum(StockMovement.quantity).label("qty"),
               func.count(StockMovement.id).label("moves"))
        .join(StockMovement, StockMovement.product_id == Product.id).where(StockMovement.created_at >= today - timedelta(days=30))
        .group_by(Product.id).order_by(func.count(StockMovement.id).desc()).limit(5)
    ).all()
    daily = db.execute(
        select(func.date(StockMovement.created_at).label("day"), func.count().label("n"))
        .where(StockMovement.created_at >= week).group_by("day").order_by("day")
    ).all()
    assets = db.scalars(select(Asset).where(Asset.is_active.is_(True))).all()
    by_status: dict[str, int] = {}
    for a in assets:
        by_status[a.status] = by_status.get(a.status, 0) + 1

    return {
        "total_products": count(select(func.count()).select_from(Product).where(Product.is_active.is_(True))),
        "low_stock": count(select(func.count()).select_from(Product).where(
            Product.is_active.is_(True), Product.current_stock <= Product.min_stock_level)),
        "total_assets": len(assets),
        "assets_by_status": by_status,
        "expiring_assets": sum(1 for a in assets if asset_expiry_status(a) != "ok"),
        "movements_today": count(select(func.count()).select_from(StockMovement)
                                 .where(StockMovement.created_at >= today)),
        "movements_week": count(select(func.count()).select_from(StockMovement)
                                .where(StockMovement.created_at >= week)),
        "pending_requests": count(select(func.count()).select_from(Request).where(Request.status == "pending")),
        "movements_per_day": [{"day": str(d.day), "count": d.n} for d in daily],
        "top_products": [{"id": t.id, "name": t.name, "sku": t.sku, "quantity": int(t.qty), "moves": t.moves}
                         for t in top],
    }


@router.get("/admin/audit-log", response_model=Page[AuditOut])
def audit_log(entity: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
              db: Session = Depends(get_db), _: User = Depends(require_admin)):
    """Who did what (newest first)."""
    q = select(AuditLog).order_by(AuditLog.id.desc())
    if entity:
        q = q.where(AuditLog.entity == entity)
    return paginate(db, q, page, page_size, AuditOut)


@router.post("/admin/run-checks")
def run_checks(_: User = Depends(require_manager_or_above)):
    """Run the expiry / warranty / contract check now (also runs automatically every 24h)."""
    return {"created": run_expiry_check()}


# ---------- notifications (bell) ----------
def _my_notifications(user: User):
    cond = Notification.user_id == user.id
    if is_manager(user):
        cond = or_(cond, Notification.user_id.is_(None))
    return cond


@router.get("/notifications", response_model=list[NotificationOut])
def my_notifications(unread_only: bool = False, db: Session = Depends(get_db),
                     user: User = Depends(get_current_active_user)):
    """Latest 50 notifications for me (managers also see broadcast ones)."""
    q = select(Notification).where(_my_notifications(user))
    if unread_only:
        q = q.where(Notification.is_read.is_(False))
    return db.scalars(q.order_by(Notification.id.desc()).limit(50)).all()


@router.patch("/notifications/read-all", status_code=204)
def read_all(db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """Mark all my notifications as read."""
    db.execute(update(Notification).where(_my_notifications(user)).values(is_read=True))
    db.commit()


@router.patch("/notifications/{notification_id}/read", status_code=204)
def read_one(notification_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """Mark one notification as read."""
    n = db.scalar(select(Notification).where(Notification.id == notification_id, _my_notifications(user)))
    if not n:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    n.is_read = True
    db.commit()
