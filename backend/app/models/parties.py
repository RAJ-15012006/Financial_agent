from datetime import date
from decimal import Decimal
from sqlalchemy import Boolean, Date, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.models.mixins import Money, SoftDeleteMixin, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin, ZERO


class Customer(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "customers"

    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    business_name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_person: Mapped[str | None] = mapped_column(String(150), nullable=True)
    authorized_email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    authorized_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    whatsapp_opt_in: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    billing_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    business_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)  # GSTIN / VAT / Customer Code
    default_credit_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Supplier(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "suppliers"

    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    business_name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_person: Mapped[str | None] = mapped_column(String(150), nullable=True)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    tax_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    payment_terms_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    beneficiary_bank_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    beneficiary_account_masked: Mapped[str | None] = mapped_column(String(60), nullable=True)
    beneficiary_ifsc_iban: Mapped[str | None] = mapped_column(String(40), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)


class Employee(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "employees"

    employee_code: Mapped[str] = mapped_column(String(50), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    department: Mapped[str] = mapped_column(String(100), default="Operations", nullable=False)
    designation: Mapped[str] = mapped_column(String(100), default="Staff", nullable=False)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    joined_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    base_salary: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    allowances: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    deductions: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)


class BankAccount(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "bank_accounts"

    account_name: Mapped[str] = mapped_column(String(150), nullable=False)
    bank_name: Mapped[str] = mapped_column(String(150), nullable=False)
    account_number_masked: Mapped[str] = mapped_column(String(40), nullable=False)
    ifsc_or_iban: Mapped[str | None] = mapped_column(String(40), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    opening_balance: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    verified_balance: Mapped[Decimal] = mapped_column(Money, default=ZERO, nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    connection_mode: Mapped[str] = mapped_column(String(30), default="sandbox", nullable=False)


class IntegrationConnection(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    __tablename__ = "integration_connections"

    category: Mapped[str] = mapped_column(String(50), nullable=False)  # email | whatsapp | sms | banking | payment | accounting
    provider_name: Mapped[str] = mapped_column(String(100), nullable=False)
    mode: Mapped[str] = mapped_column(String(30), default="sandbox", nullable=False)  # sandbox | configured | disabled
    status: Mapped[str] = mapped_column(String(30), default="sandbox_active", nullable=False)
    config_metadata: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
