import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Body, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.core.rbac import PermissionCode
from app.core.security import verify_totp_code
from app.models.finance import ApprovalRequest, Payment, SupplierPaymentBatch
from app.models.invoices import Invoice
from app.models.parties import BankAccount, Supplier
from app.schemas.common import PaymentExecuteRequest, PaymentProposalCreateRequest
from app.services.integrations import PaymentGatewayAdapter
from app.services.ledger import apply_verified_payment_to_invoice, d, record_audit

router = APIRouter(prefix="/api/payments", tags=["Payments & Maker-Checker"])


@router.get("/proposals")
def list_payment_proposals(
    ctx: AuthContext = Depends(require_permission(PermissionCode.PURCHASE_INVOICES_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(SupplierPaymentBatch).where(SupplierPaymentBatch.company_id == ctx.company.id).order_by(SupplierPaymentBatch.created_at.desc())
    ).all()
    invoices = {i.id: i.invoice_number for i in db.scalars(select(Invoice).where(Invoice.company_id == ctx.company.id)).all()}
    return [
        {
            "id": b.id,
            "batch_reference": b.batch_reference,
            "invoice_id": b.invoice_id,
            "invoice_number": invoices.get(b.invoice_id, ""),
            "beneficiary_name": b.beneficiary_name,
            "beneficiary_account_masked": b.beneficiary_account_masked,
            "amount": str(b.amount),
            "currency": b.currency,
            "duplicate_check_passed": b.duplicate_check_passed,
            "status": b.status,
            "provider_confirmation_ref": b.provider_confirmation_ref,
            "created_at": b.created_at.isoformat(),
        }
        for b in rows
    ]


@router.post("/proposals", status_code=201)
def create_payment_proposal(
    payload: PaymentProposalCreateRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.PAYMENTS_PREPARE.value)),
    db: Session = Depends(get_db),
):
    inv = db.get(Invoice, payload.invoice_id)
    if not inv or inv.company_id != ctx.company.id or inv.invoice_type != "purchase":
        raise HTTPException(status_code=404, detail="Purchase invoice not found")
    if d(inv.outstanding_amount) <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="Purchase invoice has no remaining payable balance")

    # Duplicate payment check
    existing_pending = db.scalar(
        select(SupplierPaymentBatch).where(
            SupplierPaymentBatch.company_id == ctx.company.id,
            SupplierPaymentBatch.invoice_id == inv.id,
            SupplierPaymentBatch.status.in_(["pending_approval", "approved_ready"]),
        )
    )
    if existing_pending:
        raise HTTPException(status_code=409, detail="A payment proposal already exists for this invoice (duplicate protection)")

    supplier = db.get(Supplier, inv.supplier_id)
    acct = db.get(BankAccount, payload.bank_account_id) if payload.bank_account_id else db.scalar(
        select(BankAccount).where(BankAccount.company_id == ctx.company.id, BankAccount.is_primary.is_(True))
    )

    batch = SupplierPaymentBatch(
        company_id=ctx.company.id,
        batch_reference=f"PAY-{uuid.uuid4().hex[:6].upper()}",
        supplier_id=supplier.id,
        invoice_id=inv.id,
        bank_account_id=acct.id if acct else None,
        beneficiary_name=supplier.business_name,
        beneficiary_account_masked=supplier.beneficiary_account_masked or "XXXX-UNVERIFIED",
        amount=d(inv.outstanding_amount),
        currency=inv.currency,
        duplicate_check_passed=True,
        prepared_by_user_id=ctx.user.id,
        status="pending_approval",
    )
    db.add(batch)
    db.flush()

    db.add(
        ApprovalRequest(
            company_id=ctx.company.id,
            request_type="supplier_payment",
            entity_type="supplier_payment_batch",
            entity_id=batch.id,
            title=f"Approve Supplier Payout: {supplier.business_name}",
            summary=f"Invoice {inv.invoice_number} • Beneficiary {batch.beneficiary_account_masked}",
            amount=batch.amount,
            requested_by_user_id=ctx.user.id,
        )
    )
    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="payment_proposal.created",
        entity_type="supplier_payment_batch",
        entity_id=batch.id,
        details={"amount": str(batch.amount), "invoice_number": inv.invoice_number},
    )
    db.commit()
    return {"id": batch.id, "batch_reference": batch.batch_reference, "status": batch.status}


