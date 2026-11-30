"""/products - catalog of consumable stock.

NOTE: static paths (/low-stock, /expiring, /sku/...) are declared BEFORE /{product_id},
otherwise FastAPI would try to read 'low-stock' as an integer id.
"""
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.pagination import paginate
from app.core.security import get_current_active_user, require_admin, require_manager_or_above
from app.database import get_db
from app.debug import debug_print
from app.models import Category, Product, StockMovement, User
from app.schemas.common import Page
from app.schemas.product import MovementCreate, MovementOut, ProductCreate, ProductOut, ProductUpdate, UnitChange
from app.services.audit_service import log_action
from app.services.movement_service import change_unit, create_movement

router = APIRouter(prefix="/products", tags=["Products"])

SORT_FIELDS = {"name": Product.name, "current_stock": Product.current_stock,
               "created_at": Product.created_at, "sku": Product.sku}


def _get_or_404(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


@router.get("", response_model=Page[ProductOut])
def list_products(
    search: str | None = None,
    category_id: int | None = None,
    low_stock: bool = False,
    is_active: bool | None = True,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: Literal["name", "current_stock", "created_at", "sku"] = "name",
    order: Literal["asc", "desc"] = "asc",
    db: Session = Depends(get_db),
    _: User = Depends(get_current_active_user),
):
    """List with search (name/SKU), filters, sorting and pagination."""
    q = select(Product)
    if search:
        like = f"%{search}%"
        q = q.where(or_(Product.name.ilike(like), Product.sku.ilike(like)))
    if category_id:
        q = q.where(Product.category_id == category_id)
    if low_stock:
        q = q.where(Product.current_stock <= Product.min_stock_level)
    if is_active is not None:
        q = q.where(Product.is_active.is_(is_active))
    col = SORT_FIELDS[sort_by]
    q = q.order_by(col.desc() if order == "desc" else col.asc(), Product.id)
    debug_print("list products", search=search, category_id=category_id, low_stock=low_stock, page=page)
    return paginate(db, q, page, page_size, ProductOut)


@router.get("/low-stock", response_model=list[ProductOut])
def low_stock(db: Session = Depends(get_db), _: User = Depends(get_current_active_user)):
    """Active products where current_stock <= min_stock_level."""
    q = select(Product).where(Product.is_active.is_(True),
                              Product.current_stock <= Product.min_stock_level).order_by(Product.current_stock)
    return db.scalars(q).all()


@router.get("/expiring", response_model=list[ProductOut])
def expiring(db: Session = Depends(get_db), _: User = Depends(get_current_active_user)):
    """Active products whose expiry is within their warning period (or past)."""
    rows = db.scalars(select(Product).where(Product.is_active.is_(True), Product.expiry_date.is_not(None))).all()
    today = date.today()
    return [p for p in rows if today >= p.expiry_date - timedelta(days=p.warning_days)]


@router.get("/sku/{sku}", response_model=ProductOut)
def get_by_sku(sku: str, db: Session = Depends(get_db), _: User = Depends(get_current_active_user)):
    """Find product by SKU."""
    product = db.scalar(select(Product).where(Product.sku == sku))
    if not product:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_active_user)):
    """One product."""
    return _get_or_404(db, product_id)


@router.get("/{product_id}/movements", response_model=Page[MovementOut])
def product_movements(product_id: int, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                      db: Session = Depends(get_db), _: User = Depends(get_current_active_user)):
    """Movement history of one product (newest first)."""
    _get_or_404(db, product_id)
    q = select(StockMovement).where(StockMovement.product_id == product_id).order_by(StockMovement.id.desc())
    return paginate(db, q, page, page_size, MovementOut)


@router.post("", response_model=ProductOut, status_code=201)
def create_product(data: ProductCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db),
                   user: User = Depends(require_manager_or_above)):
    """Create product. If initial_stock > 0 an 'in' movement is created automatically."""
    if db.scalar(select(Product).where(Product.sku == data.sku)):
        raise HTTPException(status.HTTP_409_CONFLICT, "SKU already exists")
    if not db.get(Category, data.category_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Category does not exist")

    product = Product(**data.model_dump(exclude={"initial_stock"}), current_stock=0)
    db.add(product)
    db.flush()
    log_action(db, user.id, "create", "product", product.id, {"sku": product.sku})
    db.commit()
    debug_print("product created", id=product.id, sku=product.sku, initial_stock=data.initial_stock)

    if data.initial_stock > 0:
        create_movement(db, MovementCreate(product_id=product.id, movement_type="in",
                                           quantity=data.initial_stock, reason="Initial stock"),
                        user, background_tasks)
        db.refresh(product)
    return product


@router.put("/{product_id}", response_model=ProductOut)
def update_product(product_id: int, data: ProductUpdate, db: Session = Depends(get_db),
                   user: User = Depends(require_manager_or_above)):
    """Update product fields. current_stock can NOT be changed here (use movements).

    Changing the unit while there is stock needs a conversion -> POST /products/{id}/unit.
    """
    product = _get_or_404(db, product_id)
    if data.unit != product.unit and product.current_stock > 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"Product has {product.current_stock} {product.unit} in stock: "
                            "use 'Change unit' so the stock is converted")
    for k, v in data.model_dump().items():
        setattr(product, k, v)
    log_action(db, user.id, "update", "product", product.id)
    db.commit()
    db.refresh(product)
    return product


@router.post("/{product_id}/unit", response_model=ProductOut)
def change_product_unit(product_id: int, data: UnitChange, db: Session = Depends(get_db),
                        user: User = Depends(require_manager_or_above)):
    """Change unit with conversion, e.g. 10 pcs = 1 box: stock, levels and price are recalculated and logged."""
    product = _get_or_404(db, product_id)
    change_unit(db, product, data.unit, data.old_units, data.new_units, user, data.reason)
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=204)
def delete_product(product_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    """Soft delete (is_active=False)."""
    product = _get_or_404(db, product_id)
    product.is_active = False
    log_action(db, user.id, "delete", "product", product.id)
    db.commit()
