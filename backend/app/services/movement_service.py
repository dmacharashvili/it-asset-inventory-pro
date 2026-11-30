"""Core business logic: register a stock movement in ONE transaction.

Steps (BR-1):
 1. lock product row (SELECT ... FOR UPDATE) - prevents two parallel 'out's going negative
 2. validate product exists and is active
 3. compute new stock (in: +qty, out: -qty, adjustment: =qty)
 4. 'out' below zero -> 400
 5. insert movement + update product.current_stock + audit -> commit (or rollback)
 6. after commit: if a stock level was CROSSED -> background notification
"""
from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.debug import debug_print, trace
from app.logging_config import logger
from app.models import Product, StockMovement, User
from app.schemas.product import MovementCreate
from app.services.audit_service import log_action
from app.services.notification_service import notify_low_stock


def calculate_new_stock(previous: int, movement_type: str, quantity: int) -> int:
    """Pure function - easy to test and to explain."""
    if movement_type == "in":
        return previous + quantity
    if movement_type == "out":
        return previous - quantity
    return quantity  # adjustment = set directly


def crossed_level(previous: int, new: int, product: Product) -> str | None:
    """Return 'critical' / 'low' if stock went DOWN through a level, else None."""
    if previous > product.min_stock_level >= new:
        return "critical"
    if previous > product.reorder_level >= new:
        return "low"
    return None


@trace
def create_movement(db: Session, data: MovementCreate, user: User,
                    background_tasks: BackgroundTasks | None = None) -> StockMovement:
    """Register a movement and update product stock atomically."""
    try:
        product = db.scalar(select(Product).where(Product.id == data.product_id).with_for_update())
        debug_print("product locked", product_id=data.product_id, found=bool(product))

        if not product:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
        if not product.is_active:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Product is inactive")

        previous = product.current_stock
        new = calculate_new_stock(previous, data.movement_type, data.quantity)
        debug_print("stock calculated", type=data.movement_type, qty=data.quantity,
                    previous=previous, new=new)

        if new < 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                f"Insufficient stock: available {previous}, requested {data.quantity}")

        movement = StockMovement(
            product_id=product.id, movement_type=data.movement_type, quantity=data.quantity,
            previous_stock=previous, new_stock=new, reason=data.reason,
            request_id=data.request_id, performed_by=user.id,
        )
        db.add(movement)
        product.current_stock = new
        db.flush()
        log_action(db, user.id, "movement", "product", product.id,
                   {"type": data.movement_type, "qty": data.quantity, "from": previous, "to": new})
        db.commit()
        debug_print("transaction committed", movement_id=movement.id)
        logger.info("Movement #%s %s qty=%s product=%s %s->%s by user=%s",
                    movement.id, data.movement_type, data.quantity, product.sku, previous, new, user.id)
    except Exception:
        db.rollback()
        debug_print("transaction rolled back")
        raise

    level = crossed_level(previous, new, product)
    if level and background_tasks is not None:
        debug_print("stock level crossed -> background notification", level=level)
        background_tasks.add_task(
            notify_low_stock, product_id=product.id, product_name=product.name, sku=product.sku,
            current_stock=new, min_stock_level=product.min_stock_level, level=level,
        )
    return movement


# ---------------------------------------------------------------- asset movements
def log_asset_movement(db: Session, asset, user: User, movement_type: str, *, to_user_id=None,
                       to_location_id=None, to_status=None, from_user_id=None, from_location_id=None,
                       from_status=None, reason: str | None = None, request_id: int | None = None) -> StockMovement:
    """Write one asset movement row (caller commits). Called automatically by every asset change."""
    movement = StockMovement(
        asset_id=asset.id, movement_type=movement_type, quantity=1,
        from_user_id=from_user_id, to_user_id=to_user_id,
        from_location_id=from_location_id, to_location_id=to_location_id,
        from_status=from_status, to_status=to_status,
        reason=reason, request_id=request_id, performed_by=user.id,
    )
    db.add(movement)
    debug_print("asset movement logged", tag=asset.asset_tag, type=movement_type,
                user=f"{from_user_id}->{to_user_id}", location=f"{from_location_id}->{to_location_id}",
                status=f"{from_status}->{to_status}")
    return movement


