from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.models.mixins import Money, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin, ZERO


class RecoveryCase(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "recovery_cases"

    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), unique=True, index=True)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id"), index=True)
    aging_bucket: Mapped[str] = mapped_column(String(40), default="upcoming", nullable=False, index=True)
    # upcoming | due_today | due_7d | overdue_1_15 | overdue_16_30 | overdue_31_60 | overdue_60_plus | partially_paid | fully_paid | disputed
    days_overdue: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    recovery_status: Mapped[str] = mapped_column(String(40), default="monitoring", nullable=False)
    # monitoring | reminder_pending | active_followup | negotiating | commitment_active | disputed_paused | recovered
    automation_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pause_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_followup_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class ReminderSchedule(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "reminder_schedules"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    trigger_offset_days: Mapped[int] = mapped_column(Integer, nullable=False)  # e.g. -3, 0, 7, 15, 30
    channel: Mapped[str] = mapped_column(String(30), default="email", nullable=False)  # email | whatsapp | sms | in_app
    require_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ReminderLog(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "reminder_logs"

    recovery_case_id: Mapped[str] = mapped_column(String(36), ForeignKey("recovery_cases.id", ondelete="CASCADE"), index=True)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id"), index=True)
    channel: Mapped[str] = mapped_column(String(30), nullable=False)  # email | whatsapp | sms | in_app
    recipient: Mapped[str] = mapped_column(String(200), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    generated_by: Mapped[str] = mapped_column(String(40), default="ai_recovery_agent", nullable=False)
    approval_status: Mapped[str] = mapped_column(String(30), default="pending_approval", nullable=False)
    # pending_approval | approved | rejected | sent | blocked_disputed
    approved_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_mode: Mapped[str] = mapped_column(String(30), default="sandbox", nullable=False)
    delivery_metadata: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class PaymentCommitment(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "payment_commitments"

    recovery_case_id: Mapped[str] = mapped_column(String(36), ForeignKey("recovery_cases.id", ondelete="CASCADE"), index=True)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id"), index=True)
    proposed_by: Mapped[str] = mapped_column(String(40), default="customer", nullable=False)  # customer | ai_negotiation | owner
    installments_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # [{"due_date": "...", "amount": "200000.00"}]
    total_committed_amount: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    customer_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="pending_owner_review", nullable=False)
    # pending_owner_review | accepted | counter_offered | rejected | fulfilled | broken
    reviewed_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    next_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class Dispute(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "disputes"

    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id"), index=True)
    reason_category: Mapped[str] = mapped_column(String(80), nullable=False)  # quality | pricing | quantity | duplicate | already_paid | other
    description: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_doc_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="open", nullable=False)  # open | under_review | resolved | rejected
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
