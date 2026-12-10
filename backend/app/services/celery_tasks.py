from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.invoices import Invoice
from app.models.recovery import RecoveryCase
from app.services.event_bus import EventBus
from app.services.ledger import compute_aging_bucket


def run_due_date_monitoring_sweep(db: Session, company_id: str | None = None) -> dict:
    """
    Scheduled due-date monitoring task (runnable via Celery beat or on-demand trigger).
    Updates aging buckets across all validated sales invoices and emits overdue events once per transition.
    """
    stmt = select(Invoice).where(
        Invoice.invoice_type == "sales",
        Invoice.validation_status == "validated",
        Invoice.is_deleted.is_(False),
    )
    if company_id:
        stmt = stmt.where(Invoice.company_id == company_id)

    invoices = db.scalars(stmt).all()
    updated = 0
    newly_overdue = 0

    for inv in invoices:
        if not inv.customer_id:
            continue
        bucket, days_over = compute_aging_bucket(inv, ref_date=date.today())
        case = db.scalar(
            select(RecoveryCase).where(
                RecoveryCase.company_id == inv.company_id,
                RecoveryCase.invoice_id == inv.id,
            )
        )
        if not case:
            case = RecoveryCase(
                company_id=inv.company_id,
                invoice_id=inv.id,
                customer_id=inv.customer_id,
                aging_bucket=bucket,
                days_overdue=days_over,
                recovery_status="active_followup" if days_over > 0 else "monitoring",
            )
            db.add(case)
            updated += 1
            continue

        was_overdue = case.days_overdue > 0
        if case.aging_bucket != bucket or case.days_overdue != days_over:
            case.aging_bucket = bucket
            case.days_overdue = days_over
            if not inv.is_disputed and inv.status != "paid" and days_over > 0 and case.recovery_status == "monitoring":
                case.recovery_status = "active_followup"
            updated += 1

        if days_over > 0 and not was_overdue and not inv.is_disputed:
            newly_overdue += 1
            EventBus.emit(
                db,
                company_id=inv.company_id,
                event_name="invoice.overdue",
                source_module="recovery",
                entity_type="invoice",
                entity_id=inv.id,
                payload={"invoice_number": inv.invoice_number, "days_overdue": days_over},
            )

    db.commit()
    return {"checked": len(invoices), "updated": updated, "newly_overdue": newly_overdue}
