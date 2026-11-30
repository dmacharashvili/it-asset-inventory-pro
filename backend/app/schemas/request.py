"""Request, approval, notification and stats schemas."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class RequestCreate(BaseModel):
    type: Literal["new_asset", "repair", "change", "custom", "stock"]
    requested_for: int | None = None  # who it is for (default: me)
    category_id: int | None = None
    product_id: int | None = None
    asset_id: int | None = None
    quantity: int = Field(default=1, gt=0)
    description: str = Field(min_length=3)
    priority: Literal["low", "normal", "high"] = "normal"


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
