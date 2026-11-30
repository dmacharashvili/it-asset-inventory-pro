"""Category, product and stock movement schemas."""
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel


# ---------- Category ----------
class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    kind: Literal["consumable", "asset"] = "consumable"


class CategoryOut(ORMModel):
    id: int
    name: str
    description: str | None
    kind: str
    is_active: bool


# ---------- Product ----------
class ProductBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    category_id: int
    supplier_id: int | None = None
    location_id: int | None = None
    unit: Literal["pcs", "box", "pack", "set", "roll", "ream", "m"] = "pcs"
    reorder_level: int = Field(default=10, ge=0)
    min_stock_level: int = Field(default=5, ge=0)
    price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    expiry_date: date | None = None
    warning_days: int = Field(default=30, ge=0)


class ProductCreate(ProductBase):
    sku: str = Field(min_length=1, max_length=50)
    initial_stock: int = Field(default=0, ge=0)


class ProductUpdate(ProductBase):
    """current_stock is intentionally NOT here: stock changes only via movements."""

    is_active: bool = True


class ProductOut(ORMModel):
    id: int
    name: str
    sku: str
    description: str | None
    category_id: int
    supplier_id: int | None
    location_id: int | None
    unit: str
    current_stock: int
    reorder_level: int
    min_stock_level: int
    price: Decimal | None
    expiry_date: date | None
    warning_days: int
    is_active: bool
    created_at: datetime
    updated_at: datetime | None
    stock_status: str = "ok"  # ok | low | critical | out

    @model_validator(mode="after")
    def _status(self):
        """Compute a simple badge value for the UI."""
        if self.current_stock <= 0:
            self.stock_status = "out"
        elif self.current_stock <= self.min_stock_level:
            self.stock_status = "critical"
        elif self.current_stock <= self.reorder_level:
            self.stock_status = "low"
        return self


# ---------- StockMovement ----------
class MovementCreate(BaseModel):
    product_id: int
    movement_type: Literal["in", "out", "adjustment"]
    quantity: int = Field(ge=0)
    reason: str | None = Field(default=None, max_length=255)
    request_id: int | None = None

    @model_validator(mode="after")
    def _check(self):
        """in/out need quantity > 0; adjustment needs a reason."""
        if self.movement_type in ("in", "out") and self.quantity <= 0:
            raise ValueError("quantity must be greater than 0")
        if self.movement_type == "adjustment" and not self.reason:
            raise ValueError("reason is required for adjustment")
        return self


class MovementOut(ORMModel):
    id: int
    kind: str                      # stock | asset
    product_id: int | None
    asset_id: int | None
    item_label: str
    movement_type: str
    quantity: int
    previous_stock: int | None
    new_stock: int | None
    from_user_id: int | None
    to_user_id: int | None
    from_user_name: str | None
    to_user_name: str | None
    from_location_id: int | None
    to_location_id: int | None
    from_location_name: str | None
    to_location_name: str | None
    from_status: str | None
    to_status: str | None
    reason: str | None
    request_id: int | None
    reverses_id: int | None
    performed_by: int
    performed_by_name: str | None
    created_at: datetime
    edited_at: datetime | None


class MovementEdit(BaseModel):
    """Only the comment can be edited; quantities are corrected with a reversal."""

    reason: str = Field(min_length=1, max_length=255)


class ReverseIn(BaseModel):
    reason: str | None = Field(default=None, max_length=255)
