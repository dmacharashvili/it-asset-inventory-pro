"""Category, Product (consumable stock) and StockMovement (immutable ledger)."""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, TimestampMixin

MOVEMENT_TYPES = ("in", "out", "adjustment")
ASSET_MOVEMENT_TYPES = ("created", "assign", "return", "transfer", "status")
UNITS = ("pcs", "box", "pack", "set", "pair", "kit", "roll", "ream", "m")  # whole-number units


class Category(Base, TimestampMixin):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20), default="consumable")  # consumable | asset
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Product(Base, TimestampMixin):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    sku: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"))
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    unit: Mapped[str] = mapped_column(String(20), default="pcs")
    pack_unit: Mapped[str | None] = mapped_column(String(20))   # e.g. "box"  (optional)
    pack_size: Mapped[int | None] = mapped_column(Integer)      # e.g. 10 -> 1 box = 10 pcs
    current_stock: Mapped[int] = mapped_column(Integer, default=0)
    reorder_level: Mapped[int] = mapped_column(Integer, default=10)  # early warning
    min_stock_level: Mapped[int] = mapped_column(Integer, default=5)  # critical
    price: Mapped[float | None] = mapped_column(Numeric(10, 2))
    expiry_date: Mapped[date | None] = mapped_column(Date)
    warning_days: Mapped[int] = mapped_column(Integer, default=30)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    category: Mapped[Category] = relationship()
    supplier: Mapped["Supplier | None"] = relationship()  # noqa: F821
    location: Mapped["Location | None"] = relationship()  # noqa: F821


class StockMovement(Base):
    """One log for everything that moves.

    kind 'stock'  (product_id set): in / out / adjustment, keeps previous_stock -> new_stock.
    kind 'asset'  (asset_id set):   created / assign / return / transfer / status - logged automatically.
    """

    __tablename__ = "stock_movements"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), index=True)
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("assets.id"), index=True)
    movement_type: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    previous_stock: Mapped[int | None] = mapped_column(Integer)
    new_stock: Mapped[int | None] = mapped_column(Integer)
    from_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    to_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    from_location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    to_location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str | None] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(String(255))
    request_id: Mapped[int | None] = mapped_column(ForeignKey("requests.id"))
    reverses_id: Mapped[int | None] = mapped_column(ForeignKey("stock_movements.id"))
    performed_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    edited_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped[Product | None] = relationship()
    asset: Mapped["Asset | None"] = relationship()  # noqa: F821
    user: Mapped["User"] = relationship(foreign_keys=[performed_by])  # noqa: F821
    from_user: Mapped["User | None"] = relationship(foreign_keys=[from_user_id])  # noqa: F821
    to_user: Mapped["User | None"] = relationship(foreign_keys=[to_user_id])  # noqa: F821
    from_location: Mapped["Location | None"] = relationship(foreign_keys=[from_location_id])  # noqa: F821
    to_location: Mapped["Location | None"] = relationship(foreign_keys=[to_location_id])  # noqa: F821

    @property
    def kind(self) -> str:
        return "asset" if self.asset_id else "stock"

    @property
    def item_label(self) -> str:
        if self.asset:
            return f"{self.asset.asset_tag} — {self.asset.name}"
        return f"{self.product.sku} — {self.product.name}" if self.product else "—"

    @property
    def performed_by_name(self) -> str | None:
        return self.user.full_name if self.user else None

    @property
    def from_user_name(self) -> str | None:
        return self.from_user.full_name if self.from_user else None

    @property
    def to_user_name(self) -> str | None:
        return self.to_user.full_name if self.to_user else None

    @property
    def from_location_name(self) -> str | None:
        return self.from_location.name if self.from_location else None

    @property
    def to_location_name(self) -> str | None:
        return self.to_location.name if self.to_location else None
