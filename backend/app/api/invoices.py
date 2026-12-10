import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, get_auth_context
from app.core.config import UPLOAD_DIR
from app.core.database import get_db
from app.core.rbac import PermissionCode
from app.models.invoices import Invoice, InvoiceDocument
from app.models.parties import Customer, Supplier
from app.schemas.common import InvoiceCreate, InvoiceValidateRequest
from app.services.event_bus import EventBus
from app.services.invoice_extractor import compute_file_hash, extract_invoice_from_file
from app.services.ledger import compute_aging_bucket, d, record_audit

router = APIRouter(prefix="/api/invoices", tags=["Invoices (Shared Engine)"])


def _check_invoice_view_perm(ctx: AuthContext, invoice_type: str | None = None):
    if invoice_type == "purchase":
        if PermissionCode.PURCHASE_INVOICES_VIEW.value not in ctx.permissions:
            raise HTTPException(status_code=403, detail="Requires purchase_invoices:view permission")
    elif invoice_type == "sales":
        if PermissionCode.SALES_INVOICES_VIEW.value not in ctx.permissions:
            raise HTTPException(status_code=403, detail="Requires sales_invoices:view permission")
    else:
        if (
            PermissionCode.SALES_INVOICES_VIEW.value not in ctx.permissions
            and PermissionCode.PURCHASE_INVOICES_VIEW.value not in ctx.permissions
        ):
            raise HTTPException(status_code=403, detail="Requires invoice view permission")


