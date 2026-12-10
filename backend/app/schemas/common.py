from datetime import date
from decimal import Decimal
from pydantic import BaseModel, Field


class RegisterCompanyRequest(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    registration_number: str | None = None
    tax_id: str | None = None
    industry: str = "Manufacturing"
    country: str = "IN"
    currency: str = "INR"
    financial_year_start_month: int = 4
    tax_regime: str = "India GST"
    owner_name: str = Field(min_length=2, max_length=150)
    owner_email: str
    password: str = Field(min_length=6)


class LoginRequest(BaseModel):
    email: str
    password: str


class CompanySettingsUpdate(BaseModel):
    name: str | None = None
    industry: str | None = None
    country: str | None = None
    currency: str | None = None
    financial_year_start_month: int | None = None
    tax_regime: str | None = None
    tax_id: str | None = None
    registration_number: str | None = None
    employee_count_est: int | None = None
    customer_count_est: int | None = None
    supplier_count_est: int | None = None


class CustomerCreate(BaseModel):
    name: str
    business_name: str
    contact_person: str | None = None
    authorized_email: str | None = None
    authorized_phone: str | None = None
    whatsapp_opt_in: bool = True
    billing_address: str | None = None
    business_reference: str | None = None
    default_credit_days: int = 30


class SupplierCreate(BaseModel):
    name: str
    business_name: str
    contact_person: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    tax_reference: str | None = None
    payment_terms_days: int = 30
    beneficiary_bank_name: str | None = None
    beneficiary_account_masked: str | None = None
    beneficiary_ifsc_iban: str | None = None


class InvoiceCreate(BaseModel):
    invoice_type: str = "sales"  # sales | purchase
    invoice_number: str
    customer_id: str | None = None
    supplier_id: str | None = None
    issue_date: date
    due_date: date
    currency: str = "INR"
    subtotal_amount: Decimal
    tax_amount: Decimal = Decimal("0.00")
    total_amount: Decimal
    late_fee_clause_text: str | None = None
    late_fee_contract_agreed: bool = False
    late_fee_annual_rate_pct: Decimal = Decimal("0.0000")
    late_fee_grace_days: int = 0
    notes: str | None = None


class InvoiceValidateRequest(BaseModel):
    invoice_number: str | None = None
    customer_id: str | None = None
    supplier_id: str | None = None
    issue_date: date | None = None
    due_date: date | None = None
    subtotal_amount: Decimal | None = None
    tax_amount: Decimal | None = None
    total_amount: Decimal | None = None
    approve: bool = True


class ReminderDraftRequest(BaseModel):
    invoice_id: str
    channel: str = "email"


class CommitmentCreateRequest(BaseModel):
    invoice_id: str
    installments: list[dict]  # [{"due_date": "2026-12-20", "amount": "200000.00"}]
    customer_message: str | None = None


class CommitmentReviewRequest(BaseModel):
    decision: str  # accepted | rejected | counter_offered
    counter_installments: list[dict] | None = None
    notes: str | None = None


class DisputeCreateRequest(BaseModel):
    invoice_id: str
    reason_category: str
    description: str
    supporting_doc_ref: str | None = None


class DisputeResolveRequest(BaseModel):
    resolution_notes: str
    resume_automation: bool = True


class ExpenseCreateRequest(BaseModel):
    category_name: str
    vendor_name: str
    bill_number: str | None = None
    expense_date: date
    amount: Decimal
    tax_amount: Decimal = Decimal("0.00")
    notes: str | None = None


class BankTransactionImportRow(BaseModel):
    external_tx_id: str
    tx_date: date
    direction: str  # credit | debit
    amount: Decimal
    counterparty_name: str
    description: str
    reference: str | None = None


class ReconcileConfirmRequest(BaseModel):
    bank_transaction_id: str
    invoice_id: str
    notes: str | None = None


class PaymentProposalCreateRequest(BaseModel):
    invoice_id: str
    bank_account_id: str | None = None


class EmployeeCreateRequest(BaseModel):
    employee_code: str
    full_name: str
    department: str = "Operations"
    designation: str = "Staff"
    email: str | None = None
    base_salary: Decimal
    allowances: Decimal = Decimal("0.00")
    deductions: Decimal = Decimal("0.00")


class PayrollRunRequest(BaseModel):
    period_label: str


class TeamMemberCreateRequest(BaseModel):
    full_name: str
    email: str
    password: str = Field(min_length=6)
    role_code: str


class AIChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None
    context_module: str = "unified"


class ReminderScheduleCreate(BaseModel):
    name: str
    trigger_offset_days: int
    channel: str = "email"
    require_approval: bool = True


class MfaVerifyRequest(BaseModel):
    otp_code: str = Field(min_length=6, max_length=8)


class PaymentExecuteRequest(BaseModel):
    otp_code: str | None = None


class IntegrationConfigureRequest(BaseModel):
    mode: str  # sandbox | live
    provider_name: str | None = None
    metadata: dict = {}
