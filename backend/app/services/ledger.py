from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models.finance import BankTransaction, Expense, LedgerEntry, Payment
from app.models.identity import AuditLog, Notification
from app.models.invoices import Invoice
from app.models.parties import BankAccount
from app.models.recovery import RecoveryCase


TWO_PLACES = Decimal("0.01")


def d(value: Decimal | int | float | str | None) -> Decimal:
    if value is None:
        return Decimal("0.00")
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def compute_aging_bucket(invoice: Invoice, ref_date: date | None = None) -> tuple[str, int]:
    """Deterministic aging classification matching Module 1 Feature B."""
    today = ref_date or date.today()
    if invoice.status == "paid" or d(invoice.outstanding_amount) <= Decimal("0.00"):
        return ("fully_paid", 0)
    if invoice.is_disputed or invoice.status == "disputed":
        days_over = max(0, (today - invoice.due_date).days)
        return ("disputed", days_over)

    delta_days = (today - invoice.due_date).days
    if d(invoice.paid_amount) > Decimal("0.00") and delta_days <= 0:
        return ("partially_paid", 0)
    if delta_days > 60:
        return ("overdue_60_plus", delta_days)
    if delta_days >= 31:
        return ("overdue_31_60", delta_days)
    if delta_days >= 16:
        return ("overdue_16_30", delta_days)
    if delta_days >= 1:
        return ("overdue_1_15", delta_days)
    if delta_days == 0:
        return ("due_today", 0)
    if delta_days >= -7:
        return ("due_7d", 0)
    return ("upcoming", 0)


def post_ledger_entry(
    db: Session,
    *,
    company_id: str,
    entry_date: date,
    account_code: str,
    entry_type: str,
    amount: Decimal,
    currency: str,
    reference_type: str,
    reference_id: str,
    description: str,
    user_id: str | None = None,
) -> LedgerEntry:
    entry = LedgerEntry(
        company_id=company_id,
        entry_date=entry_date,
        account_code=account_code,
        entry_type=entry_type,
        amount=d(amount),
        currency=currency,
        reference_type=reference_type,
        reference_id=reference_id,
        description=description[:255],
        created_by_user_id=user_id,
    )
    db.add(entry)
    return entry


def record_audit(
    db: Session,
    *,
    company_id: str,
    action: str,
    entity_type: str,
    entity_id: str,
    user_id: str | None = None,
    actor_type: str = "user",
    details: dict | None = None,
) -> AuditLog:
    log = AuditLog(
        company_id=company_id,
        user_id=user_id,
        actor_type=actor_type,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details_json=details or {},
    )
    db.add(log)
    return log


