"""/assets - individually tracked IT items (laptops, monitors, phones ...)."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user, is_manager, require_admin, require_manager_or_above
from app.database import get_db
from app.debug import debug_print
from app.models import Asset, AssetHistory, Category, User
from app.schemas.asset import AssetCreate, AssetHistoryOut, AssetOut, AssetUpdate, AssignIn, ReturnIn
from app.schemas.common import Page
from app.services.audit_service import log_action
from app.services.expiry_service import asset_expiry_status, current_value

router = APIRouter(prefix="/assets", tags=["Assets"])


def to_out(asset: Asset) -> AssetOut:
    """ORM -> schema, plus computed expiry status and depreciated value."""
    out = AssetOut.model_validate(asset)
    out.expiry_status = asset_expiry_status(asset)
    out.current_value = current_value(asset)
    return out


def _get_visible(db: Session, asset_id: int, user: User) -> Asset:
    """Staff sees only own assets; managers see all."""
    asset = db.get(Asset, asset_id)
    if not asset or (not is_manager(user) and asset.owner_id != user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Asset not found")
    return asset


def _history(db, asset: Asset, action: str, user: User, **kw) -> None:
    db.add(AssetHistory(asset_id=asset.id, action=action, performed_by=user.id, **kw))


@router.get("", response_model=Page[AssetOut])
def list_assets(
    search: str | None = None,
    status_: str | None = Query(None, alias="status"),
    owner_id: int | None = None,
    location_id: int | None = None,
    category_id: int | None = None,
    expiring_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List assets. Staff automatically sees only their own."""
    q = select(Asset).where(Asset.is_active.is_(True))
    if not is_manager(user):
        q = q.where(Asset.owner_id == user.id)
    elif owner_id:
        q = q.where(Asset.owner_id == owner_id)
    if search:
        like = f"%{search}%"
        q = q.where(or_(Asset.name.ilike(like), Asset.asset_tag.ilike(like), Asset.serial_number.ilike(like)))
    if status_:
        q = q.where(Asset.status == status_)
    if location_id:
        q = q.where(Asset.location_id == location_id)
    if category_id:
        q = q.where(Asset.category_id == category_id)
    rows = db.scalars(q.order_by(Asset.asset_tag)).all()
    items = [to_out(a) for a in rows]
    if expiring_only:
        items = [a for a in items if a.expiry_status != "ok"]
    start = (page - 1) * page_size
    return {"items": items[start:start + page_size], "total": len(items), "page": page, "page_size": page_size}


@router.get("/my", response_model=list[AssetOut])
def my_assets(db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """Assets assigned to me."""
    rows = db.scalars(select(Asset).where(Asset.owner_id == user.id, Asset.is_active.is_(True))).all()
    return [to_out(a) for a in rows]


@router.get("/{asset_id}", response_model=AssetOut)
def get_asset(asset_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """One asset."""
    return to_out(_get_visible(db, asset_id, user))


@router.get("/{asset_id}/history", response_model=list[AssetHistoryOut])
def asset_history(asset_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """Who had this asset and where it was (newest first)."""
    _get_visible(db, asset_id, user)
    return db.scalars(select(AssetHistory).where(AssetHistory.asset_id == asset_id)
                      .order_by(AssetHistory.id.desc())).all()


@router.post("", response_model=AssetOut, status_code=201)
def create_asset(data: AssetCreate, db: Session = Depends(get_db), user: User = Depends(require_manager_or_above)):
    """Create asset (asset_tag and serial_number must be unique)."""
    if db.scalar(select(Asset).where(Asset.asset_tag == data.asset_tag)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Asset tag already exists")
    if data.serial_number and db.scalar(select(Asset).where(Asset.serial_number == data.serial_number)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Serial number already exists")
    if not db.get(Category, data.category_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Category does not exist")
    asset = Asset(**data.model_dump())
    if asset.owner_id:
        asset.status = "assigned"
    db.add(asset)
    db.flush()
    _history(db, asset, "created", user, to_user_id=asset.owner_id, to_location_id=asset.location_id)
    log_action(db, user.id, "create", "asset", asset.id, {"tag": asset.asset_tag})
    db.commit()
    debug_print("asset created", id=asset.id, tag=asset.asset_tag)
    return to_out(asset)


@router.put("/{asset_id}", response_model=AssetOut)
def update_asset(asset_id: int, data: AssetUpdate, db: Session = Depends(get_db),
                 user: User = Depends(require_manager_or_above)):
    """Update asset details (owner changes go through /assign and /return)."""
    asset = _get_visible(db, asset_id, user)
    old_location, old_status = asset.location_id, asset.status
    for k, v in data.model_dump().items():
        setattr(asset, k, v)
    if old_location != asset.location_id:
        _history(db, asset, "moved", user, from_location_id=old_location, to_location_id=asset.location_id)
    if old_status != asset.status and asset.status in ("in_repair", "retired"):
        _history(db, asset, "repair" if asset.status == "in_repair" else "retired", user)
    log_action(db, user.id, "update", "asset", asset.id)
    db.commit()
    return to_out(asset)


@router.post("/{asset_id}/assign", response_model=AssetOut)
def assign_asset(asset_id: int, data: AssignIn, db: Session = Depends(get_db),
                 user: User = Depends(require_manager_or_above)):
    """Give asset to a user."""
    asset = _get_visible(db, asset_id, user)
    if asset.status == "retired":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Asset is retired")
    target = db.get(User, data.user_id)
    if not target or not target.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "User not found or blocked")
    _history(db, asset, "assigned", user, from_user_id=asset.owner_id, to_user_id=target.id,
             from_location_id=asset.location_id, to_location_id=data.location_id or asset.location_id,
             note=data.note)
    asset.owner_id = target.id
    asset.status = "assigned"
    if data.location_id:
        asset.location_id = data.location_id
    log_action(db, user.id, "assign", "asset", asset.id, {"to": target.id})
    db.commit()
    debug_print("asset assigned", tag=asset.asset_tag, to=target.email)
    return to_out(asset)


@router.post("/{asset_id}/return", response_model=AssetOut)
def return_asset(asset_id: int, data: ReturnIn, db: Session = Depends(get_db),
                 user: User = Depends(require_manager_or_above)):
    """Take asset back to stock."""
    asset = _get_visible(db, asset_id, user)
    _history(db, asset, "returned", user, from_user_id=asset.owner_id, from_location_id=asset.location_id,
             to_location_id=data.location_id or asset.location_id, note=data.note)
    asset.owner_id = None
    asset.status = "in_stock"
    if data.location_id:
        asset.location_id = data.location_id
    log_action(db, user.id, "return", "asset", asset.id)
    db.commit()
    return to_out(asset)


@router.delete("/{asset_id}", status_code=204)
def delete_asset(asset_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    """Soft delete."""
    asset = _get_visible(db, asset_id, user)
    asset.is_active = False
    log_action(db, user.id, "delete", "asset", asset.id)
    db.commit()
