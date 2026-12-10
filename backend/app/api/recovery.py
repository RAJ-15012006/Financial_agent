from datetime import date, datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.core.rbac import PermissionCode
from app.models.finance import ApprovalRequest
from app.models.invoices import Invoice
from app.models.parties import Customer
from app.models.recovery import Dispute, PaymentCommitment, RecoveryCase, ReminderLog, ReminderSchedule
from app.schemas.common import (
    CommitmentCreateRequest,
    CommitmentReviewRequest,
    DisputeCreateRequest,
    DisputeResolveRequest,
    ReminderDraftRequest,
    ReminderScheduleCreate,
)
from app.services.celery_tasks import run_due_date_monitoring_sweep
from app.services.event_bus import EventBus
from app.services.integrations import CommunicationAdapter
from app.services.late_fee import calculate_late_payment_charges
from app.services.ledger import compute_aging_bucket, d, record_audit
from app.services.orchestrator import CentralFinanceOrchestrator

router = APIRouter(prefix="/api/recovery", tags=["Module 1: AI MSME Money Recovery"])


@router.get("/dashboard")
def recovery_dashboard(
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_VIEW.value)),
    db: Session = Depends(get_db),
):
    sales = db.scalars(
        select(Invoice).where(
            Invoice.company_id == ctx.company.id,
            Invoice.invoice_type == "sales",
            Invoice.validation_status == "validated",
            Invoice.is_deleted.is_(False),
        )
    ).all()
    customers = {c.id: c for c in db.scalars(select(Customer).where(Customer.company_id == ctx.company.id)).all()}

    aging_totals = {
        "upcoming": Decimal("0.00"),
        "due_today": Decimal("0.00"),
        "due_7d": Decimal("0.00"),
        "overdue_1_15": Decimal("0.00"),
        "overdue_16_30": Decimal("0.00"),
        "overdue_31_60": Decimal("0.00"),
        "overdue_60_plus": Decimal("0.00"),
        "partially_paid": Decimal("0.00"),
        "fully_paid": Decimal("0.00"),
        "disputed": Decimal("0.00"),
    }
    aging_counts = {k: 0 for k in aging_totals}
    overdue_invoices = []
    customer_overdue: dict[str, Decimal] = {}

    total_invoiced = Decimal("0.00")
    total_recovered = Decimal("0.00")
    total_outstanding = Decimal("0.00")

    for inv in sales:
        total_invoiced += d(inv.total_amount)
        total_recovered += d(inv.paid_amount)
        out = d(inv.outstanding_amount)
        total_outstanding += out
        bucket, days_over = compute_aging_bucket(inv)
        aging_counts[bucket] = aging_counts.get(bucket, 0) + 1
        aging_totals[bucket] = aging_totals.get(bucket, Decimal("0.00")) + (d(inv.total_amount) if bucket == "fully_paid" else out)

        if days_over > 0 and out > Decimal("0.00"):
            cust = customers.get(inv.customer_id)
            if inv.customer_id:
                customer_overdue[inv.customer_id] = customer_overdue.get(inv.customer_id, Decimal("0.00")) + out
            overdue_invoices.append(
                {
                    "id": inv.id,
                    "invoice_number": inv.invoice_number,
                    "customer_id": inv.customer_id,
                    "customer_name": cust.business_name if cust else "Customer",
                    "due_date": inv.due_date.isoformat(),
                    "total_amount": str(inv.total_amount),
                    "paid_amount": str(inv.paid_amount),
                    "outstanding_amount": str(inv.outstanding_amount),
                    "days_overdue": days_over,
                    "aging_bucket": bucket,
                    "is_disputed": inv.is_disputed,
                }
            )

    commitments = db.scalars(
        select(PaymentCommitment).where(PaymentCommitment.company_id == ctx.company.id)
    ).all()
    disputes = db.scalars(
        select(Dispute).where(Dispute.company_id == ctx.company.id, Dispute.status == "open")
    ).all()
    reminders = db.scalars(
        select(ReminderLog).where(ReminderLog.company_id == ctx.company.id).order_by(ReminderLog.created_at.desc())
    ).all()

    recovery_rate = (
        float((total_recovered / total_invoiced * Decimal("100")).quantize(Decimal("0.1")))
        if total_invoiced > Decimal("0.00")
        else 100.0
    )

    return {
        "currency": ctx.company.currency,
        "total_overdue_invoices": len(overdue_invoices),
        "total_overdue_amount": str(sum((d(x["outstanding_amount"]) for x in overdue_invoices), Decimal("0.00"))),
        "total_outstanding_amount": str(total_outstanding),
        "total_recovered_amount": str(total_recovered),
        "recovery_rate_pct": recovery_rate,
        "aging_breakdown": [
            {"bucket": k, "count": aging_counts[k], "amount": str(v)} for k, v in aging_totals.items()
        ],
        "customer_overdue_summary": [
            {
                "customer_id": cid,
                "customer_name": customers[cid].business_name if cid in customers else cid,
                "overdue_amount": str(amt),
            }
            for cid, amt in sorted(customer_overdue.items(), key=lambda kv: kv[1], reverse=True)
        ],
        "upcoming_commitments": sum(1 for c in commitments if c.status == "accepted"),
        "pending_commitments": sum(1 for c in commitments if c.status == "pending_owner_review"),
        "failed_commitments": sum(1 for c in commitments if c.status == "broken"),
        "open_disputes": len(disputes),
        "pending_reminders": sum(1 for r in reminders if r.approval_status == "pending_approval"),
        "sent_reminders": sum(1 for r in reminders if r.approval_status == "sent"),
    }


