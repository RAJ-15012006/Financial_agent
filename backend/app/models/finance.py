from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.models.mixins import Money, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin, ZERO, utcnow


class Payment(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("company_id", "idempotency_key", name="uq_payment_idempotency"),)

    direction: Mapped[str] = mapped_column(String(20), nullable=False)  # inbound | outbound
    invoice_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=True, index=True)
    customer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("customers.id"), nullable=True)
    supplier_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("suppliers.id"), nullable=True)
    bank_account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("bank_accounts.id"), nullable=True)

    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(40), default="bank_transfer", nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="verified", nullable=False)
    # proposed | approved | verified | settled_sandbox | cancelled
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    verified_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class BankTransaction(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "bank_transactions"
    __table_args__ = (UniqueConstraint("company_id", "external_tx_id", name="uq_bank_tx_external"),)

    bank_account_id: Mapped[str] = mapped_column(String(36), ForeignKey("bank_accounts.id"), nullable=False, index=True)
    external_tx_id: Mapped[str] = mapped_column(String(120), nullable=False)
    tx_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    direction: Mapped[str] = mapped_column(String(20), nullable=False)  # credit | debit
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    counterparty_name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reconciliation_status: Mapped[str] = mapped_column(String(30), default="unmatched", nullable=False, index=True)
    # unmatched | suggested | reconciled | duplicate_flagged | ignored
    suggested_invoice_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=True)
    confidence_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class Reconciliation(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "reconciliations"

    bank_transaction_id: Mapped[str] = mapped_column(String(36), ForeignKey("bank_transactions.id"), unique=True)
    invoice_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=True)
    payment_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("payments.id"), nullable=True)
    matched_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="confirmed", nullable=False)
    confirmed_by_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class LedgerEntry(Base, UUIDPrimaryKeyMixin, TenantMixin):
    """Append-only auditable transaction ledger. Never mutate balances without a ledger entry."""
    __tablename__ = "ledger_entries"

    entry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    account_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # CASH_BANK | ACCOUNTS_RECEIVABLE | ACCOUNTS_PAYABLE | REVENUE | EXPENSE | TAX_LIABILITY | PAYROLL_EXPENSE
    entry_type: Mapped[str] = mapped_column(String(10), nullable=False)  # debit | credit
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    reference_type: Mapped[str] = mapped_column(String(50), nullable=False)  # invoice | payment | expense | reconciliation | payroll | tax
    reference_id: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ExpenseCategory(Base, UUIDPrimaryKeyMixin, TenantMixin):
    __tablename__ = "expense_categories"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    budget_monthly: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)


class Expense(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "expenses"

    category_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("expense_categories.id"), nullable=True)
    category_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    vendor_name: Mapped[str] = mapped_column(String(200), nullable=False)
    bill_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    is_unusual: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_duplicate_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="recorded", nullable=False)  # recorded | approved | paid
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class TaxRecord(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "tax_records"

    jurisdiction: Mapped[str] = mapped_column(String(20), default="IN", nullable=False)  # IN | AE | EU
    tax_type: Mapped[str] = mapped_column(String(40), default="GST", nullable=False)  # GST | VAT
    period_label: Mapped[str] = mapped_column(String(40), nullable=False)  # e.g., 2026-11
    output_tax: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    input_tax_credit: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    net_liability: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    filing_due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="estimated", nullable=False)  # estimated | reviewed | filed
    missing_docs_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class PayrollRecord(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "payroll_records"

    employee_id: Mapped[str] = mapped_column(String(36), ForeignKey("employees.id"), nullable=False, index=True)
    period_label: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # 2026-12
    gross_salary: Mapped[Decimal] = mapped_column(Money, nullable=False)
    allowances: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    deductions: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    net_payable: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    payment_status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)  # pending | approved | paid
    paid_on: Mapped[date | None] = mapped_column(Date, nullable=True)


class SupplierPaymentBatch(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "supplier_payment_batches"

    batch_reference: Mapped[str] = mapped_column(String(80), nullable=False)
    supplier_id: Mapped[str] = mapped_column(String(36), ForeignKey("suppliers.id"), nullable=False)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id"), nullable=False)
    bank_account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("bank_accounts.id"), nullable=True)
    beneficiary_name: Mapped[str] = mapped_column(String(200), nullable=False)
    beneficiary_account_masked: Mapped[str] = mapped_column(String(60), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    duplicate_check_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    prepared_by_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    approved_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    executed_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="pending_approval", nullable=False)
    # pending_approval | approved_ready | executed_sandbox | rejected
    provider_confirmation_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)


class ApprovalRequest(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "approval_requests"

    request_type: Mapped[str] = mapped_column(String(60), nullable=False)
    # reminder_send | commitment_accept | supplier_payment | invoice_validation | reconciliation_confirm
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    requested_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    requested_by_agent: Mapped[str | None] = mapped_column(String(60), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False, index=True)
    # pending | approved | rejected
    reviewed_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class CashflowForecast(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "cashflow_forecasts"

    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)  # 7 | 30 | 60 | 90
    starting_cash: Mapped[Decimal] = mapped_column(Money, nullable=False)
    expected_inflows: Mapped[Decimal] = mapped_column(Money, nullable=False)
    expected_outflows: Mapped[Decimal] = mapped_column(Money, nullable=False)
    projected_ending_cash: Mapped[Decimal] = mapped_column(Money, nullable=False)
    confidence_level: Mapped[str] = mapped_column(String(30), nullable=False)  # high | medium | low
    assumptions_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    risk_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FinancialReport(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "financial_reports"

    report_type: Mapped[str] = mapped_column(String(60), nullable=False)  # pnl | cashflow | ar_aging | ap_aging | monthly_summary
    period_label: Mapped[str] = mapped_column(String(60), nullable=False)
    generated_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
