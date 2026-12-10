import csv
import io
from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.core.rbac import PermissionCode
from app.models.invoices import Invoice
from app.models.parties import Customer, Supplier
from app.models.recovery import ReminderLog
from app.schemas.common import CustomerCreate, SupplierCreate
from app.services.ledger import d, record_audit

router = APIRouter(prefix="/api", tags=["Customers & Suppliers"])


def _compute_customer_metrics(db: Session, company_id: str, customer_id: str) -> dict:
    invs = db.scalars(
        select(Invoice).where(
            Invoice.company_id == company_id,
            Invoice.customer_id == customer_id,
            Invoice.invoice_type == "sales",
            Invoice.validation_status == "validated",
            Invoice.is_deleted.is_(False),
        )
    ).all()
    today = date.today()
    total_invoiced = sum((d(i.total_amount) for i in invs), Decimal("0.00"))
    total_paid = sum((d(i.paid_amount) for i in invs), Decimal("0.00"))
    outstanding = sum((d(i.outstanding_amount) for i in invs), Decimal("0.00"))
    overdue = sum(
        (d(i.outstanding_amount) for i in invs if d(i.outstanding_amount) > Decimal("0.00") and i.due_date < today),
        Decimal("0.00"),
    )
    disputed_count = sum(1 for i in invs if i.is_disputed)
    return {
        "invoice_count": len(invs),
        "total_invoiced": str(total_invoiced),
        "total_paid": str(total_paid),
        "outstanding_amount": str(outstanding),
        "overdue_amount": str(overdue),
        "disputed_invoices": disputed_count,
    }


@router.get("/customers")
def list_customers(
    ctx: AuthContext = Depends(require_permission(PermissionCode.CUSTOMERS_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Customer).where(Customer.company_id == ctx.company.id, Customer.is_deleted.is_(False))
    ).all()
    result = []
    for c in rows:
        metrics = _compute_customer_metrics(db, ctx.company.id, c.id)
        result.append(
            {
                "id": c.id,
                "name": c.name,
                "business_name": c.business_name,
                "contact_person": c.contact_person,
                "authorized_email": c.authorized_email,
                "authorized_phone": c.authorized_phone,
                "whatsapp_opt_in": c.whatsapp_opt_in,
                "billing_address": c.billing_address,
                "business_reference": c.business_reference,
                "default_credit_days": c.default_credit_days,
                "currency": c.currency,
                **metrics,
            }
        )
    return result


@router.post("/customers", status_code=201)
def create_customer(
    payload: CustomerCreate,
    ctx: AuthContext = Depends(require_permission(PermissionCode.CUSTOMERS_WRITE.value)),
    db: Session = Depends(get_db),
):
    c = Customer(
        company_id=ctx.company.id,
        currency=ctx.company.currency,
        **payload.model_dump(),
    )
    db.add(c)
    db.flush()
    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="customer.created",
        entity_type="customer",
        entity_id=c.id,
        details={"business_name": c.business_name},
    )
    db.commit()
    return {"id": c.id, "business_name": c.business_name, "name": c.name}


@router.post("/customers/import")
async def import_customers_csv(
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(require_permission(PermissionCode.CUSTOMERS_WRITE.value)),
    db: Session = Depends(get_db),
):
    content = await file.read()
    text = content.decode("utf-8", errors="ignore")
    reader = csv.DictReader(io.StringIO(text))
    created = 0
    for row in reader:
        norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        bname = norm.get("business_name") or norm.get("name")
        if not bname:
            continue
        db.add(
            Customer(
                company_id=ctx.company.id,
                name=norm.get("name") or bname,
                business_name=bname,
                contact_person=norm.get("contact_person"),
                authorized_email=norm.get("email") or norm.get("authorized_email"),
                authorized_phone=norm.get("phone") or norm.get("authorized_phone"),
                billing_address=norm.get("billing_address"),
                business_reference=norm.get("gstin") or norm.get("business_reference"),
                currency=ctx.company.currency,
            )
        )
        created += 1
    db.commit()
    return {"imported": created}


