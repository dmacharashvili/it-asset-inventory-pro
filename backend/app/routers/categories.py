"""/categories - read for all, write for manager+, delete for admin."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user, require_admin, require_manager_or_above
from app.database import get_db
from app.models import Category, User
from app.schemas.product import CategoryIn, CategoryOut
from app.services.audit_service import log_action

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("", response_model=list[CategoryOut])
def list_categories(include_inactive: bool = False, db: Session = Depends(get_db),
                    _: User = Depends(get_current_active_user)):
    """All active categories (sorted by name)."""
    q = select(Category).order_by(Category.name)
    if not include_inactive:
        q = q.where(Category.is_active.is_(True))
    return db.scalars(q).all()


@router.post("", response_model=CategoryOut, status_code=201)
def create_category(data: CategoryIn, db: Session = Depends(get_db),
                    user: User = Depends(require_manager_or_above)):
    """Create category (name must be unique)."""
    if db.scalar(select(Category).where(Category.name == data.name)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Category name already exists")
    cat = Category(**data.model_dump())
    db.add(cat)
    db.flush()
    log_action(db, user.id, "create", "category", cat.id, {"name": cat.name})
    db.commit()
    return cat


@router.put("/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, data: CategoryIn, db: Session = Depends(get_db),
                    user: User = Depends(require_manager_or_above)):
    """Update category."""
    cat = db.get(Category, category_id)
    if not cat:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    clash = db.scalar(select(Category).where(Category.name == data.name, Category.id != category_id))
    if clash:
        raise HTTPException(status.HTTP_409_CONFLICT, "Category name already exists")
    for k, v in data.model_dump().items():
        setattr(cat, k, v)
    cat.is_active = True
    log_action(db, user.id, "update", "category", cat.id)
    db.commit()
    return cat


@router.delete("/{category_id}", status_code=204)
def delete_category(category_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    """Soft delete (is_active=False)."""
    cat = db.get(Category, category_id)
    if not cat:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")
    cat.is_active = False
    log_action(db, user.id, "delete", "category", cat.id)
    db.commit()