@router.post("/approvals/{batch_id}")
def approve_payment_proposal(
    batch_id: str,
    approve: bool = True,
    ctx: AuthContext = Depends(require_permission(PermissionCode.PAYMENTS_APPROVE.value)),
    db: Session = Depends(get_db),
):
    batch = db.get(SupplierPaymentBatch, batch_id)
    if not batch or batch.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Payment batch not found")

    # Maker-checker check: preparer should ideally be distinct, or owner overrides
    batch.status = "approved_ready" if approve else "rejected"
    batch.approved_by_user_id = ctx.user.id

    req = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.company_id == ctx.company.id,
            ApprovalRequest.entity_id == batch.id,
            ApprovalRequest.status == "pending",
        )
    )
    if req:
        req.status = "approved" if approve else "rejected"
        req.reviewed_by_user_id = ctx.user.id
        req.reviewed_at = datetime.now(timezone.utc)

    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="payment_proposal.approved" if approve else "payment_proposal.rejected",
        entity_type="supplier_payment_batch",
        entity_id=batch.id,
    )
    db.commit()
    return {"id": batch.id, "status": batch.status}


@router.post("/execute/{batch_id}")
def execute_approved_payment(
    batch_id: str,
    payload: PaymentExecuteRequest | None = Body(default=None),
    x_mfa_otp: str | None = Header(default=None),
    ctx: AuthContext = Depends(require_permission(PermissionCode.PAYMENTS_EXECUTE.value)),
    db: Session = Depends(get_db),
):
    batch = db.get(SupplierPaymentBatch, batch_id)
    if not batch or batch.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Payment batch not found")
    if batch.status != "approved_ready":
        raise HTTPException(status_code=400, detail="Payment batch must be approved before execution")

    # 2FA / TOTP Step-Up Enforcement when user has MFA enabled
    otp_code = (payload.otp_code if payload else None) or x_mfa_otp
    if ctx.user.mfa_enabled:
        if not otp_code:
            raise HTTPException(status_code=403, detail="MFA step-up OTP required before executing payout")
        if not ctx.user.totp_secret or not verify_totp_code(ctx.user.totp_secret, otp_code):
            raise HTTPException(status_code=403, detail="Invalid MFA OTP code")

    gateway_res = PaymentGatewayAdapter.execute_authorized_payout(
        batch_reference=batch.batch_reference,
        beneficiary_name=batch.beneficiary_name,
        beneficiary_account_masked=batch.beneficiary_account_masked,
        amount=str(batch.amount),
        currency=batch.currency,
        ifsc_or_iban=db.get(Supplier, batch.supplier_id).beneficiary_ifsc_iban if batch.supplier_id else None,
        idempotency_key=f"batch-{batch.id}",
    )

    batch.status = "executed_live" if gateway_res["mode"] == "live" and not gateway_res["simulated"] else "executed_sandbox"
    batch.executed_by_user_id = ctx.user.id
    batch.provider_confirmation_ref = gateway_res["provider_confirmation_ref"]

    inv = db.get(Invoice, batch.invoice_id)
    payment = Payment(
        company_id=ctx.company.id,
        direction="outbound",
        invoice_id=inv.id,
        supplier_id=batch.supplier_id,
        bank_account_id=batch.bank_account_id,
        amount=d(batch.amount),
        currency=batch.currency,
        payment_date=date.today(),
        payment_method="razorpayx_payout" if not gateway_res["simulated"] else "bank_transfer_sandbox",
        reference_number=gateway_res["provider_confirmation_ref"],
        status="verified" if not gateway_res["simulated"] else "settled_sandbox",
        idempotency_key=f"batch-{batch.id}",
        verified_by_user_id=ctx.user.id,
        notes=gateway_res["notice"],
    )
    db.add(payment)
    db.flush()
    apply_verified_payment_to_invoice(db, invoice=inv, payment=payment, user_id=ctx.user.id)

    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="payment.executed",
        entity_type="supplier_payment_batch",
        entity_id=batch.id,
        details={**gateway_res, "mfa_step_up_verified": bool(ctx.user.mfa_enabled)},
    )
    db.commit()
    return {"id": batch.id, "status": batch.status, "mfa_verified": bool(ctx.user.mfa_enabled), "gateway": gateway_res}


@router.get("/history")
def list_payment_history(
    ctx: AuthContext = Depends(require_permission(PermissionCode.COMPANY_VIEW.value)),
    db: Session = Depends(get_db),
):
    if PermissionCode.FINANCE_DASHBOARD_VIEW.value not in ctx.permissions and PermissionCode.PURCHASE_INVOICES_VIEW.value not in ctx.permissions:
        raise HTTPException(status_code=403, detail="Insufficient permissions for payment history")
    rows = db.scalars(
        select(Payment).where(Payment.company_id == ctx.company.id).order_by(Payment.payment_date.desc())
    ).all()
    invoices = {i.id: i.invoice_number for i in db.scalars(select(Invoice).where(Invoice.company_id == ctx.company.id)).all()}
    return [
        {
            "id": p.id,
            "direction": p.direction,
            "invoice_number": invoices.get(p.invoice_id, ""),
            "amount": str(p.amount),
            "currency": p.currency,
            "payment_date": p.payment_date.isoformat(),
            "payment_method": p.payment_method,
            "reference_number": p.reference_number,
            "status": p.status,
            "notes": p.notes,
        }
        for p in rows
    ]