@router.get("/customers/{customer_id}")
def get_customer_detail(
    customer_id: str,
    ctx: AuthContext = Depends(require_permission(PermissionCode.CUSTOMERS_VIEW.value)),
    db: Session = Depends(get_db),
):
    c = db.get(Customer, customer_id)
    if not c or c.company_id != ctx.company.id or c.is_deleted:
        raise HTTPException(status_code=404, detail="Customer not found")

    invs = db.scalars(
        select(Invoice).where(
            Invoice.company_id == ctx.company.id,
            Invoice.customer_id == c.id,
            Invoice.invoice_type == "sales",
            Invoice.is_deleted.is_(False),
        )
    ).all()
    comms = db.scalars(
        select(ReminderLog).where(
            ReminderLog.company_id == ctx.company.id,
            ReminderLog.customer_id == c.id,
        )
    ).all()
    metrics = _compute_customer_metrics(db, ctx.company.id, c.id)
    return {
        "id": c.id,
        "name": c.name,
        "business_name": c.business_name,
        "contact_person": c.contact_person,
        "authorized_email": c.authorized_email,
        "authorized_phone": c.authorized_phone,
        "billing_address": c.billing_address,
        "business_reference": c.business_reference,
        **metrics,
        "invoices": [
            {
                "id": i.id,
                "invoice_number": i.invoice_number,
                "issue_date": i.issue_date.isoformat(),
                "due_date": i.due_date.isoformat(),
                "total_amount": str(i.total_amount),
                "paid_amount": str(i.paid_amount),
                "outstanding_amount": str(i.outstanding_amount),
                "status": i.status,
                "validation_status": i.validation_status,
            }
            for i in invs
        ],
        "communication_history": [
            {
                "id": r.id,
                "channel": r.channel,
                "subject": r.subject,
                "approval_status": r.approval_status,
                "sent_at": r.sent_at.isoformat() if r.sent_at else None,
            }
            for r in comms
        ],
    }


@router.get("/suppliers")
def list_suppliers(
    ctx: AuthContext = Depends(require_permission(PermissionCode.SUPPLIERS_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Supplier).where(Supplier.company_id == ctx.company.id, Supplier.is_deleted.is_(False))
    ).all()
    out = []
    for s in rows:
        invs = db.scalars(
            select(Invoice).where(
                Invoice.company_id == ctx.company.id,
                Invoice.supplier_id == s.id,
                Invoice.invoice_type == "purchase",
                Invoice.validation_status == "validated",
                Invoice.is_deleted.is_(False),
            )
        ).all()
        payable = sum((d(i.outstanding_amount) for i in invs), Decimal("0.00"))
        paid = sum((d(i.paid_amount) for i in invs), Decimal("0.00"))
        total = sum((d(i.total_amount) for i in invs), Decimal("0.00"))
        out.append(
            {
                "id": s.id,
                "name": s.name,
                "business_name": s.business_name,
                "contact_person": s.contact_person,
                "email": s.email,
                "phone": s.phone,
                "tax_reference": s.tax_reference,
                "payment_terms_days": s.payment_terms_days,
                "beneficiary_bank_name": s.beneficiary_bank_name,
                "beneficiary_account_masked": s.beneficiary_account_masked,
                "total_billed": str(total),
                "total_paid": str(paid),
                "outstanding_payable": str(payable),
                "currency": s.currency,
            }
        )
    return out


@router.post("/suppliers", status_code=201)
def create_supplier(
    payload: SupplierCreate,
    ctx: AuthContext = Depends(require_permission(PermissionCode.SUPPLIERS_WRITE.value)),
    db: Session = Depends(get_db),
):
    s = Supplier(
        company_id=ctx.company.id,
        currency=ctx.company.currency,
        **payload.model_dump(),
    )
    db.add(s)
    db.flush()
    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="supplier.created",
        entity_type="supplier",
        entity_id=s.id,
        details={"business_name": s.business_name},
    )
    db.commit()
    return {"id": s.id, "business_name": s.business_name, "name": s.name}


@router.get("/suppliers/{supplier_id}")
def get_supplier_detail(
    supplier_id: str,
    ctx: AuthContext = Depends(require_permission(PermissionCode.SUPPLIERS_VIEW.value)),
    db: Session = Depends(get_db),
):
    s = db.get(Supplier, supplier_id)
    if not s or s.company_id != ctx.company.id or s.is_deleted:
        raise HTTPException(status_code=404, detail="Supplier not found")
    invs = db.scalars(
        select(Invoice).where(
            Invoice.company_id == ctx.company.id,
            Invoice.supplier_id == s.id,
            Invoice.invoice_type == "purchase",
            Invoice.is_deleted.is_(False),
        )
    ).all()
    return {
        "id": s.id,
        "name": s.name,
        "business_name": s.business_name,
        "email": s.email,
        "phone": s.phone,
        "beneficiary_bank_name": s.beneficiary_bank_name,
        "beneficiary_account_masked": s.beneficiary_account_masked,
        "invoices": [
            {
                "id": i.id,
                "invoice_number": i.invoice_number,
                "due_date": i.due_date.isoformat(),
                "total_amount": str(i.total_amount),
                "paid_amount": str(i.paid_amount),
                "outstanding_amount": str(i.outstanding_amount),
                "status": i.status,
            }
            for i in invs
        ],
    }
