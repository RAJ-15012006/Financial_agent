import csv
import io
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.core.rbac import PermissionCode
from app.models.finance import BankTransaction, Payment, Reconciliation
from app.models.invoices import Invoice
from app.models.parties import BankAccount, Customer, Supplier
from app.schemas.common import BankTransactionImportRow, ReconcileConfirmRequest
from app.services.event_bus import EventBus
from app.services.ledger import apply_verified_payment_to_invoice, d, record_audit

router = APIRouter(prefix="/api/banking", tags=["Banking & Reconciliation"])


@router.get("/accounts")
def list_bank_accounts(
    ctx: AuthContext = Depends(require_permission(PermissionCode.BANKING_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(BankAccount).where(BankAccount.company_id == ctx.company.id)).all()
    return [
        {
            "id": a.id,
            "account_name": a.account_name,
            "bank_name": a.bank_name,
            "account_number_masked": a.account_number_masked,
            "ifsc_or_iban": a.ifsc_or_iban,
            "currency": a.currency,
            "verified_balance": str(a.verified_balance),
            "is_primary": a.is_primary,
            "connection_mode": a.connection_mode,
        }
        for a in rows
    ]


@router.get("/transactions")
def list_bank_transactions(
    ctx: AuthContext = Depends(require_permission(PermissionCode.BANKING_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(BankTransaction).where(BankTransaction.company_id == ctx.company.id).order_by(BankTransaction.tx_date.desc())
    ).all()
    invoices = {i.id: i for i in db.scalars(select(Invoice).where(Invoice.company_id == ctx.company.id)).all()}
    return [
        {
            "id": t.id,
            "bank_account_id": t.bank_account_id,
            "external_tx_id": t.external_tx_id,
            "tx_date": t.tx_date.isoformat(),
            "direction": t.direction,
            "amount": str(t.amount),
            "currency": t.currency,
            "counterparty_name": t.counterparty_name,
            "description": t.description,
            "reference": t.reference,
            "reconciliation_status": t.reconciliation_status,
            "suggested_invoice_id": t.suggested_invoice_id,
            "suggested_invoice_number": invoices[t.suggested_invoice_id].invoice_number if t.suggested_invoice_id in invoices else None,
            "confidence_score": t.confidence_score,
        }
        for t in rows
    ]


@router.post("/transactions", status_code=201)
def import_bank_transactions(
    rows: list[BankTransactionImportRow],
    ctx: AuthContext = Depends(require_permission(PermissionCode.BANKING_RECONCILE.value)),
    db: Session = Depends(get_db),
):
    acct = db.scalar(select(BankAccount).where(BankAccount.company_id == ctx.company.id, BankAccount.is_primary.is_(True)))
    if not acct:
        acct = db.scalar(select(BankAccount).where(BankAccount.company_id == ctx.company.id))
    if not acct:
        raise HTTPException(status_code=400, detail="No bank account configured")

    open_invs = db.scalars(
        select(Invoice).where(
            Invoice.company_id == ctx.company.id,
            Invoice.validation_status == "validated",
            Invoice.status.in_(["open", "partially_paid", "disputed"]),
            Invoice.is_deleted.is_(False),
        )
    ).all()
    customers = {c.id: c.business_name.lower() for c in db.scalars(select(Customer).where(Customer.company_id == ctx.company.id)).all()}
    suppliers = {s.id: s.business_name.lower() for s in db.scalars(select(Supplier).where(Supplier.company_id == ctx.company.id)).all()}

    imported = 0
    duplicates = 0
    for item in rows:
        existing = db.scalar(
            select(BankTransaction).where(
                BankTransaction.company_id == ctx.company.id,
                BankTransaction.external_tx_id == item.external_tx_id,
            )
        )
        if existing:
            duplicates += 1
            continue

        # AI Smart Matching: match direction + outstanding amount + invoice ref or counterparty name
        target_type = "sales" if item.direction == "credit" else "purchase"
        best_inv = None
        best_score = 0
        for inv in open_invs:
            if inv.invoice_type != target_type:
                continue
            score = 0
            if d(inv.outstanding_amount) == d(item.amount):
                score += 55
            elif d(item.amount) <= d(inv.outstanding_amount):
                score += 20
            if inv.invoice_number.lower() in (item.description + " " + (item.reference or "")).lower():
                score += 35
            party = customers.get(inv.customer_id, "") if target_type == "sales" else suppliers.get(inv.supplier_id, "")
            if party and (party in item.counterparty_name.lower() or item.counterparty_name.lower() in party):
                score += 25
            if score > best_score:
                best_score = score
                best_inv = inv

        tx = BankTransaction(
            company_id=ctx.company.id,
            bank_account_id=acct.id,
            external_tx_id=item.external_tx_id,
            tx_date=item.tx_date,
            direction=item.direction,
            amount=d(item.amount),
            currency=ctx.company.currency,
            counterparty_name=item.counterparty_name,
            description=item.description,
            reference=item.reference,
            reconciliation_status="suggested" if best_inv and best_score >= 50 else "unmatched",
            suggested_invoice_id=best_inv.id if best_inv and best_score >= 50 else None,
            confidence_score=min(100, best_score),
        )
        db.add(tx)
        imported += 1

    db.commit()
    return {"imported": imported, "duplicates_skipped": duplicates}


@router.post("/transactions/upload-csv", status_code=201)
async def upload_bank_csv(
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(require_permission(PermissionCode.BANKING_RECONCILE.value)),
    db: Session = Depends(get_db),
):
    content = await file.read()
    decoded = content.decode("utf-8", errors="ignore")
    reader = csv.DictReader(io.StringIO(decoded))
    parsed_rows = []
    for idx, r in enumerate(reader):
        norm = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
        amt_raw = norm.get("amount") or norm.get("credit") or norm.get("debit") or "0"
        direction = (norm.get("direction") or ("credit" if norm.get("credit") else "debit")).lower()
        if direction not in ("credit", "debit"):
            direction = "credit"
        parsed_rows.append(
            BankTransactionImportRow(
                external_tx_id=norm.get("external_tx_id") or norm.get("tx_id") or norm.get("utr") or f"CSV-{uuid.uuid4().hex[:8]}-{idx}",
                tx_date=date.fromisoformat(norm.get("tx_date") or norm.get("date") or date.today().isoformat()),
                direction=direction,
                amount=Decimal(amt_raw.replace(",", "")),
                counterparty_name=norm.get("counterparty_name") or norm.get("counterparty") or norm.get("party") or "Bank Counterparty",
                description=norm.get("description") or norm.get("narration") or "CSV Bank Statement Entry",
                reference=norm.get("reference") or norm.get("utr"),
            )
        )
    return import_bank_transactions(parsed_rows, ctx=ctx, db=db)


@router.post("/reconciliation")
def confirm_reconciliation(
    payload: ReconcileConfirmRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.BANKING_RECONCILE.value)),
    db: Session = Depends(get_db),
):
    """
    Human confirmation step: reconciles a bank transaction against an invoice,
    posts immutable ledger entries, updates bank cash balance & invoice balance,
    and emits payment.reconciled so BOTH Module 1 (AI Recovery) and Module 2 (AI Finance) update atomically.
    """
    tx = db.get(BankTransaction, payload.bank_transaction_id)
    if not tx or tx.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Bank transaction not found")
    if tx.reconciliation_status == "reconciled":
        raise HTTPException(status_code=409, detail="Bank transaction is already reconciled")

    inv = db.get(Invoice, payload.invoice_id)
    if not inv or inv.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Invoice not found")

    if tx.direction == "credit" and inv.invoice_type != "sales":
        raise HTTPException(status_code=400, detail="Credit bank transaction must match a sales invoice")
    if tx.direction == "debit" and inv.invoice_type != "purchase":
        raise HTTPException(status_code=400, detail="Debit bank transaction must match a purchase invoice")

    payment = Payment(
        company_id=ctx.company.id,
        direction="inbound" if tx.direction == "credit" else "outbound",
        invoice_id=inv.id,
        customer_id=inv.customer_id,
        supplier_id=inv.supplier_id,
        bank_account_id=tx.bank_account_id,
        amount=d(tx.amount),
        currency=tx.currency,
        payment_date=tx.tx_date,
        payment_method="bank_transfer",
        reference_number=tx.reference or tx.external_tx_id,
        status="verified",
        idempotency_key=f"recon-{tx.id}",
        verified_by_user_id=ctx.user.id,
        notes=payload.notes or f"Reconciled from bank tx {tx.external_tx_id}",
    )
    db.add(payment)
    db.flush()

    resulting_status = apply_verified_payment_to_invoice(db, invoice=inv, payment=payment, user_id=ctx.user.id)

    rec = Reconciliation(
        company_id=ctx.company.id,
        bank_transaction_id=tx.id,
        invoice_id=inv.id,
        payment_id=payment.id,
        matched_amount=d(tx.amount),
        status="confirmed",
        confirmed_by_user_id=ctx.user.id,
        notes=payload.notes,
    )
    db.add(rec)
    db.flush()

    tx.reconciliation_status = "reconciled"
    tx.suggested_invoice_id = inv.id
    tx.confidence_score = 100

    EventBus.emit(
        db,
        company_id=ctx.company.id,
        event_name="payment.reconciled",
        source_module="finance",
        entity_type="invoice",
        entity_id=inv.id,
        payload={
            "invoice_number": inv.invoice_number,
            "amount": str(tx.amount),
            "resulting_status": resulting_status,
            "bank_tx_id": tx.external_tx_id,
        },
        user_id=ctx.user.id,
    )
    if resulting_status == "paid":
        EventBus.emit(
            db,
            company_id=ctx.company.id,
            event_name="invoice.fully_paid",
            source_module="recovery",
            entity_type="invoice",
            entity_id=inv.id,
            payload={"invoice_number": inv.invoice_number, "amount": str(tx.amount)},
            user_id=ctx.user.id,
        )
    else:
        EventBus.emit(
            db,
            company_id=ctx.company.id,
            event_name="invoice.partially_paid",
            source_module="recovery",
            entity_type="invoice",
            entity_id=inv.id,
            payload={"invoice_number": inv.invoice_number, "amount": str(tx.amount)},
            user_id=ctx.user.id,
        )

    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="reconciliation.confirmed",
        entity_type="reconciliation",
        entity_id=rec.id,
        details={"invoice_number": inv.invoice_number, "amount": str(tx.amount)},
    )
    db.commit()

    return {
        "reconciliation_id": rec.id,
        "invoice_id": inv.id,
        "invoice_status": inv.status,
        "outstanding_amount": str(inv.outstanding_amount),
        "payment_id": payment.id,
    }
