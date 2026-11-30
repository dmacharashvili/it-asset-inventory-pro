"""Supplier, contract and purchase order schemas."""
from datetime import date, datetime

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel


class SupplierIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    contact_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    auto_reorder: bool = False
    is_active: bool = True


class SupplierOut(ORMModel):
    id: int
    name: str
    contact_name: str | None
    email: str | None
    phone: str | None
    auto_reorder: bool
    is_active: bool


class AutoReorderIn(BaseModel):
    auto_reorder: bool


class ContractIn(BaseModel):
    contract_no: str = Field(min_length=1, max_length=100)
    start_date: date | None = None
    end_date: date | None = None
    warning_days: int = Field(default=30, ge=0)
    file_url: str | None = None
    notes: str | None = None


class ContractOut(ORMModel):
    id: int
    supplier_id: int
    contract_no: str
    start_date: date | None
    end_date: date | None
    warning_days: int
    file_url: str | None
    notes: str | None


class PurchaseOrderIn(BaseModel):
    supplier_id: int
    product_id: int
    quantity: int = Field(gt=0)
    note: str | None = None


class ReceiveIn(BaseModel):
    invoice_no: str | None = None
    received_quantity: int | None = Field(default=None, gt=0)


class PurchaseOrderOut(ORMModel):
    id: int
    supplier_id: int
    product_id: int
    quantity: int
    status: str
    invoice_no: str | None
    note: str | None
    created_by: int | None
    sent_at: datetime | None
    received_at: datetime | None
    created_at: datetime
