"""Import all models so SQLAlchemy and Alembic can see them."""
from app.models.asset import Asset, AssetHistory
from app.models.location import Location
from app.models.product import Category, Product, StockMovement
from app.models.request import Request, RequestApproval
from app.models.supplier import PurchaseOrder, Supplier, SupplierContract
from app.models.system import AuditLog, Notification
from app.models.user import Department, User

__all__ = [
    "Asset", "AssetHistory", "Location", "Category", "Product", "StockMovement",
    "Request", "RequestApproval", "PurchaseOrder", "Supplier", "SupplierContract",
    "AuditLog", "Notification", "Department", "User",
]