@router.get("/overdue")
def list_overdue(
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_VIEW.value)),
    db: Session = Depends(get_db),
):
    sales = db.scalars(
        select(Invoice).where(
            Invoice.company_id == ctx.company.id,
            Invoice.invoice_type == "sales",
            Invoice.validation_status == "validated",
            Invoice.status.in_(["open", "partially_paid", "disputed"]),
            Invoice.is_deleted.is_(False),
        )
    ).all()
    customers = {c.id: c for c in db.scalars(select(Customer).where(Customer.company_id == ctx.company.id)).all()}
    cases = {
        rc.invoice_id: rc
        for rc in db.scalars(select(RecoveryCase).where(RecoveryCase.company_id == ctx.company.id)).all()
    }
    out = []
    for inv in sales:
        bucket, days_over = compute_aging_bucket(inv)
        if days_over > 0 or inv.is_disputed:
            cust = customers.get(inv.customer_id)
            case = cases.get(inv.id)
            late = calculate_late_payment_charges(inv)
            out.append(
                {
                    "id": inv.id,
                    "invoice_number": inv.invoice_number,
                    "customer_id": inv.customer_id,
                    "customer_name": cust.business_name if cust else "Unknown",
                    "authorized_email": cust.authorized_email if cust else None,
                    "authorized_phone": cust.authorized_phone if cust else None,
                    "issue_date": inv.issue_date.isoformat(),
                    "due_date": inv.due_date.isoformat(),
                    "total_amount": str(inv.total_amount),
                    "paid_amount": str(inv.paid_amount),
                    "outstanding_amount": str(inv.outstanding_amount),
                    "days_overdue": days_over,
                    "aging_bucket": bucket,
                    "is_disputed": inv.is_disputed,
                    "recovery_status": case.recovery_status if case else "monitoring",
                    "automation_paused": case.automation_paused if case else False,
                    "late_fee": late,
                }
            )
    out.sort(key=lambda x: x["days_overdue"], reverse=True)
    return out


