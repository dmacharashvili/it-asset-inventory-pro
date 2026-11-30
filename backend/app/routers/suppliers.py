"""/suppliers, contracts and /purchase-orders (send-to-supplier + replenishment forms)."""
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import require_manager_or_above
from app.database import get_db
from app.debug import debug_print
from app.models import Product, PurchaseOrder, Supplier, SupplierContract, User
from app.schemas.product import MovementCreate
from app.schemas.supplier import (AutoReorderIn, ContractIn, ContractOut, PurchaseOrderIn, PurchaseOrderOut,
                                  ReceiveIn, SupplierIn, SupplierOut)
from app.services.audit_service import log_action
from app.services.movement_service import create_movement
from app.services.notification_service import notify_supplier

router = APIRouter(tags=["Suppliers & Purchase orders"])


def _supplier(db: Session, supplier_id: int) -> Supplier:
    s = db.get(Supplier, supplier_id)
    if not s:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supplier not found")
    return s


# ---------- Suppliers ----------
@router.get("/suppliers", response_model=list[SupplierOut])
def list_suppliers(db: Session = Depends(get_db), _: User = Depends(require_manager_or_above)):
    """All suppliers."""
    return db.scalars(select(Supplier).order_by(Supplier.name)).all()


@router.post("/suppliers", response_model=SupplierOut, status_code=201)
def create_supplier(data: SupplierIn, db: Session = Depends(get_db), user: User = Depends(require_manager_or_above)):
    """Register supplier."""
    if db.scalar(select(Supplier).where(Supplier.name == data.name)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Supplier already exists")
    s = Supplier(**data.model_dump())
    db.add(s)
    db.flush()
    log_action(db, user.id, "create", "supplier", s.id)
    db.commit()
    return s


@router.put("/suppliers/{supplier_id}", response_model=SupplierOut)
def update_supplier(supplier_id: int, data: SupplierIn, db: Session = Depends(get_db),
                    user: User = Depends(require_manager_or_above)):
    """Update supplier."""
    s = _supplier(db, supplier_id)
    for k, v in data.model_dump().items():
        setattr(s, k, v)
    log_action(db, user.id, "update", "supplier", s.id)
    db.commit()
    return s


@router.patch("/suppliers/{supplier_id}/auto-reorder", response_model=SupplierOut)
def toggle_auto_reorder(supplier_id: int, data: AutoReorderIn, db: Session = Depends(get_db),
                        user: User = Depends(require_manager_or_above)):
    """The toggle: ON = supplier is asked for an invoice automatically when stock is critical."""
    s = _supplier(db, supplier_id)
    s.auto_reorder = data.auto_reorder
    log_action(db, user.id, "update", "supplier", s.id, {"auto_reorder": data.auto_reorder})
    db.commit()
    debug_print("auto-reorder toggled", supplier=s.name, value=s.auto_reorder)
    return s


@router.get("/suppliers/{supplier_id}/contracts", response_model=list[ContractOut])
def list_contracts(supplier_id: int, db: Session = Depends(get_db), _: User = Depends(require_manager_or_above)):
    """Contracts of a supplier."""
    _supplier(db, supplier_id)
    return db.scalars(select(SupplierContract).where(SupplierContract.supplier_id == supplier_id)
                      .order_by(SupplierContract.end_date)).all()


@router.post("/suppliers/{supplier_id}/contracts", response_model=ContractOut, status_code=201)
def add_contract(supplier_id: int, data: ContractIn, db: Session = Depends(get_db),
                 user: User = Depends(require_manager_or_above)):
    """Add contract to supplier."""
    _supplier(db, supplier_id)
    c = SupplierContract(supplier_id=supplier_id, **data.model_dump())
    db.add(c)
    db.flush()
    log_action(db, user.id, "create", "contract", c.id)
    db.commit()
    return c


# ---------- Purchase orders ----------
@router.get("/purchase-orders", response_model=list[PurchaseOrderOut])
def list_pos(status_filter: str | None = None, db: Session = Depends(get_db),
             _: User = Depends(require_manager_or_above)):
    """Purchase orders (newest first)."""
    q = select(PurchaseOrder).order_by(PurchaseOrder.id.desc())
    if status_filter:
        q = q.where(PurchaseOrder.status == status_filter)
    return db.scalars(q).all()


@router.post("/purchase-orders", response_model=PurchaseOrderOut, status_code=201)
def create_po(data: PurchaseOrderIn, db: Session = Depends(get_db), user: User = Depends(require_manager_or_above)):
    """Replenishment form: create a draft purchase order."""
    _supplier(db, data.supplier_id)
    if not db.get(Product, data.product_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Product not found")
    po = PurchaseOrder(**data.model_dump(), created_by=user.id, status="draft")
    db.add(po)
    db.flush()
    log_action(db, user.id, "create", "purchase_order", po.id)
    db.commit()
    return po


@router.post("/purchase-orders/{po_id}/send", response_model=PurchaseOrderOut)
def send_po(po_id: int, db: Session = Depends(get_db), user: User = Depends(require_manager_or_above)):
    """Send-to-supplier form: mark as sent and notify supplier (print/log)."""
    po = db.get(PurchaseOrder, po_id)
    if not po or po.status != "draft":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only draft orders can be sent")
    po.status, po.sent_at = "sent", datetime.now()
    notify_supplier(po.supplier.name, po.supplier.email, po.product.name, po.product.sku, po.quantity, po.id)
    log_action(db, user.id, "send", "purchase_order", po.id)
    db.commit()
    return po


@router.post("/purchase-orders/{po_id}/receive", response_model=PurchaseOrderOut)
def receive_po(po_id: int, data: ReceiveIn, background_tasks: BackgroundTasks, db: Session = Depends(get_db),
               user: User = Depends(require_manager_or_above)):
    """Goods arrived: creates an 'in' stock movement automatically."""
    po = db.get(PurchaseOrder, po_id)
    if not po or po.status not in ("draft", "sent"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Order cannot be received")
    qty = data.received_quantity or po.quantity
    po.status, po.received_at, po.invoice_no = "received", datetime.now(), data.invoice_no
    log_action(db, user.id, "receive", "purchase_order", po.id, {"qty": qty})
    db.commit()
    create_movement(db, MovementCreate(product_id=po.product_id, movement_type="in", quantity=qty,
                                       reason=f"PO #{po.id} received (invoice {data.invoice_no or '-'})"),
                    user, background_tasks)
    return po


@router.post("/purchase-orders/{po_id}/cancel", response_model=PurchaseOrderOut)
def cancel_po(po_id: int, db: Session = Depends(get_db), user: User = Depends(require_manager_or_above)):
    """Cancel an open order."""
    po = db.get(PurchaseOrder, po_id)
    if not po or po.status not in ("draft", "sent"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Order cannot be cancelled")
    po.status = "cancelled"
    log_action(db, user.id, "cancel", "purchase_order", po.id)
    db.commit()
    return po
