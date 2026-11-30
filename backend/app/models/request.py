"""Requests (one entity for all request forms) and approvals (multi-stage ready)."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin

REQUEST_TYPES = ("new_asset", "repair", "change", "custom", "stock", "purchase")
REQUEST_STATUSES = ("pending", "approved", "rejected", "fulfilled", "cancelled")


class Request(Base, TimestampMixin):
    __tablename__ = "requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    priority: Mapped[str] = mapped_column(String(10), default="normal")  # low | normal | high
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    requested_for: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"))
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    description: Mapped[str] = mapped_column(Text)
    # purchase request (buy new equipment)
    title: Mapped[str | None] = mapped_column(String(200))
    estimated_cost: Mapped[float | None] = mapped_column(Numeric(10, 2))
    vendor: Mapped[str | None] = mapped_column(String(200))
    link: Mapped[str | None] = mapped_column(String(500))

    requester: Mapped["User"] = relationship(foreign_keys=[requested_by])  # noqa: F821
    beneficiary: Mapped["User | None"] = relationship(foreign_keys=[requested_for])  # noqa: F821


class RequestApproval(Base):
    __tablename__ = "request_approvals"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("requests.id"), index=True)
    step: Mapped[int] = mapped_column(Integer, default=1)  # add steps 2, 3... later
    approver_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    decision: Mapped[str] = mapped_column(String(20))  # approved | rejected
    comment: Mapped[str | None] = mapped_column(String(255))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now)