def apply_asset_change(db: Session, asset, user: User, *, owner_id=..., location_id=..., status=...,
                       reason: str | None = None, request_id: int | None = None) -> list[StockMovement]:
    """Change owner / location / status of an asset and log what changed.

    Pass only what changes (... = keep). One movement per kind of change:
    owner set -> 'assign', owner cleared -> 'return', location -> 'transfer', status -> 'status'.
    """
    moves = []
    old_owner, old_loc, old_status = asset.owner_id, asset.location_id, asset.status
    new_owner = old_owner if owner_id is ... else owner_id
    new_loc = old_loc if location_id is ... else location_id
    new_status = old_status if status is ... else status

    if new_owner != old_owner:
        if new_owner and new_status in ("in_stock", old_status) and status is ...:
            new_status = "assigned"
        if not new_owner and old_status == "assigned" and status is ...:
            new_status = "in_stock"
        moves.append(log_asset_movement(
            db, asset, user, "assign" if new_owner else "return",
            from_user_id=old_owner, to_user_id=new_owner,
            from_location_id=old_loc, to_location_id=new_loc,
            from_status=old_status, to_status=new_status, reason=reason, request_id=request_id))
    elif new_loc != old_loc:
        moves.append(log_asset_movement(
            db, asset, user, "transfer", from_user_id=old_owner, to_user_id=new_owner,
            from_location_id=old_loc, to_location_id=new_loc, reason=reason, request_id=request_id))
    if new_status != old_status and not (moves and moves[0].movement_type in ("assign", "return")):
        moves.append(log_asset_movement(
            db, asset, user, "status", from_user_id=old_owner, to_user_id=new_owner,
            from_status=old_status, to_status=new_status, reason=reason, request_id=request_id))

    asset.owner_id, asset.location_id, asset.status = new_owner, new_loc, new_status
    return moves


# ---------------------------------------------------------------- edit / reverse
def edit_movement_reason(db: Session, movement: StockMovement, reason: str, user: User) -> StockMovement:
    """Only the comment is editable; old value is kept in the audit log."""
    old = movement.reason
    movement.reason = reason
    movement.edited_by = user.id
    movement.edited_at = func.now()
    log_action(db, user.id, "edit", "movement", movement.id, {"reason_from": old, "reason_to": reason})
    db.commit()
    db.refresh(movement)
    return movement


@trace
def reverse_movement(db: Session, movement: StockMovement, user: User, reason: str | None = None,
                     background_tasks: BackgroundTasks | None = None) -> StockMovement:
    """Correct a wrong stock movement with an opposite one (history stays complete)."""
    if movement.kind != "stock":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Asset movements are corrected by moving the asset again")
    if movement.reverses_id or db.scalar(select(StockMovement).where(StockMovement.reverses_id == movement.id)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This movement is already a reversal or was reversed")
    if movement.movement_type == "in":
        data = MovementCreate(product_id=movement.product_id, movement_type="out", quantity=movement.quantity,
                              reason=reason or f"Reversal of #{movement.id}")
    elif movement.movement_type == "out":
        data = MovementCreate(product_id=movement.product_id, movement_type="in", quantity=movement.quantity,
                              reason=reason or f"Reversal of #{movement.id}")
    else:  # adjustment: set back to the stock before it, relative to today's stock
        product = db.get(Product, movement.product_id)
        target = product.current_stock - (movement.new_stock - movement.previous_stock)
        data = MovementCreate(product_id=movement.product_id, movement_type="adjustment", quantity=max(target, 0),
                              reason=reason or f"Reversal of #{movement.id}")
    new = create_movement(db, data, user, background_tasks)
    new.reverses_id = movement.id
    db.commit()
    return new
