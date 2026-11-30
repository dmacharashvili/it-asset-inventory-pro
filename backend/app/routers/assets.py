"""/assets - individually tracked IT units (laptops, monitors, phones ...).

Every change of owner, location or status is written to the movement log automatically.
"""
import re

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user, is_manager, require_admin, require_manager_or_above
from app.database import get_db
from app.debug import debug_print
from app.models import Asset, Category, StockMovement, User
from app.schemas.asset import (AssetCreate, AssetOut, AssetUpdate, AssignIn, OwnerChange, ReassignIn, ReturnIn,
                               TransferIn)
from app.schemas.common import Page
from app.schemas.product import MovementOut
from app.services.audit_service import log_action
from app.services.expiry_service import asset_expiry_status, current_value
from app.services.movement_service import apply_asset_change, log_asset_movement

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


def _next_tags(db: Session, prefix: str, count: int) -> list[str]:
    """LAP -> next free LAP-0007, LAP-0008 ..."""
    tags = db.scalars(select(Asset.asset_tag).where(Asset.asset_tag.like(f"{prefix}-%"))).all()
    numbers = [int(m.group(1)) for t in tags if (m := re.fullmatch(rf"{re.escape(prefix)}-(\d+)", t))]
    start = max(numbers, default=0) + 1
    return [f"{prefix}-{n:04d}" for n in range(start, start + count)]


@router.get("", response_model=Page[AssetOut])
def list_assets(
    search: str | None = None,
    status_: str | None = Query(None, alias="status"),
    owner_id: int | None = None,
    location_id: int | None = None,
    category_id: int | None = None,
    name: str | None = None,
    expiring_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    """List units. Staff automatically sees only their own."""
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
    if name:
        q = q.where(Asset.name == name)
    rows = db.scalars(q.order_by(Asset.asset_tag)).all()
    items = [to_out(a) for a in rows]
    if expiring_only:
        items = [a for a in items if a.expiry_status != "ok"]
    start = (page - 1) * page_size
    return {"items": items[start:start + page_size], "total": len(items), "page": page, "page_size": page_size}


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(require_manager_or_above)):
    """Unit counts per model: total / in stock / assigned / in repair / retired."""
    rows = db.execute(
        select(Asset.name, Category.name.label("category"), Asset.status, func.count(Asset.id))
        .join(Category, Category.id == Asset.category_id)
        .where(Asset.is_active.is_(True))
        .group_by(Asset.name, Category.name, Asset.status)
    ).all()
    models: dict[tuple, dict] = {}
    for name, category, st, n in rows:
        m = models.setdefault((name, category), {"name": name, "category": category, "total": 0,
                                                 "in_stock": 0, "assigned": 0, "in_repair": 0, "retired": 0})
        m[st] = m.get(st, 0) + n
        m["total"] += n
    items = sorted(models.values(), key=lambda m: (m["category"], m["name"]))
    totals = {k: sum(m[k] for m in items) for k in ("total", "in_stock", "assigned", "in_repair", "retired")}
    return {"items": items, "totals": totals}


@router.post("/reassign", response_model=list[AssetOut])
def reassign_all(data: ReassignIn, db: Session = Depends(get_db), user: User = Depends(require_manager_or_above)):
    """Move every asset of one person to another person (or back to stock). One movement per unit."""
    source = db.get(User, data.from_user_id)
    if not source:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    target = None
    if data.to_user_id:
        target = db.get(User, data.to_user_id)
        if not target or not target.is_active:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "New owner not found or blocked")
        if target.id == source.id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose a different person")
    items = db.scalars(select(Asset).where(Asset.owner_id == source.id, Asset.is_active.is_(True))
                       .order_by(Asset.asset_tag)).all()
    if not items:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{source.full_name} has no assets")
    note = data.note or (f"Handover {source.full_name} → {target.full_name}" if target
                         else f"Returned from {source.full_name}")
    for asset in items:
        if target:
            apply_asset_change(db, asset, user, owner_id=target.id, status="assigned",
                               location_id=target.location_id or asset.location_id, reason=note)
        else:
            apply_asset_change(db, asset, user, owner_id=None, status="in_stock",
                               location_id=data.location_id or asset.location_id, reason=note)
    log_action(db, user.id, "reassign", "user", source.id, {"to": target.id if target else None, "assets": len(items)})
    db.commit()
    debug_print("assets reassigned", count=len(items), source=source.email, target=target.email if target else "stock")
    return [to_out(a) for a in items]


