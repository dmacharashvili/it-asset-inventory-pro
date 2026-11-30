"""/movements - stock ledger (no update / delete: history is immutable)."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.pagination import paginate
from app.core.security import get_current_active_user, is_manager, require_staff_or_above
from app.database import get_db
from app.debug import debug_print
from app.models import Request, StockMovement, User
from app.schemas.common import Page
from app.schemas.product import MovementCreate, MovementOut
from app.services.movement_service import create_movement

router = APIRouter(prefix="/movements", tags=["Movements"])


@router.get("", response_model=Page[MovementOut])
def list_movements(
    product_id: int | None = None,
    movement_type: str | None = None,
    performed_by: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """Movement history with filters (newest first)."""
    q = select(StockMovement)
    if product_id:
        q = q.where(StockMovement.product_id == product_id)
    if movement_type:
        q = q.where(StockMovement.movement_type == movement_type)
    if performed_by:
        q = q.where(StockMovement.performed_by == performed_by)
    if date_from:
        q = q.where(StockMovement.created_at >= datetime.combine(date_from, time.min))
    if date_to:
        q = q.where(StockMovement.created_at < datetime.combine(date_to + timedelta(days=1), time.min))
    return paginate(db, q.order_by(StockMovement.id.desc()), page, page_size, MovementOut)


@router.get("/{movement_id}", response_model=MovementOut)
def get_movement(movement_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_active_user)):
    """One movement."""
    m = db.get(StockMovement, movement_id)
    if not m:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movement not found")
    return m


def _check_staff_rules(db: Session, data: MovementCreate, user: User) -> Request:
    """Staff (Asset Owner) may only take stock OUT against their own APPROVED stock request."""
    if data.movement_type != "out" or not data.request_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Staff can only register 'out' movements linked to an approved request")
    req = db.get(Request, data.request_id)
    if (not req or req.status != "approved" or req.type != "stock"
            or user.id not in (req.requested_by, req.requested_for)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Request is not an approved stock request of yours")
    if req.product_id != data.product_id or data.quantity > req.quantity:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Product or quantity does not match the request")
    return req


@router.post("", response_model=MovementOut, status_code=201)
def register_movement(data: MovementCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db),
                      user: User = Depends(require_staff_or_above)):
    """Register in / out / adjustment. Whole operation is one transaction."""
    debug_print("POST /movements", user=user.email, role=user.role, data=data.model_dump())
    req = None
    if not is_manager(user):
        req = _check_staff_rules(db, data, user)
    movement = create_movement(db, data, user, background_tasks)
    if req:
        req.status = "fulfilled"
        db.commit()
    return movement