@router.get("")
def list_invoices(
    invoice_type: str | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    _check_invoice_view_perm(ctx, invoice_type)
    stmt = select(Invoice).where(Invoice.company_id == ctx.company.id, Invoice.is_deleted.is_(False))
    if invoice_type:
        stmt = stmt.where(Invoice.invoice_type == invoice_type)
    else:
        allowed_types = []
        if PermissionCode.SALES_INVOICES_VIEW.value in ctx.permissions:
            allowed_types.append("sales")
        if PermissionCode.PURCHASE_INVOICES_VIEW.value in ctx.permissions:
            allowed_types.append("purchase")
        stmt = stmt.where(Invoice.invoice_type.in_(allowed_types))

    rows = db.scalars(stmt.order_by(Invoice.due_date.asc())).all()
    customers = {c.id: c.business_name for c in db.scalars(select(Customer).where(Customer.company_id == ctx.company.id)).all()}
    suppliers = {s.id: s.business_name for s in db.scalars(select(Supplier).where(Supplier.company_id == ctx.company.id)).all()}

    out = []
    for inv in rows:
        bucket, days_over = compute_aging_bucket(inv)
        party_name = (
            customers.get(inv.customer_id, "Unassigned Customer")
            if inv.invoice_type == "sales"
            else suppliers.get(inv.supplier_id, "Unassigned Supplier")
        )
        out.append(
            {
                "id": inv.id,
                "invoice_type": inv.invoice_type,
                "invoice_number": inv.invoice_number,
                "customer_id": inv.customer_id,
                "supplier_id": inv.supplier_id,
                "party_name": party_name,
                "issue_date": inv.issue_date.isoformat(),
                "due_date": inv.due_date.isoformat(),
                "currency": inv.currency,
                "subtotal_amount": str(inv.subtotal_amount),
                "tax_amount": str(inv.tax_amount),
                "total_amount": str(inv.total_amount),
                "paid_amount": str(inv.paid_amount),
                "outstanding_amount": str(inv.outstanding_amount),
                "validation_status": inv.validation_status,
                "status": inv.status,
                "is_disputed": inv.is_disputed,
                "aging_bucket": bucket,
                "days_overdue": days_over,
                "source_channel": inv.source_channel,
                "late_fee_contract_agreed": inv.late_fee_contract_agreed,
                "late_fee_annual_rate_pct": str(inv.late_fee_annual_rate_pct),
            }
        )
    return out


@router.post("", status_code=201)
def create_invoice(
    payload: InvoiceCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    if payload.invoice_type == "sales":
        if PermissionCode.SALES_INVOICES_WRITE.value not in ctx.permissions:
            raise HTTPException(status_code=403, detail="Requires sales_invoices:write")
        if not payload.customer_id:
            raise HTTPException(status_code=400, detail="customer_id required for sales invoice")
    elif payload.invoice_type == "purchase":
        if PermissionCode.PURCHASE_INVOICES_WRITE.value not in ctx.permissions:
            raise HTTPException(status_code=403, detail="Requires purchase_invoices:write")
        if not payload.supplier_id:
            raise HTTPException(status_code=400, detail="supplier_id required for purchase invoice")
    else:
        raise HTTPException(status_code=400, detail="invoice_type must be 'sales' or 'purchase'")

    dup = db.scalar(
        select(Invoice).where(
            Invoice.company_id == ctx.company.id,
            Invoice.invoice_type == payload.invoice_type,
            Invoice.invoice_number == payload.invoice_number.strip(),
            Invoice.is_deleted.is_(False),
        )
    )
    if dup:
        raise HTTPException(status_code=409, detail=f"Duplicate invoice number detected: {payload.invoice_number}")

    inv = Invoice(
        company_id=ctx.company.id,
        invoice_type=payload.invoice_type,
        invoice_number=payload.invoice_number.strip(),
        customer_id=payload.customer_id,
        supplier_id=payload.supplier_id,
        issue_date=payload.issue_date,
        due_date=payload.due_date,
        currency=payload.currency or ctx.company.currency,
        subtotal_amount=d(payload.subtotal_amount),
        tax_amount=d(payload.tax_amount),
        total_amount=d(payload.total_amount),
        paid_amount=Decimal("0.00"),
        outstanding_amount=d(payload.total_amount),
        validation_status="validated",
        validated_by_user_id=ctx.user.id,
        validated_at=datetime.now(timezone.utc),
        late_fee_clause_text=payload.late_fee_clause_text,
        late_fee_contract_agreed=payload.late_fee_contract_agreed,
        late_fee_annual_rate_pct=payload.late_fee_annual_rate_pct,
        late_fee_grace_days=payload.late_fee_grace_days,
        notes=payload.notes,
    )
    db.add(inv)
    db.flush()

    EventBus.emit(
        db,
        company_id=ctx.company.id,
        event_name="invoice.created",
        source_module="finance",
        entity_type="invoice",
        entity_id=inv.id,
        payload={"invoice_number": inv.invoice_number, "total_amount": str(inv.total_amount)},
        user_id=ctx.user.id,
    )
    EventBus.emit(
        db,
        company_id=ctx.company.id,
        event_name="invoice.validated",
        source_module="finance",
        entity_type="invoice",
        entity_id=inv.id,
        payload={"invoice_number": inv.invoice_number},
        user_id=ctx.user.id,
    )
    db.commit()
    return {"id": inv.id, "invoice_number": inv.invoice_number, "validation_status": inv.validation_status}


@router.post("/upload", status_code=201)
async def upload_and_extract_invoice(
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    if (
        PermissionCode.SALES_INVOICES_WRITE.value not in ctx.permissions
        and PermissionCode.PURCHASE_INVOICES_WRITE.value not in ctx.permissions
    ):
        raise HTTPException(status_code=403, detail="Permission denied for invoice upload")

    content = await file.read()
    file_hash = compute_file_hash(content)

    # Duplicate document hash check
    existing_doc = db.scalar(
        select(InvoiceDocument).where(
            InvoiceDocument.company_id == ctx.company.id,
            InvoiceDocument.file_hash == file_hash,
        )
    )

    extracted = extract_invoice_from_file(content, file.filename or "invoice.txt")

    safe_name = f"{ctx.company.id}_{uuid.uuid4().hex[:8]}_{file.filename or 'upload'}"
    storage_path = UPLOAD_DIR / safe_name
    storage_path.write_bytes(content)

    inv_type = extracted.get("invoice_type", "sales")
    if inv_type not in ("sales", "purchase"):
        inv_type = "sales"

    inv_num = extracted["invoice_number"]
    duplicate_invoice = db.scalar(
        select(Invoice).where(
            Invoice.company_id == ctx.company.id,
            Invoice.invoice_type == inv_type,
            Invoice.invoice_number == inv_num,
            Invoice.is_deleted.is_(False),
        )
    )
    if duplicate_invoice:
        inv_num = f"{inv_num}-DUP-{uuid.uuid4().hex[:4]}"

    # Try matching existing customer/supplier by name
    party_name = (extracted.get("party_name") or "").lower()
    matched_customer_id = None
    matched_supplier_id = None
    if inv_type == "sales":
        for c in db.scalars(select(Customer).where(Customer.company_id == ctx.company.id)).all():
            if party_name and (party_name in c.business_name.lower() or c.business_name.lower() in party_name):
                matched_customer_id = c.id
                break
    else:
        for s in db.scalars(select(Supplier).where(Supplier.company_id == ctx.company.id)).all():
            if party_name and (party_name in s.business_name.lower() or s.business_name.lower() in party_name):
                matched_supplier_id = s.id
                break

    # IMPORTANT SAFETY: Extracted invoices start as 'draft_extracted' and are NOT authoritative until validated!
    inv = Invoice(
        company_id=ctx.company.id,
        invoice_type=inv_type,
        invoice_number=inv_num,
        customer_id=matched_customer_id,
        supplier_id=matched_supplier_id,
        issue_date=date.fromisoformat(extracted["issue_date"]),
        due_date=date.fromisoformat(extracted["due_date"]),
        currency=ctx.company.currency,
        subtotal_amount=d(extracted["subtotal_amount"]),
        tax_amount=d(extracted["tax_amount"]),
        total_amount=d(extracted["total_amount"]),
        paid_amount=Decimal("0.00"),
        outstanding_amount=d(extracted["total_amount"]),
        validation_status="draft_extracted",
        late_fee_clause_text=extracted.get("late_fee_clause_text"),
        source_channel="upload",
        extraction_confidence=Decimal(str(extracted.get("confidence", 0.75))),
        notes=f"Extracted party: {extracted.get('party_name')}. Requires human validation.",
    )
    db.add(inv)
    db.flush()

    doc = InvoiceDocument(
        company_id=ctx.company.id,
        invoice_id=inv.id,
        file_name=file.filename or "upload",
        file_type=file.content_type or "application/octet-stream",
        storage_path=str(storage_path),
        file_hash=file_hash,
        extracted_payload=extracted,
        ocr_engine=extracted.get("ocr_engine", "parser"),
    )
    db.add(doc)

    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="invoice.extracted_draft",
        entity_type="invoice",
        entity_id=inv.id,
        details={
            "filename": file.filename,
            "duplicate_file_detected": bool(existing_doc),
            "duplicate_invoice_number": bool(duplicate_invoice),
        },
    )
    db.commit()

    return {
        "id": inv.id,
        "invoice_number": inv.invoice_number,
        "invoice_type": inv.invoice_type,
        "validation_status": inv.validation_status,
        "duplicate_warning": bool(existing_doc or duplicate_invoice),
        "extracted": extracted,
        "matched_customer_id": matched_customer_id,
        "matched_supplier_id": matched_supplier_id,
    }


@router.get("/{invoice_id}")
def get_invoice(
    invoice_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    inv = db.get(Invoice, invoice_id)
    if not inv or inv.company_id != ctx.company.id or inv.is_deleted:
        raise HTTPException(status_code=404, detail="Invoice not found")
    _check_invoice_view_perm(ctx, inv.invoice_type)
    bucket, days_over = compute_aging_bucket(inv)
    return {
        "id": inv.id,
        "invoice_type": inv.invoice_type,
        "invoice_number": inv.invoice_number,
        "customer_id": inv.customer_id,
        "supplier_id": inv.supplier_id,
        "issue_date": inv.issue_date.isoformat(),
        "due_date": inv.due_date.isoformat(),
        "currency": inv.currency,
        "subtotal_amount": str(inv.subtotal_amount),
        "tax_amount": str(inv.tax_amount),
        "total_amount": str(inv.total_amount),
        "paid_amount": str(inv.paid_amount),
        "outstanding_amount": str(inv.outstanding_amount),
        "validation_status": inv.validation_status,
        "status": inv.status,
        "is_disputed": inv.is_disputed,
        "aging_bucket": bucket,
        "days_overdue": days_over,
        "notes": inv.notes,
    }


@router.post("/{invoice_id}/validate")
def validate_invoice(
    invoice_id: str,
    payload: InvoiceValidateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    inv = db.get(Invoice, invoice_id)
    if not inv or inv.company_id != ctx.company.id or inv.is_deleted:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if PermissionCode.SALES_INVOICES_VALIDATE.value not in ctx.permissions and PermissionCode.PURCHASE_INVOICES_WRITE.value not in ctx.permissions:
        raise HTTPException(status_code=403, detail="Permission denied to validate invoice")

    if not payload.approve:
        inv.validation_status = "rejected"
        db.commit()
        return {"id": inv.id, "validation_status": inv.validation_status}

    for field in ("invoice_number", "customer_id", "supplier_id", "issue_date", "due_date", "subtotal_amount", "tax_amount", "total_amount"):
        val = getattr(payload, field)
        if val is not None:
            setattr(inv, field, val)

    inv.outstanding_amount = max(Decimal("0.00"), d(inv.total_amount) - d(inv.paid_amount))
    inv.validation_status = "validated"
    inv.validated_by_user_id = ctx.user.id
    inv.validated_at = datetime.now(timezone.utc)

    EventBus.emit(
        db,
        company_id=ctx.company.id,
        event_name="invoice.validated",
        source_module="finance",
        entity_type="invoice",
        entity_id=inv.id,
        payload={"invoice_number": inv.invoice_number, "total_amount": str(inv.total_amount)},
        user_id=ctx.user.id,
    )
    db.commit()
    return {"id": inv.id, "validation_status": inv.validation_status, "invoice_number": inv.invoice_number}