@router.get("/my", response_model=list[AssetOut])
def my_assets(db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """Assets assigned to me."""
    rows = db.scalars(select(Asset).where(Asset.owner_id == user.id, Asset.is_active.is_(True))).all()
    return [to_out(a) for a in rows]


@router.get("/{asset_id}", response_model=AssetOut)
def get_asset(asset_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """One asset."""
    return to_out(_get_visible(db, asset_id, user))


@router.get("/{asset_id}/history", response_model=list[MovementOut])
def asset_history(asset_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_active_user)):
    """Movement log of this unit (newest first)."""
    _get_visible(db, asset_id, user)
    return db.scalars(select(StockMovement).where(StockMovement.asset_id == asset_id)
                      .order_by(StockMovement.id.desc())).all()


@router.post("", response_model=list[AssetOut], status_code=201)
def create_assets(data: AssetCreate, db: Session = Depends(get_db), user: User = Depends(require_manager_or_above)):
    """Create one or several units (quantity). Each unit gets a 'created' movement."""
    if not db.get(Category, data.category_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Category does not exist")
    if data.tag_prefix:
        tags = _next_tags(db, data.tag_prefix.upper().strip("-"), data.quantity)
    elif data.asset_tag:
        tags = [data.asset_tag] if data.quantity == 1 else \
            [f"{data.asset_tag}-{i:02d}" for i in range(1, data.quantity + 1)]
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Give asset_tag or tag_prefix")
    if data.owner_id and data.quantity > 1:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Assign several units one by one after creating them")
    serials = [s.strip() for s in data.serial_numbers if s.strip()]
    if serials and len(serials) != data.quantity:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Give {data.quantity} serial numbers or none")
    if data.serial_number and data.quantity == 1:
        serials = [data.serial_number]

    existing = set(db.scalars(select(Asset.asset_tag).where(Asset.asset_tag.in_(tags))).all())
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Asset tag already exists: {', '.join(sorted(existing))}")
    if serials:
        dupes = db.scalars(select(Asset.serial_number).where(Asset.serial_number.in_(serials))).all()
        if dupes or len(set(serials)) != len(serials):
            raise HTTPException(status.HTTP_409_CONFLICT, f"Serial number already exists: {', '.join(dupes) or 'duplicate in list'}")

    base = data.model_dump(exclude={"asset_tag", "tag_prefix", "quantity", "serial_numbers", "serial_number", "owner_id"})
    created = []
    for i, tag in enumerate(tags):
        asset = Asset(**base, asset_tag=tag, serial_number=serials[i] if serials else None)
        db.add(asset)
        db.flush()
        log_asset_movement(db, asset, user, "created", to_location_id=asset.location_id, to_status=asset.status,
                           reason="New unit registered")
        if data.owner_id:
            apply_asset_change(db, asset, user, owner_id=data.owner_id, reason="Assigned at registration")
        log_action(db, user.id, "create", "asset", asset.id, {"tag": tag})
        created.append(asset)
    db.commit()
    debug_print("assets created", count=len(created), tags=tags)
    return [to_out(a) for a in created]


@router.put("/{asset_id}", response_model=AssetOut)
def update_asset(asset_id: int, data: AssetUpdate, db: Session = Depends(get_db),
                 user: User = Depends(require_manager_or_above)):
    """Update details. Location / status changes are logged as movements automatically."""
    asset = _get_visible(db, asset_id, user)
    values = data.model_dump()
    new_location, new_status = values.pop("location_id"), values.pop("status")
    for k, v in values.items():
        setattr(asset, k, v)
    apply_asset_change(db, asset, user, location_id=new_location, status=new_status, reason="Edited asset details")
    log_action(db, user.id, "update", "asset", asset.id)
    db.commit()
    return to_out(asset)


@router.post("/{asset_id}/transfer", response_model=AssetOut)
def transfer_asset(asset_id: int, data: TransferIn, db: Session = Depends(get_db),
                   user: User = Depends(require_manager_or_above)):
    """Move an asset: new user and/or location and/or status - one call, logged automatically."""
    asset = _get_visible(db, asset_id, user)
    changes = {}
    if data.user_id:
        target = db.get(User, data.user_id)
        if not target or not target.is_active:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "User not found or blocked")
        changes["owner_id"] = target.id
    elif data.clear_owner:
        changes["owner_id"] = None
    if data.location_id:
        changes["location_id"] = data.location_id
    if data.status:
        changes["status"] = data.status
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nothing to change")
    if asset.status == "retired" and changes.get("owner_id"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Asset is retired")
    moves = apply_asset_change(db, asset, user, reason=data.note, **changes)
    if not moves:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nothing changed")
    log_action(db, user.id, "transfer", "asset", asset.id, {"movements": len(moves)})
    db.commit()
    return to_out(asset)


@router.post("/{asset_id}/owner", response_model=AssetOut)
def change_owner(asset_id: int, data: OwnerChange, db: Session = Depends(get_db),
                 user: User = Depends(require_manager_or_above)):
    """Owner switching: give the asset straight to another person (no return needed), or back to stock."""
    asset = _get_visible(db, asset_id, user)
    if data.user_id == asset.owner_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This person already owns the asset")
    if data.user_id is None:
        apply_asset_change(db, asset, user, owner_id=None, status="in_stock", reason=data.note or "Returned to stock")
    else:
        if asset.status == "retired":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Asset is retired")
        target = db.get(User, data.user_id)
        if not target or not target.is_active:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "User not found or blocked")
        kw = {"owner_id": target.id, "status": "assigned"}
        if data.move_to_user_location and target.location_id:
            kw["location_id"] = target.location_id
        apply_asset_change(db, asset, user, reason=data.note or "Owner changed", **kw)
    log_action(db, user.id, "owner", "asset", asset.id, {"to": data.user_id})
    db.commit()
    return to_out(asset)


@router.post("/{asset_id}/assign", response_model=AssetOut)
def assign_asset(asset_id: int, data: AssignIn, db: Session = Depends(get_db),
                 user: User = Depends(require_manager_or_above)):
    """Give asset to a user (logged as 'assign' movement)."""
    asset = _get_visible(db, asset_id, user)
    if asset.status == "retired":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Asset is retired")
    target = db.get(User, data.user_id)
    if not target or not target.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "User not found or blocked")
    kw = {"owner_id": target.id, "status": "assigned"}
    if data.location_id:
        kw["location_id"] = data.location_id
    apply_asset_change(db, asset, user, reason=data.note, **kw)
    log_action(db, user.id, "assign", "asset", asset.id, {"to": target.id})
    db.commit()
    debug_print("asset assigned", tag=asset.asset_tag, to=target.email)
    return to_out(asset)


@router.post("/{asset_id}/return", response_model=AssetOut)
def return_asset(asset_id: int, data: ReturnIn, db: Session = Depends(get_db),
                 user: User = Depends(require_manager_or_above)):
    """Take asset back to stock (logged as 'return' movement)."""
    asset = _get_visible(db, asset_id, user)
    kw = {"owner_id": None, "status": "in_stock"}
    if data.location_id:
        kw["location_id"] = data.location_id
    apply_asset_change(db, asset, user, reason=data.note, **kw)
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
