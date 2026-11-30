"""Request, approval, notification and stats schemas."""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class RequestCreate(BaseModel):
    type: Literal["new_asset", "repair", "change", "custom", "stock", "purchase"]
    requested_for: int | None = None  # who it is for (default: me)
    category_id: int | None = None
    product_id: int | None = None
    asset_id: int | None = None
    quantity: int = Field(default=1, gt=0)
    description: str = Field(min_length=3)
    priority: Literal["low", "normal", "high"] = "normal"
    # purchase request fields
    title: str | None = Field(default=None, max_length=200)
    estimated_cost: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    vendor: str | None = Field(default=None, max_length=200)
    link: str | None = Field(default=None, max_length=500)


class DecisionIn(BaseModel):
    comment: str | None = Field(default=None, max_length=255)


class FulfilIn(BaseModel):
    asset_id: int | None = None  # for asset requests: which asset to assign
    comment: str | None = None


class RequestOut(ORMModel):
    id: int
    type: str
    status: str
    priority: str
    requested_by: int
    requested_for: int | None
    category_id: int | None
    product_id: int | None
    asset_id: int | None
    quantity: int
    description: str
    title: str | None
    estimated_cost: Decimal | None
    vendor: str | None
    link: str | None
    created_at: datetime
    updated_at: datetime | None


class ApprovalOut(ORMModel):
    id: int
    step: int
    approver_id: int
    decision: str
    comment: str | None
    decided_at: datetime


class NotificationOut(ORMModel):
    id: int
    user_id: int | None
    type: str
    title: str
    message: str
    link: str | None
    is_read: bool
    created_at: datetime


class AuditOut(ORMModel):
    id: int
    user_id: int | None
    action: str
    entity: str
    entity_id: int | None
    details: dict | None
    created_at: datetime