@router.get("/cases")
def list_recovery_cases(
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_VIEW.value)),
    db: Session = Depends(get_db),
):
    cases = db.scalars(select(RecoveryCase).where(RecoveryCase.company_id == ctx.company.id)).all()
    invoices = {i.id: i for i in db.scalars(select(Invoice).where(Invoice.company_id == ctx.company.id)).all()}
    customers = {c.id: c for c in db.scalars(select(Customer).where(Customer.company_id == ctx.company.id)).all()}
    return [
        {
            "id": rc.id,
            "invoice_id": rc.invoice_id,
            "invoice_number": invoices[rc.invoice_id].invoice_number if rc.invoice_id in invoices else "",
            "outstanding_amount": str(invoices[rc.invoice_id].outstanding_amount) if rc.invoice_id in invoices else "0.00",
            "customer_name": customers[rc.customer_id].business_name if rc.customer_id in customers else "",
            "aging_bucket": rc.aging_bucket,
            "days_overdue": rc.days_overdue,
            "recovery_status": rc.recovery_status,
            "automation_paused": rc.automation_paused,
            "pause_reason": rc.pause_reason,
        }
        for rc in cases
    ]


@router.get("/reminders")
def list_reminders(
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(ReminderLog).where(ReminderLog.company_id == ctx.company.id).order_by(ReminderLog.created_at.desc())
    ).all()
    customers = {c.id: c.business_name for c in db.scalars(select(Customer).where(Customer.company_id == ctx.company.id)).all()}
    invoices = {i.id: i.invoice_number for i in db.scalars(select(Invoice).where(Invoice.company_id == ctx.company.id)).all()}
    return [
        {
            "id": r.id,
            "invoice_id": r.invoice_id,
            "invoice_number": invoices.get(r.invoice_id, ""),
            "customer_name": customers.get(r.customer_id, ""),
            "channel": r.channel,
            "recipient": r.recipient,
            "subject": r.subject,
            "body": r.body,
            "approval_status": r.approval_status,
            "delivery_mode": r.delivery_mode,
            "sent_at": r.sent_at.isoformat() if r.sent_at else None,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/reminders", status_code=201)
def generate_reminder_draft(
    payload: ReminderDraftRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_PREPARE.value)),
    db: Session = Depends(get_db),
):
    inv = db.get(Invoice, payload.invoice_id)
    if not inv or inv.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if inv.is_disputed or inv.status == "disputed":
        raise HTTPException(status_code=400, detail="Automated reminders are paused because this invoice is disputed")
    if inv.status == "paid":
        raise HTTPException(status_code=400, detail="Invoice is already paid")

    cust = db.get(Customer, inv.customer_id)
    if not cust:
        raise HTTPException(status_code=400, detail="Customer missing on invoice")

    case = db.scalar(
        select(RecoveryCase).where(RecoveryCase.company_id == ctx.company.id, RecoveryCase.invoice_id == inv.id)
    )
    if not case:
        bucket, days_over = compute_aging_bucket(inv)
        case = RecoveryCase(
            company_id=ctx.company.id,
            invoice_id=inv.id,
            customer_id=cust.id,
            aging_bucket=bucket,
            days_overdue=days_over,
            recovery_status="reminder_pending",
        )
        db.add(case)
        db.flush()

    recipient = (
        cust.authorized_email
        if payload.channel == "email"
        else (cust.authorized_phone or cust.authorized_email or "In-App Portal")
    )
    if not recipient:
        raise HTTPException(status_code=400, detail="No authorized contact channel configured for customer")

    days_over = max(0, (date.today() - inv.due_date).days)
    draft = CentralFinanceOrchestrator.generate_reminder_draft(inv, cust, days_over)

    rem = ReminderLog(
        company_id=ctx.company.id,
        recovery_case_id=case.id,
        invoice_id=inv.id,
        customer_id=cust.id,
        channel=payload.channel,
        recipient=recipient,
        subject=draft["subject"],
        body=draft["body"],
        approval_status="pending_approval",
    )
    db.add(rem)
    db.flush()

    db.add(
        ApprovalRequest(
            company_id=ctx.company.id,
            request_type="reminder_send",
            entity_type="reminder_log",
            entity_id=rem.id,
            title=f"Approve {payload.channel.upper()} Reminder: {inv.invoice_number}",
            summary=f"Send reminder to {cust.business_name} ({recipient}) for {inv.outstanding_amount} {inv.currency}",
            amount=inv.outstanding_amount,
            requested_by_user_id=ctx.user.id,
            requested_by_agent="AI Payment Reminder Agent",
        )
    )

    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="reminder.draft_created",
        entity_type="reminder_log",
        entity_id=rem.id,
        details={"channel": payload.channel, "invoice_number": inv.invoice_number},
    )
    db.commit()
    return {
        "id": rem.id,
        "approval_status": rem.approval_status,
        "subject": rem.subject,
        "body": rem.body,
        "channel": rem.channel,
        "recipient": rem.recipient,
    }


