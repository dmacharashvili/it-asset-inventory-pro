"""/requests - stock / asset / repair / custom requests with approval (step 1, multi-stage ready)."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.pagination import paginate
from app.core.security import get_current_active_user, is_manager, require_manager_or_above
from app.database import get_db
from app.debug import debug_print
from app.models import Asset, Product, Request, RequestApproval, User
from app.schemas.common import Page
from app.schemas.product import MovementCreate
from app.schemas.request import ApprovalOut, DecisionIn, FulfilIn, RequestCreate, RequestOut
from app.services.audit_service import log_action
from app.services.movement_service import apply_asset_change, create_movement
from app.services.notification_service import add_notification

router = APIRouter(prefix="/requests", tags=["Requests"])


def _get(db: Session, request_id: int, user: User) -> Request:
    req = db.get(Request, request_id)
    if not req or (not is_manager(user) and user.id not in (req.requested_by, req.requested_for)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    return req


@router.get("", response_model=Page[RequestOut])
def list_requests(status_: str | None = Query(None, alias="status"), type_: str | None = Query(None, alias="type"),
                  page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                  db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """Staff: own requests. Manager/Admin: all."""
    q = select(Request).order_by(Request.id.desc())
    if not is_manager(user):
        q = q.where((Request.requested_by == user.id) | (Request.requested_for == user.id))
    if status_:
        q = q.where(Request.status == status_)
    if type_:
        q = q.where(Request.type == type_)
    return paginate(db, q, page, page_size, RequestOut)


@router.get("/{request_id}", response_model=RequestOut)
def get_request(request_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """One request."""
    return _get(db, request_id, user)


@router.get("/{request_id}/approvals", response_model=list[ApprovalOut])
def get_approvals(request_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """Approval steps of a request."""
    _get(db, request_id, user)
    return db.scalars(select(RequestApproval).where(RequestApproval.request_id == request_id)
                      .order_by(RequestApproval.step)).all()


@router.post("", response_model=RequestOut, status_code=201)
def create_request(data: RequestCreate, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """Request form: who asks, for whom, what, how many, why."""
    if data.type == "stock" and not data.product_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Stock request needs product_id")
    if data.type == "purchase" and not data.title:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Purchase request needs a title (what to buy)")
    if data.type in ("repair", "change") and not data.asset_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Repair/change request needs asset_id")
    if data.asset_id:
        asset = db.get(Asset, data.asset_id)
        if not asset or (not is_manager(user) and asset.owner_id != user.id):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Asset not found or not yours")
    req = Request(**data.model_dump(), requested_by=user.id)
    req.requested_for = data.requested_for or user.id
    db.add(req)
    db.flush()
    what = req.title or req.description[:120]
    add_notification(db, "request", f"New {req.type.replace('_', ' ')} request #{req.id}",
                     f"{user.full_name}: {what}", link="#/requests")
    log_action(db, user.id, "create", "request", req.id)
    db.commit()
    debug_print("request created", id=req.id, type=req.type, by=user.email)
    return req


def _decide(db: Session, req: Request, user: User, decision: str, comment: str | None) -> Request:
    """Write approval row (step 1) and update status. Add more steps here in future."""
    if req.status != "pending":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Request is already {req.status}")
    db.add(RequestApproval(request_id=req.id, step=1, approver_id=user.id, decision=decision, comment=comment))
    req.status = decision
    add_notification(db, "request", f"Request #{req.id} {decision}", comment or "", user_id=req.requested_by,
                     link="#/requests")
    log_action(db, user.id, decision, "request", req.id)
    db.commit()
    debug_print("request decided", id=req.id, decision=decision)
    return req


@router.post("/{request_id}/approve", response_model=RequestOut)
def approve(request_id: int, data: DecisionIn, db: Session = Depends(get_db),
            user: User = Depends(require_manager_or_above)):
    """Approve a pending request."""
    return _decide(db, _get(db, request_id, user), user, "approved", data.comment)


@router.post("/{request_id}/reject", response_model=RequestOut)
def reject(request_id: int, data: DecisionIn, db: Session = Depends(get_db),
           user: User = Depends(require_manager_or_above)):
    """Reject a pending request."""
    return _decide(db, _get(db, request_id, user), user, "rejected", data.comment)


@router.post("/{request_id}/fulfil", response_model=RequestOut)
def fulfil(request_id: int, data: FulfilIn, background_tasks: BackgroundTasks, db: Session = Depends(get_db),
           user: User = Depends(require_manager_or_above)):
    """Fulfil an approved request: stock -> 'out' movement; asset -> assign asset."""
    req = _get(db, request_id, user)
    if req.status != "approved":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only approved requests can be fulfilled")

    if req.type == "stock":
        if not db.get(Product, req.product_id):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Product not found")
        create_movement(db, MovementCreate(product_id=req.product_id, movement_type="out", quantity=req.quantity,
                                           reason=f"Request #{req.id}", request_id=req.id), user, background_tasks)
    elif req.type in ("new_asset", "custom", "purchase") and data.asset_id:
        # give a unit from stock (for purchases: the newly bought and registered unit)
        asset = db.get(Asset, data.asset_id)
        if not asset or asset.status != "in_stock":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Asset must exist and be in stock")
        apply_asset_change(db, asset, user, owner_id=req.requested_for, status="assigned",
                           reason=f"Request #{req.id}", request_id=req.id)
        req.asset_id = asset.id
    elif req.type == "repair" and req.asset_id:
        asset = db.get(Asset, req.asset_id)
        apply_asset_change(db, asset, user, status="in_repair", reason=f"Request #{req.id}", request_id=req.id)

    req.status = "fulfilled"
    add_notification(db, "request", f"Request #{req.id} fulfilled", data.comment or "", user_id=req.requested_by,
                     link="#/requests")
    log_action(db, user.id, "fulfil", "request", req.id)
    db.commit()
    return req


@router.post("/{request_id}/cancel", response_model=RequestOut)
def cancel(request_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """Requester (or manager) cancels a pending request."""
    req = _get(db, request_id, user)
    if req.status != "pending":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only pending requests can be cancelled")
    req.status = "cancelled"
    log_action(db, user.id, "cancel", "request", req.id)
    db.commit()
    return req
