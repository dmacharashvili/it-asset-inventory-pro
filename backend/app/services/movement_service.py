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
from sqlalchemy import select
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