@router.post("/reminders/{reminder_id}/approve-send")
def approve_and_send_reminder(
    reminder_id: str,
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_APPROVE_SEND.value)),
    db: Session = Depends(get_db),
):
    rem = db.get(ReminderLog, reminder_id)
    if not rem or rem.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Reminder not found")
    inv = db.get(Invoice, rem.invoice_id)
    if inv and (inv.is_disputed or inv.status == "disputed"):
        rem.approval_status = "blocked_disputed"
        db.commit()
        raise HTTPException(status_code=400, detail="Cannot send reminder: invoice is disputed")

    dispatch_res = CommunicationAdapter.dispatch(rem.channel, rem.recipient, rem.subject, rem.body)
    rem.approval_status = "sent"
    rem.approved_by_user_id = ctx.user.id
    rem.sent_at = datetime.now(timezone.utc)
    rem.delivery_mode = dispatch_res["mode"]
    rem.delivery_metadata = dispatch_res

    case = db.get(RecoveryCase, rem.recovery_case_id)
    if case:
        case.last_contacted_at = datetime.now(timezone.utc)
        case.recovery_status = "active_followup"

    # Close linked approval request if any
    req = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.company_id == ctx.company.id,
            ApprovalRequest.entity_id == rem.id,
            ApprovalRequest.status == "pending",
        )
    )
    if req:
        req.status = "approved"
        req.reviewed_by_user_id = ctx.user.id
        req.reviewed_at = datetime.now(timezone.utc)

    EventBus.emit(
        db,
        company_id=ctx.company.id,
        event_name="reminder.sent",
        source_module="recovery",
        entity_type="reminder_log",
        entity_id=rem.id,
        payload={"channel": rem.channel, "mode": dispatch_res["mode"], "invoice_id": rem.invoice_id},
        user_id=ctx.user.id,
    )
    db.commit()
    return {"id": rem.id, "approval_status": rem.approval_status, "delivery": dispatch_res}


@router.get("/negotiations")
def list_negotiations(
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(PaymentCommitment).where(PaymentCommitment.company_id == ctx.company.id).order_by(PaymentCommitment.created_at.desc())
    ).all()
    invoices = {i.id: i for i in db.scalars(select(Invoice).where(Invoice.company_id == ctx.company.id)).all()}
    customers = {c.id: c.business_name for c in db.scalars(select(Customer).where(Customer.company_id == ctx.company.id)).all()}
    return [
        {
            "id": pc.id,
            "invoice_id": pc.invoice_id,
            "invoice_number": invoices[pc.invoice_id].invoice_number if pc.invoice_id in invoices else "",
            "customer_name": customers.get(pc.customer_id, ""),
            "installments": pc.installments_json,
            "total_committed_amount": str(pc.total_committed_amount),
            "customer_message": pc.customer_message,
            "ai_summary": pc.ai_summary,
            "status": pc.status,
            "next_due_date": pc.next_due_date.isoformat() if pc.next_due_date else None,
        }
        for pc in rows
    ]