def create_notification(
    db: Session,
    *,
    company_id: str,
    module: str,
    severity: str,
    title: str,
    message: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    user_id: str | None = None,
) -> Notification:
    notif = Notification(
        company_id=company_id,
        user_id=user_id,
        module=module,
        severity=severity,
        title=title,
        message=message,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    db.add(notif)
    return notif


def apply_verified_payment_to_invoice(
    db: Session,
    *,
    invoice: Invoice,
    payment: Payment,
    user_id: str | None = None,
) -> str:
    """
    Updates authoritative invoice paid/outstanding amounts and posts double-entry ledger records.
    Returns resulting invoice lifecycle status: 'partially_paid' or 'paid'.
    """
    amt = d(payment.amount)
    invoice.paid_amount = d(invoice.paid_amount) + amt
    remaining = max(Decimal("0.00"), d(invoice.total_amount) - d(invoice.paid_amount))
    invoice.outstanding_amount = remaining

    if remaining <= Decimal("0.00"):
        invoice.status = "paid"
    else:
        invoice.status = "partially_paid"

    if invoice.invoice_type == "sales":
        post_ledger_entry(
            db,
            company_id=invoice.company_id,
            entry_date=payment.payment_date,
            account_code="CASH_BANK",
            entry_type="debit",
            amount=amt,
            currency=invoice.currency,
            reference_type="payment",
            reference_id=payment.id,
            description=f"Customer receipt for {invoice.invoice_number}",
            user_id=user_id,
        )
        post_ledger_entry(
            db,
            company_id=invoice.company_id,
            entry_date=payment.payment_date,
            account_code="ACCOUNTS_RECEIVABLE",
            entry_type="credit",
            amount=amt,
            currency=invoice.currency,
            reference_type="payment",
            reference_id=payment.id,
            description=f"AR settled for {invoice.invoice_number}",
            user_id=user_id,
        )
    else:
        post_ledger_entry(
            db,
            company_id=invoice.company_id,
            entry_date=payment.payment_date,
            account_code="ACCOUNTS_PAYABLE",
            entry_type="debit",
            amount=amt,
            currency=invoice.currency,
            reference_type="payment",
            reference_id=payment.id,
            description=f"Supplier payment for {invoice.invoice_number}",
            user_id=user_id,
        )
        post_ledger_entry(
            db,
            company_id=invoice.company_id,
            entry_date=payment.payment_date,
            account_code="CASH_BANK",
            entry_type="credit",
            amount=amt,
            currency=invoice.currency,
            reference_type="payment",
            reference_id=payment.id,
            description=f"Cash outflow for {invoice.invoice_number}",
            user_id=user_id,
        )

    if payment.bank_account_id:
        acct = db.get(BankAccount, payment.bank_account_id)
        if acct and acct.company_id == invoice.company_id:
            if payment.direction == "inbound":
                acct.verified_balance = d(acct.verified_balance) + amt
            else:
                acct.verified_balance = d(acct.verified_balance) - amt

    # Sync recovery case if sales invoice
    if invoice.invoice_type == "sales":
        case = db.scalar(
            select(RecoveryCase).where(
                RecoveryCase.company_id == invoice.company_id,
                RecoveryCase.invoice_id == invoice.id,
            )
        )
        if case:
            bucket, days_over = compute_aging_bucket(invoice)
            case.aging_bucket = bucket
            case.days_overdue = days_over
            if invoice.status == "paid":
                case.recovery_status = "recovered"
                case.automation_paused = True
                case.pause_reason = "Invoice fully paid"
            else:
                case.recovery_status = "active_followup"

    return invoice.status


def compute_company_financial_snapshot(db: Session, company_id: str) -> dict:
    """Computes live authoritative balances strictly from verified records."""
    cash_total = db.scalar(
        select(func.coalesce(func.sum(BankAccount.verified_balance), 0)).where(
            BankAccount.company_id == company_id
        )
    )

    sales_invoices = db.scalars(
        select(Invoice).where(
            Invoice.company_id == company_id,
            Invoice.invoice_type == "sales",
            Invoice.validation_status == "validated",
            Invoice.is_deleted.is_(False),
            Invoice.status != "cancelled",
        )
    ).all()

    purchase_invoices = db.scalars(
        select(Invoice).where(
            Invoice.company_id == company_id,
            Invoice.invoice_type == "purchase",
            Invoice.validation_status == "validated",
            Invoice.is_deleted.is_(False),
            Invoice.status != "cancelled",
        )
    ).all()

    today = date.today()
    total_invoiced_ar = sum((d(inv.total_amount) for inv in sales_invoices), Decimal("0.00"))
    total_received_ar = sum((d(inv.paid_amount) for inv in sales_invoices), Decimal("0.00"))
    total_ar = sum((d(inv.outstanding_amount) for inv in sales_invoices), Decimal("0.00"))
    overdue_ar = sum(
        (
            d(inv.outstanding_amount)
            for inv in sales_invoices
            if d(inv.outstanding_amount) > Decimal("0.00") and inv.due_date < today and not inv.is_disputed
        ),
        Decimal("0.00"),
    )
    overdue_count = sum(
        1
        for inv in sales_invoices
        if d(inv.outstanding_amount) > Decimal("0.00") and inv.due_date < today
    )

    total_ap = sum((d(inv.outstanding_amount) for inv in purchase_invoices), Decimal("0.00"))
    upcoming_ap_7d = sum(
        (
            d(inv.outstanding_amount)
            for inv in purchase_invoices
            if d(inv.outstanding_amount) > Decimal("0.00")
            and (inv.due_date - today).days <= 7
        ),
        Decimal("0.00"),
    )

    expenses_total = db.scalar(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(Expense.company_id == company_id)
    )

    unmatched_bank_tx = db.scalar(
        select(func.count(BankTransaction.id)).where(
            BankTransaction.company_id == company_id,
            BankTransaction.reconciliation_status.in_(["unmatched", "suggested"]),
        )
    ) or 0

    recovery_rate = (
        float((total_received_ar / total_invoiced_ar * Decimal("100")).quantize(Decimal("0.1")))
        if total_invoiced_ar > Decimal("0.00")
        else 100.0
    )

    return {
        "cash_balance": str(d(cash_total)),
        "total_invoiced_ar": str(d(total_invoiced_ar)),
        "total_received_ar": str(d(total_received_ar)),
        "accounts_receivable": str(d(total_ar)),
        "overdue_receivables": str(d(overdue_ar)),
        "overdue_invoices_count": overdue_count,
        "accounts_payable": str(d(total_ap)),
        "upcoming_ap_7d": str(d(upcoming_ap_7d)),
        "total_expenses": str(d(expenses_total)),
        "recovery_rate_pct": recovery_rate,
        "unreconciled_transactions": unmatched_bank_tx,
        "as_of": datetime.now(timezone.utc).isoformat(),
    }
