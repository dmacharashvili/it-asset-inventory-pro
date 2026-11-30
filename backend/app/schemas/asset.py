"""Asset and location schemas."""
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

AssetStatus = Literal["in_stock", "assigned", "in_repair", "retired"]


class AssetBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category_id: int
    serial_number: str | None = Field(default=None, max_length=100)
    status: AssetStatus = "in_stock"
    location_id: int | None = None
    department_id: int | None = None
    supplier_id: int | None = None
    purchase_date: date | None = None
    purchase_price: Decimal | None = Field(default=None, ge=0)
    warranty_end: date | None = None
    expiry_date: date | None = None
    depreciation_months: int | None = Field(default=None, ge=1)
    warning_days: int = Field(default=30, ge=0)
    notes: str | None = None


class AssetCreate(AssetBase):
    asset_tag: str = Field(min_length=1, max_length=50)
    owner_id: int | None = None


class AssetUpdate(AssetBase):
    pass


class AssetOut(ORMModel):
    id: int
    asset_tag: str
    name: str
    category_id: int
    serial_number: str | None
    status: str
    owner_id: int | None
    location_id: int | None
    department_id: int | None
    supplier_id: int | None
    purchase_date: date | None
    purchase_price: Decimal | None
    warranty_end: date | None
    expiry_date: date | None
    depreciation_months: int | None
    warning_days: int
    notes: str | None
    is_active: bool
    created_at: datetime
    expiry_status: str = "ok"  # ok | expiring | expired (filled by router)
    current_value: Decimal | None = None


class AssignIn(BaseModel):
    user_id: int
    location_id: int | None = None
    note: str | None = None


class ReturnIn(BaseModel):
    location_id: int | None = None
    note: str | None = None


class AssetHistoryOut(ORMModel):
    id: int
    asset_id: int
    action: str
    from_user_id: int | None
    to_user_id: int | None
    from_location_id: int | None
    to_location_id: int | None
    note: str | None
    performed_by: int
    created_at: datetime


# ---------- Location ----------
class LocationIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    type: Literal["site", "building", "floor", "room", "storage"] = "room"
    parent_id: int | None = None
    address: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    is_active: bool = True


class LocationOut(ORMModel):
    id: int
    name: str
    type: str
    parent_id: int | None
    address: str | None
    latitude: float | None
    longitude: float | None
    is_active: bool