@router.post("/negotiations", status_code=201)
def propose_payment_commitment(
    payload: CommitmentCreateRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_PREPARE.value)),
    db: Session = Depends(get_db),
):
    inv = db.get(Invoice, payload.invoice_id)
    if not inv or inv.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Invoice not found")
    case = db.scalar(select(RecoveryCase).where(RecoveryCase.company_id == ctx.company.id, RecoveryCase.invoice_id == inv.id))
    if not case:
        bucket, days_over = compute_aging_bucket(inv)
        case = RecoveryCase(
            company_id=ctx.company.id,
            invoice_id=inv.id,
            customer_id=inv.customer_id,
            aging_bucket=bucket,
            days_overdue=days_over,
        )
        db.add(case)
        db.flush()

    eval_res = CentralFinanceOrchestrator.evaluate_negotiation_proposal(inv, payload.installments, payload.customer_message)
    next_due = date.fromisoformat(payload.installments[0]["due_date"]) if payload.installments else None

    pc = PaymentCommitment(
        company_id=ctx.company.id,
        recovery_case_id=case.id,
        invoice_id=inv.id,
        customer_id=inv.customer_id,
        proposed_by="ai_negotiation",
        installments_json=payload.installments,
        total_committed_amount=d(eval_res["total_committed_amount"]),
        customer_message=payload.customer_message,
        ai_summary=eval_res["ai_summary"],
        status="pending_owner_review",
        next_due_date=next_due,
    )
    db.add(pc)
    db.flush()
    case.recovery_status = "negotiating"

    db.add(
        ApprovalRequest(
            company_id=ctx.company.id,
            request_type="commitment_accept",
            entity_type="payment_commitment",
            entity_id=pc.id,
            title=f"Review Payment Schedule: {inv.invoice_number}",
            summary=eval_res["ai_summary"],
            amount=pc.total_committed_amount,
            requested_by_user_id=ctx.user.id,
            requested_by_agent="AI Negotiation Agent",
        )
    )

    EventBus.emit(
        db,
        company_id=ctx.company.id,
        event_name="payment.commitment.created",
        source_module="recovery",
        entity_type="payment_commitment",
        entity_id=pc.id,
        payload={"invoice_number": inv.invoice_number, "committed": str(pc.total_committed_amount)},
        user_id=ctx.user.id,
    )
    db.commit()
    return {"id": pc.id, "status": pc.status, "ai_summary": pc.ai_summary}


@router.post("/negotiations/{commitment_id}/review")
def review_commitment(
    commitment_id: str,
    payload: CommitmentReviewRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_APPROVE_SEND.value)),
    db: Session = Depends(get_db),
):
    pc = db.get(PaymentCommitment, commitment_id)
    if not pc or pc.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Commitment not found")

    if payload.decision not in ("accepted", "rejected", "counter_offered"):
        raise HTTPException(status_code=400, detail="Invalid decision")

    pc.status = payload.decision
    pc.reviewed_by_user_id = ctx.user.id
    if payload.decision == "counter_offered" and payload.counter_installments:
        pc.installments_json = payload.counter_installments
        pc.total_committed_amount = sum((d(i["amount"]) for i in payload.counter_installments), Decimal("0.00"))

    case = db.get(RecoveryCase, pc.recovery_case_id)
    if case and payload.decision == "accepted":
        case.recovery_status = "commitment_active"

    req = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.company_id == ctx.company.id,
            ApprovalRequest.entity_id == pc.id,
            ApprovalRequest.status == "pending",
        )
    )
    if req:
        req.status = "approved" if payload.decision == "accepted" else "rejected"
        req.reviewed_by_user_id = ctx.user.id
        req.reviewed_at = datetime.now(timezone.utc)
        req.review_notes = payload.notes

    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action=f"commitment.{payload.decision}",
        entity_type="payment_commitment",
        entity_id=pc.id,
    )
    db.commit()
    return {"id": pc.id, "status": pc.status}


@router.get("/disputes")
def list_disputes(
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(Dispute).where(Dispute.company_id == ctx.company.id).order_by(Dispute.created_at.desc())).all()
    invoices = {i.id: i.invoice_number for i in db.scalars(select(Invoice).where(Invoice.company_id == ctx.company.id)).all()}
    customers = {c.id: c.business_name for c in db.scalars(select(Customer).where(Customer.company_id == ctx.company.id)).all()}
    return [
        {
            "id": dp.id,
            "invoice_id": dp.invoice_id,
            "invoice_number": invoices.get(dp.invoice_id, ""),
            "customer_name": customers.get(dp.customer_id, ""),
            "reason_category": dp.reason_category,
            "description": dp.description,
            "status": dp.status,
            "resolution_notes": dp.resolution_notes,
            "created_at": dp.created_at.isoformat(),
        }
        for dp in rows
    ]


