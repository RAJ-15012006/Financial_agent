from datetime import date
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.ai import DomainEvent
from app.models.invoices import Invoice
from app.models.recovery import RecoveryCase, ReminderLog
from app.services.ledger import compute_aging_bucket, create_notification, post_ledger_entry, record_audit, d


class EventBus:
    """
    Central Event-Driven Financial Sync connecting Module 1 (AI Recovery)
    and Module 2 (AI Financial Operations) over the shared database.
    """

    @staticmethod
    def emit(
        db: Session,
        *,
        company_id: str,
        event_name: str,
        source_module: str,
        entity_type: str,
        entity_id: str,
        payload: dict | None = None,
        user_id: str | None = None,
    ) -> DomainEvent:
        payload = payload or {}
        event = DomainEvent(
            company_id=company_id,
            event_name=event_name,
            source_module=source_module,
            entity_type=entity_type,
            entity_id=entity_id,
            payload_json=payload,
            processed=True,
        )
        db.add(event)

        # React synchronously inside the same transaction so both modules stay consistent
        if event_name == "invoice.validated":
            EventBus._on_invoice_validated(db, company_id=company_id, invoice_id=entity_id, user_id=user_id)
        elif event_name == "invoice.overdue":
            EventBus._on_invoice_overdue(db, company_id=company_id, invoice_id=entity_id, payload=payload)
        elif event_name == "invoice.disputed":
            EventBus._on_invoice_disputed(db, company_id=company_id, invoice_id=entity_id, payload=payload)
        elif event_name in ("payment.reconciled", "invoice.fully_paid", "invoice.partially_paid"):
            EventBus._on_payment_synced(db, company_id=company_id, event_name=event_name, invoice_id=entity_id, payload=payload)
        elif event_name == "cashflow.risk_detected":
            create_notification(
                db,
                company_id=company_id,
                module="finance",
                severity="warning",
                title="Cash Flow Risk Detected",
                message=payload.get("summary", "Projected cash balance falls below threshold."),
                entity_type="cashflow",
                entity_id=entity_id,
            )

        record_audit(
            db,
            company_id=company_id,
            action=f"event.{event_name}",
            entity_type=entity_type,
            entity_id=entity_id,
            user_id=user_id,
            actor_type="system",
            details={"source_module": source_module, **payload},
        )
        return event

    @staticmethod
    def _on_invoice_validated(db: Session, *, company_id: str, invoice_id: str, user_id: str | None):
        inv = db.get(Invoice, invoice_id)
        if not inv or inv.company_id != company_id:
            return

        # 1) Post authoritative ledger recognition entry in Finance Operations
        if inv.invoice_type == "sales":
            post_ledger_entry(
                db,
                company_id=company_id,
                entry_date=inv.issue_date,
                account_code="ACCOUNTS_RECEIVABLE",
                entry_type="debit",
                amount=inv.total_amount,
                currency=inv.currency,
                reference_type="invoice",
                reference_id=inv.id,
                description=f"Sales invoice {inv.invoice_number} recognized",
                user_id=user_id,
            )
            post_ledger_entry(
                db,
                company_id=company_id,
                entry_date=inv.issue_date,
                account_code="REVENUE",
                entry_type="credit",
                amount=inv.subtotal_amount,
                currency=inv.currency,
                reference_type="invoice",
                reference_id=inv.id,
                description=f"Revenue recognized for {inv.invoice_number}",
                user_id=user_id,
            )
            if d(inv.tax_amount) > Decimal("0.00"):
                post_ledger_entry(
                    db,
                    company_id=company_id,
                    entry_date=inv.issue_date,
                    account_code="TAX_LIABILITY",
                    entry_type="credit",
                    amount=inv.tax_amount,
                    currency=inv.currency,
                    reference_type="invoice",
                    reference_id=inv.id,
                    description=f"Output tax for {inv.invoice_number}",
                    user_id=user_id,
                )

            # 2) Ensure RecoveryCase exists in Module 1 (AI Recovery)
            if inv.customer_id:
                existing_case = db.scalar(
                    select(RecoveryCase).where(
                        RecoveryCase.company_id == company_id,
                        RecoveryCase.invoice_id == inv.id,
                    )
                )
                bucket, days_over = compute_aging_bucket(inv)
                if not existing_case:
                    case = RecoveryCase(
                        company_id=company_id,
                        invoice_id=inv.id,
                        customer_id=inv.customer_id,
                        aging_bucket=bucket,
                        days_overdue=days_over,
                        recovery_status="active_followup" if days_over > 0 else "monitoring",
                    )
                    db.add(case)
                else:
                    existing_case.aging_bucket = bucket
                    existing_case.days_overdue = days_over
        else:
            # Purchase invoice -> Accounts Payable recognition
            post_ledger_entry(
                db,
                company_id=company_id,
                entry_date=inv.issue_date,
                account_code="EXPENSE",
                entry_type="debit",
                amount=inv.subtotal_amount,
                currency=inv.currency,
                reference_type="invoice",
                reference_id=inv.id,
                description=f"Purchase bill {inv.invoice_number} recognized",
                user_id=user_id,
            )
            post_ledger_entry(
                db,
                company_id=company_id,
                entry_date=inv.issue_date,
                account_code="ACCOUNTS_PAYABLE",
                entry_type="credit",
                amount=inv.total_amount,
                currency=inv.currency,
                reference_type="invoice",
                reference_id=inv.id,
                description=f"AP recorded for {inv.invoice_number}",
                user_id=user_id,
            )

    @staticmethod
    def _on_invoice_overdue(db: Session, *, company_id: str, invoice_id: str, payload: dict):
        create_notification(
            db,
            company_id=company_id,
            module="recovery",
            severity="warning",
            title=f"Invoice {payload.get('invoice_number', '')} Overdue",
            message=f"Overdue by {payload.get('days_overdue', 0)} days. Recovery workflow activated.",
            entity_type="invoice",
            entity_id=invoice_id,
        )

    @staticmethod
    def _on_invoice_disputed(db: Session, *, company_id: str, invoice_id: str, payload: dict):
        case = db.scalar(
            select(RecoveryCase).where(
                RecoveryCase.company_id == company_id,
                RecoveryCase.invoice_id == invoice_id,
            )
        )
        if case:
            case.aging_bucket = "disputed"
            case.recovery_status = "disputed_paused"
            case.automation_paused = True
            case.pause_reason = payload.get("reason", "Customer disputed invoice")

        # Cancel any unsent pending reminders for safety
        pending = db.scalars(
            select(ReminderLog).where(
                ReminderLog.company_id == company_id,
                ReminderLog.invoice_id == invoice_id,
                ReminderLog.approval_status == "pending_approval",
            )
        ).all()
        for rem in pending:
            rem.approval_status = "blocked_disputed"

        create_notification(
            db,
            company_id=company_id,
            module="recovery",
            severity="critical",
            title=f"Dispute Raised: {payload.get('invoice_number', invoice_id)}",
            message="Automated collection reminders paused pending human review.",
            entity_type="invoice",
            entity_id=invoice_id,
        )

    @staticmethod
    def _on_payment_synced(db: Session, *, company_id: str, event_name: str, invoice_id: str, payload: dict):
        create_notification(
            db,
            company_id=company_id,
            module="finance",
            severity="success",
            title=f"Payment Reconciled ({payload.get('invoice_number', '')})",
            message=f"Verified receipt of {payload.get('amount', '0.00')} synced across AI Recovery & AI Finance.",
            entity_type="invoice",
            entity_id=invoice_id,
        )
