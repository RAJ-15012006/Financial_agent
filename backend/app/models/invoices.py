from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base
from app.models.mixins import Money, Rate, SoftDeleteMixin, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin, ZERO


class PaymentTerm(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "payment_terms"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    due_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    grace_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    late_fee_fixed: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    annual_interest_rate_pct: Mapped[Decimal] = mapped_column(Rate, default=Decimal("0.0000"), nullable=False)
    contract_clause_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    contract_validated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    legal_applicable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Invoice(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, SoftDeleteMixin):
    """
    Single authoritative invoice table shared across AI Recovery (sales invoices)
    and AI Finance (sales AR + purchase AP). No duplicate invoice records.
    """
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("company_id", "invoice_type", "invoice_number", name="uq_company_inv_num"),)

    invoice_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # sales | purchase
    invoice_number: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    customer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("customers.id"), nullable=True, index=True)
    supplier_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("suppliers.id"), nullable=True, index=True)
    payment_term_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("payment_terms.id"), nullable=True)

    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)

    subtotal_amount: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    outstanding_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)

    # Validation workflow: extracted drafts cannot become authoritative until validated
    validation_status: Mapped[str] = mapped_column(String(30), default="validated", nullable=False)  # draft_extracted | validated | rejected
    validated_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Lifecycle status
    status: Mapped[str] = mapped_column(String(30), default="open", nullable=False, index=True)
    # open | partially_paid | paid | disputed | cancelled
    is_disputed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    late_fee_clause_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    late_fee_contract_agreed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    late_fee_annual_rate_pct: Mapped[Decimal] = mapped_column(Rate, default=Decimal("0.0000"), nullable=False)
    late_fee_grace_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    source_channel: Mapped[str] = mapped_column(String(40), default="manual", nullable=False)  # manual | upload | accounting_import
    extraction_confidence: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    items: Mapped[list["InvoiceItem"]] = relationship(back_populates="invoice", cascade="all, delete-orphan")
    documents: Mapped[list["InvoiceDocument"]] = relationship(back_populates="invoice", cascade="all, delete-orphan")


class InvoiceItem(Base, UUIDPrimaryKeyMixin, TenantMixin):
    __tablename__ = "invoice_items"

    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=Decimal("1.000"), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Money, nullable=False)
    tax_rate_pct: Mapped[Decimal] = mapped_column(Rate, default=Decimal("18.0000"), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Money, nullable=False)

    invoice: Mapped["Invoice"] = relationship(back_populates="items")


class InvoiceDocument(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "invoice_documents"

    invoice_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=True, index=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(40), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    extracted_payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ocr_engine: Mapped[str] = mapped_column(String(60), default="deterministic_parser", nullable=False)

    invoice: Mapped["Invoice | None"] = relationship(back_populates="documents")