@router.post("/disputes", status_code=201)
def raise_dispute(
    payload: DisputeCreateRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.DISPUTES_MANAGE.value)),
    db: Session = Depends(get_db),
):
    inv = db.get(Invoice, payload.invoice_id)
    if not inv or inv.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Invoice not found")

    inv.is_disputed = True
    inv.status = "disputed"

    dp = Dispute(
        company_id=ctx.company.id,
        invoice_id=inv.id,
        customer_id=inv.customer_id,
        reason_category=payload.reason_category,
        description=payload.description,
        supporting_doc_ref=payload.supporting_doc_ref,
        status="open",
    )
    db.add(dp)
    db.flush()

    EventBus.emit(
        db,
        company_id=ctx.company.id,
        event_name="invoice.disputed",
        source_module="recovery",
        entity_type="invoice",
        entity_id=inv.id,
        payload={"invoice_number": inv.invoice_number, "reason": payload.reason_category},
        user_id=ctx.user.id,
    )
    db.commit()
    return {"id": dp.id, "status": dp.status, "automation_paused": True}


@router.post("/disputes/{dispute_id}/resolve")
def resolve_dispute(
    dispute_id: str,
    payload: DisputeResolveRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.DISPUTES_MANAGE.value)),
    db: Session = Depends(get_db),
):
    dp = db.get(Dispute, dispute_id)
    if not dp or dp.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Dispute not found")
    dp.status = "resolved"
    dp.resolution_notes = payload.resolution_notes
    dp.resolved_by_user_id = ctx.user.id
    dp.resolved_at = datetime.now(timezone.utc)

    inv = db.get(Invoice, dp.invoice_id)
    if inv:
        inv.is_disputed = False
        inv.status = "partially_paid" if d(inv.paid_amount) > Decimal("0.00") else "open"
        case = db.scalar(select(RecoveryCase).where(RecoveryCase.company_id == ctx.company.id, RecoveryCase.invoice_id == inv.id))
        if case:
            bucket, days_over = compute_aging_bucket(inv)
            case.aging_bucket = bucket
            case.days_overdue = days_over
            case.automation_paused = not payload.resume_automation
            case.pause_reason = None if payload.resume_automation else "Manually paused after dispute"
            case.recovery_status = "active_followup"

    db.commit()
    return {"id": dp.id, "status": dp.status}


@router.get("/late-fee/{invoice_id}")
def get_late_fee_preview(
    invoice_id: str,
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_VIEW.value)),
    db: Session = Depends(get_db),
):
    inv = db.get(Invoice, invoice_id)
    if not inv or inv.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return calculate_late_payment_charges(inv)


@router.post("/monitor-sweep")
def trigger_monitor_sweep(
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_VIEW.value)),
    db: Session = Depends(get_db),
):
    return run_due_date_monitoring_sweep(db, company_id=ctx.company.id)


@router.get("/schedules")
def list_schedules(
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(ReminderSchedule).where(ReminderSchedule.company_id == ctx.company.id)).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "trigger_offset_days": s.trigger_offset_days,
            "channel": s.channel,
            "require_approval": s.require_approval,
            "is_active": s.is_active,
        }
        for s in rows
    ]


@router.post("/schedules", status_code=201)
def create_schedule(
    payload: ReminderScheduleCreate,
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_PREPARE.value)),
    db: Session = Depends(get_db),
):
    sched = ReminderSchedule(
        company_id=ctx.company.id,
        name=payload.name.strip(),
        trigger_offset_days=payload.trigger_offset_days,
        channel=payload.channel,
        require_approval=payload.require_approval,
        is_active=True,
    )
    db.add(sched)
    db.commit()
    return {"id": sched.id, "name": sched.name, "is_active": sched.is_active}


@router.patch("/schedules/{schedule_id}")
def toggle_schedule(
    schedule_id: str,
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_PREPARE.value)),
    db: Session = Depends(get_db),
):
    sched = db.get(ReminderSchedule, schedule_id)
    if not sched or sched.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Schedule not found")
    sched.is_active = not sched.is_active
    db.commit()
    return {"id": sched.id, "is_active": sched.is_active}
