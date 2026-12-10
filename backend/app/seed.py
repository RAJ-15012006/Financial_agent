from datetime import date, timedelta
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.auth import provision_company_roles
from app.core.rbac import RoleCode
from app.core.security import hash_password
from app.models.finance import (
    ApprovalRequest,
    BankTransaction,
    Expense,
    PayrollRecord,
    TaxRecord,
)
from app.models.identity import Company, User
from app.models.invoices import Invoice
from app.models.parties import BankAccount, Customer, Employee, IntegrationConnection, Supplier
from app.models.recovery import PaymentCommitment, RecoveryCase, ReminderLog, ReminderSchedule
from app.services.celery_tasks import run_due_date_monitoring_sweep
from app.services.event_bus import EventBus
from app.services.ledger import create_notification


def seed_demo_data(db: Session) -> None:
    existing = db.scalar(select(Company).limit(1))
    if existing:
        return

    today = date.today()

    # =========================================================================
    # TENANT 1: Bharat Precision Components Pvt Ltd (India MSME, INR, GST)
    # =========================================================================
    c1 = Company(
        name="Bharat Precision Components Pvt Ltd",
        registration_number="U28910MH2021PTC361042",
        tax_id="27AABCB4821M1Z9",
        industry="Precision Manufacturing",
        country="IN",
        currency="INR",
        financial_year_start_month=4,
        tax_regime="India GST",
        employee_count_est=18,
        customer_count_est=42,
        supplier_count_est=15,
    )
    db.add(c1)
    db.flush()

    roles1 = provision_company_roles(db, c1.id)
    demo_pw = hash_password("DemoUser@2026")

    owner = User(company_id=c1.id, role_id=roles1[RoleCode.OWNER.value].id, full_name="Rajesh Sharma (Owner)", email="owner@bharatprecision.in", password_hash=demo_pw)
    fin_mgr = User(company_id=c1.id, role_id=roles1[RoleCode.FINANCE_MANAGER.value].id, full_name="Priya Nair (Finance Mgr)", email="finance@bharatprecision.in", password_hash=demo_pw)
    ar_exec = User(company_id=c1.id, role_id=roles1[RoleCode.AR_EXECUTIVE.value].id, full_name="Vikram Patel (AR Exec)", email="ar@bharatprecision.in", password_hash=demo_pw)
    ap_exec = User(company_id=c1.id, role_id=roles1[RoleCode.AP_EXECUTIVE.value].id, full_name="Meera Joshi (AP Exec)", email="ap@bharatprecision.in", password_hash=demo_pw)
    hr_admin = User(company_id=c1.id, role_id=roles1[RoleCode.HR_LIMITED.value].id, full_name="Anita Rao (HR Limited)", email="hr@bharatprecision.in", password_hash=demo_pw)
    auditor = User(company_id=c1.id, role_id=roles1[RoleCode.AUDITOR.value].id, full_name="Suresh Iyer (Auditor)", email="auditor@bharatprecision.in", password_hash=demo_pw)
    db.add_all([owner, fin_mgr, ar_exec, ap_exec, hr_admin, auditor])
    db.flush()

    bank1 = BankAccount(
        company_id=c1.id,
        account_name="HDFC Corporate Current (Demo Sandbox)",
        bank_name="HDFC Bank",
        account_number_masked="XXXX-8842",
        ifsc_or_iban="HDFC0000240",
        currency="INR",
        opening_balance=Decimal("645000.00"),
        verified_balance=Decimal("645000.00"),
        is_primary=True,
        connection_mode="sandbox",
    )
    db.add(bank1)
    db.flush()

    for cat, prov in [
        ("email", "SendGrid / SMTP Adapter"),
        ("whatsapp", "WhatsApp Business Cloud API"),
        ("sms", "MSG91 / Twilio SMS"),
        ("banking", "RBI Account Aggregator Feed"),
        ("payment", "RazorpayX / Bank Payout API"),
        ("accounting", "Tally Prime / Zoho Books Sync"),
    ]:
        db.add(IntegrationConnection(company_id=c1.id, category=cat, provider_name=prov, mode="sandbox", status="sandbox_active"))

    # Customers
    cust1 = Customer(
        company_id=c1.id, name="Shakti Heavy Engineering", business_name="Shakti Heavy Engineering Ltd",
        contact_person="Arjun Mehta", authorized_email="accounts@shaktiheavy.example.com",
        authorized_phone="+91-9820011223", billing_address="MIDC Bhosari, Pune 411026",
        business_reference="27AAACS9910E1Z1", default_credit_days=30, currency="INR"
    )
    cust2 = Customer(
        company_id=c1.id, name="Narmada Wholesale", business_name="Narmada Wholesale Distributors",
        contact_person="Kiran Desai", authorized_email="payables@narmadawholesale.example.com",
        authorized_phone="+91-9825044556", billing_address="Naroda GIDC, Ahmedabad 382330",
        business_reference="24AABCN3312F1Z8", default_credit_days=30, currency="INR"
    )
    cust3 = Customer(
        company_id=c1.id, name="Deccan Auto Parts", business_name="Deccan Auto Parts Pvt Ltd",
        contact_person="Rohan Kulkarni", authorized_email="finance@deccanauto.example.com",
        authorized_phone="+91-9886077889", billing_address="Peenya Industrial Area, Bengaluru 560058",
        business_reference="29AABCD7721H1Z5", default_credit_days=30, currency="INR"
    )
    cust4 = Customer(
        company_id=c1.id, name="Surya Infra", business_name="Surya Infra Contractors",
        contact_person="Deepak Verma", authorized_email="billing@suryainfra.example.com",
        authorized_phone="+91-9811033445", billing_address="Okhla Phase III, New Delhi 110020",
        business_reference="07AABCS5510K1Z3", default_credit_days=15, currency="INR"
    )
    db.add_all([cust1, cust2, cust3, cust4])
    db.flush()

    # Suppliers
    sup1 = Supplier(
        company_id=c1.id, name="Tata Alloy Steels", business_name="Tata Alloy & Precision Steels Ltd",
        contact_person="Manoj Sinha", email="receivables@tataalloy.example.com", phone="+91-9830011220",
        payment_terms_days=30, beneficiary_bank_name="ICICI Bank", beneficiary_account_masked="XXXX-4419",
        beneficiary_ifsc_iban="ICIC0000104", currency="INR"
    )
    sup2 = Supplier(
        company_id=c1.id, name="Western Bearings", business_name="Western Power & Bearings Co.",
        contact_person="Neha Kapoor", email="billing@westernbearings.example.com", phone="+91-9821099887",
        payment_terms_days=15, beneficiary_bank_name="Axis Bank", beneficiary_account_masked="XXXX-7721",
        beneficiary_ifsc_iban="UTIB0000088", currency="INR"
    )
    sup3 = Supplier(
        company_id=c1.id, name="Kaveri Logistics", business_name="Kaveri Freight & Logistics",
        contact_person="Sandeep Reddy", email="accounts@kaverilogistics.example.com", phone="+91-9849055661",
        payment_terms_days=30, beneficiary_bank_name="SBI", beneficiary_account_masked="XXXX-1903",
        beneficiary_ifsc_iban="SBIN0000300", currency="INR"
    )
    db.add_all([sup1, sup2, sup3])
    db.flush()

    # Sales Invoices (including the canonical ₹5,00,000 invoice overdue by 45 days!)
    inv_5l = Invoice(
        company_id=c1.id, invoice_type="sales", invoice_number="INV-1005",
        customer_id=cust1.id, issue_date=today - timedelta(days=75), due_date=today - timedelta(days=45),
        currency="INR", subtotal_amount=Decimal("423728.81"), tax_amount=Decimal("76271.19"),
        total_amount=Decimal("500000.00"), paid_amount=Decimal("0.00"), outstanding_amount=Decimal("500000.00"),
        validation_status="validated", status="open",
        late_fee_clause_text="18% p.a. simple interest after 7 grace days per signed supply agreement.",
        late_fee_contract_agreed=True, late_fee_annual_rate_pct=Decimal("18.0000"), late_fee_grace_days=7,
        notes="CNC Gear Housing Batch — Flagship ₹5,00,000 Overdue Demo Case",
    )
    inv_2 = Invoice(
        company_id=c1.id, invoice_type="sales", invoice_number="INV-1008",
        customer_id=cust2.id, issue_date=today - timedelta(days=48), due_date=today - timedelta(days=18),
        currency="INR", subtotal_amount=Decimal("254237.29"), tax_amount=Decimal("45762.71"),
        total_amount=Decimal("300000.00"), paid_amount=Decimal("100000.00"), outstanding_amount=Decimal("200000.00"),
        validation_status="validated", status="partially_paid",
        notes="Partial payment ₹1,00,000 received earlier",
    )
    inv_3 = Invoice(
        company_id=c1.id, invoice_type="sales", invoice_number="INV-1012",
        customer_id=cust3.id, issue_date=today - timedelta(days=25), due_date=today + timedelta(days=5),
        currency="INR", subtotal_amount=Decimal("338983.05"), tax_amount=Decimal("61016.95"),
        total_amount=Decimal("400000.00"), paid_amount=Decimal("400000.00"), outstanding_amount=Decimal("0.00"),
        validation_status="validated", status="paid",
    )
    inv_4 = Invoice(
        company_id=c1.id, invoice_type="sales", invoice_number="INV-1015",
        customer_id=cust4.id, issue_date=today - timedelta(days=28), due_date=today - timedelta(days=13),
        currency="INR", subtotal_amount=Decimal("152542.37"), tax_amount=Decimal("27457.63"),
        total_amount=Decimal("180000.00"), paid_amount=Decimal("0.00"), outstanding_amount=Decimal("180000.00"),
        validation_status="validated", status="open",
    )
    inv_5 = Invoice(
        company_id=c1.id, invoice_type="sales", invoice_number="INV-1019",
        customer_id=cust1.id, issue_date=today - timedelta(days=5), due_date=today + timedelta(days=25),
        currency="INR", subtotal_amount=Decimal("211864.41"), tax_amount=Decimal("38135.59"),
        total_amount=Decimal("250000.00"), paid_amount=Decimal("0.00"), outstanding_amount=Decimal("250000.00"),
        validation_status="validated", status="open",
    )

    # Purchase Invoices (AP)
    pinv_1 = Invoice(
        company_id=c1.id, invoice_type="purchase", invoice_number="BILL-401",
        supplier_id=sup1.id, issue_date=today - timedelta(days=24), due_date=today + timedelta(days=6),
        currency="INR", subtotal_amount=Decimal("169491.53"), tax_amount=Decimal("30508.47"),
        total_amount=Decimal("200000.00"), paid_amount=Decimal("100000.00"), outstanding_amount=Decimal("100000.00"),
        validation_status="validated", status="partially_paid",
    )
    pinv_2 = Invoice(
        company_id=c1.id, invoice_type="purchase", invoice_number="BILL-409",
        supplier_id=sup2.id, issue_date=today - timedelta(days=12), due_date=today + timedelta(days=3),
        currency="INR", subtotal_amount=Decimal("127118.64"), tax_amount=Decimal("22881.36"),
        total_amount=Decimal("150000.00"), paid_amount=Decimal("0.00"), outstanding_amount=Decimal("150000.00"),
        validation_status="validated", status="open",
    )
    pinv_3 = Invoice(
        company_id=c1.id, invoice_type="purchase", invoice_number="BILL-412",
        supplier_id=sup3.id, issue_date=today - timedelta(days=35), due_date=today - timedelta(days=5),
        currency="INR", subtotal_amount=Decimal("42372.88"), tax_amount=Decimal("7627.12"),
        total_amount=Decimal("50000.00"), paid_amount=Decimal("50000.00"), outstanding_amount=Decimal("0.00"),
        validation_status="validated", status="paid",
    )

    db.add_all([inv_5l, inv_2, inv_3, inv_4, inv_5, pinv_1, pinv_2, pinv_3])
    db.flush()

    for inv in [inv_5l, inv_2, inv_3, inv_4, inv_5, pinv_1, pinv_2, pinv_3]:
        EventBus.emit(
            db,
            company_id=c1.id,
            event_name="invoice.validated",
            source_module="finance",
            entity_type="invoice",
            entity_id=inv.id,
            payload={"invoice_number": inv.invoice_number},
            user_id=owner.id,
        )

    # Reminder schedules
    db.add_all([
        ReminderSchedule(company_id=c1.id, name="3 Days Before Due", trigger_offset_days=-3, channel="email", require_approval=True),
        ReminderSchedule(company_id=c1.id, name="7 Days Overdue Follow-Up", trigger_offset_days=7, channel="whatsapp", require_approval=True),
        ReminderSchedule(company_id=c1.id, name="30 Days Escalation Notice", trigger_offset_days=30, channel="email", require_approval=True),
    ])

    # Run monitoring sweep so INV-1005 gets overdue_31_60 bucket
    db.flush()
    run_due_date_monitoring_sweep(db, company_id=c1.id)

    case_5l = db.scalar(select(RecoveryCase).where(RecoveryCase.invoice_id == inv_5l.id))
    if case_5l:
        rem_draft = ReminderLog(
            company_id=c1.id,
            recovery_case_id=case_5l.id,
            invoice_id=inv_5l.id,
            customer_id=cust1.id,
            channel="email",
            recipient=cust1.authorized_email,
            subject="Payment Reminder: Invoice INV-1005 (₹5,00,000.00) - 45 Days Overdue",
            body=(
                "Dear Arjun Mehta,\n\n"
                "Our records indicate that invoice INV-1005 for ₹5,00,000.00, originally due 45 days ago, remains outstanding.\n\n"
                "We request you to arrange payment at your earliest convenience or propose a payment schedule.\n\n"
                "Regards,\nBharat Precision Components Finance Team"
            ),
            approval_status="pending_approval",
        )
        db.add(rem_draft)
        db.flush()
        db.add(
            ApprovalRequest(
                company_id=c1.id,
                request_type="reminder_send",
                entity_type="reminder_log",
                entity_id=rem_draft.id,
                title="Approve EMAIL Reminder: INV-1005",
                summary="Send overdue reminder to Shakti Heavy Engineering Ltd for ₹5,00,000.00 (45d overdue)",
                amount=Decimal("500000.00"),
                requested_by_agent="AI Payment Reminder Agent",
            )
        )

        # Sample negotiation proposal
        pc = PaymentCommitment(
            company_id=c1.id,
            recovery_case_id=case_5l.id,
            invoice_id=inv_5l.id,
            customer_id=cust1.id,
            proposed_by="customer",
            installments_json=[
                {"due_date": (today + timedelta(days=5)).isoformat(), "amount": "200000.00"},
                {"due_date": (today + timedelta(days=30)).isoformat(), "amount": "300000.00"},
            ],
            total_committed_amount=Decimal("500000.00"),
            customer_message="We cannot pay ₹5 lakh immediately. Can we pay ₹2 lakh in 5 days and ₹3 lakh next month?",
            ai_summary="Customer proposed 2 installments totaling ₹5,00,000.00 covering full balance. Ready for Owner review.",
            status="pending_owner_review",
            next_due_date=today + timedelta(days=5),
        )
        db.add(pc)
        db.flush()
        db.add(
            ApprovalRequest(
                company_id=c1.id,
                request_type="commitment_accept",
                entity_type="payment_commitment",
                entity_id=pc.id,
                title="Review Payment Plan: INV-1005",
                summary=pc.ai_summary,
                amount=Decimal("500000.00"),
                requested_by_agent="AI Negotiation Agent",
            )
        )

    # Bank Transactions ready for Reconciliation (including ₹5,00,000 suggested match for INV-1005!)
    db.add_all([
        BankTransaction(
            company_id=c1.id,
            bank_account_id=bank1.id,
            external_tx_id="HDFC-NEFT-99012",
            tx_date=today,
            direction="credit",
            amount=Decimal("500000.00"),
            currency="INR",
            counterparty_name="Shakti Heavy Engineering Ltd",
            description="NEFT CR SHAKTI HEAVY INV-1005",
            reference="UTR99012SHAKTI",
            reconciliation_status="suggested",
            suggested_invoice_id=inv_5l.id,
            confidence_score=95,
        ),
        BankTransaction(
            company_id=c1.id,
            bank_account_id=bank1.id,
            external_tx_id="HDFC-RTGS-99018",
            tx_date=today - timedelta(days=1),
            direction="credit",
            amount=Decimal("100000.00"),
            currency="INR",
            counterparty_name="Narmada Wholesale Distributors",
            description="RTGS PARTIAL NARMADA INV-1008",
            reference="UTR99018NARMADA",
            reconciliation_status="suggested",
            suggested_invoice_id=inv_2.id,
            confidence_score=80,
        ),
    ])

    # Expenses
    db.add_all([
        Expense(company_id=c1.id, category_name="Rent", vendor_name="MIDC Industrial Estates", bill_number="RENT-DEC", expense_date=today - timedelta(days=9), amount=Decimal("65000.00"), tax_amount=Decimal("11700.00"), currency="INR"),
        Expense(company_id=c1.id, category_name="Electricity", vendor_name="MSEDCL Industrial Power", bill_number="PWR-1104", expense_date=today - timedelta(days=6), amount=Decimal("38500.00"), tax_amount=Decimal("0.00"), currency="INR", is_unusual=True),
        Expense(company_id=c1.id, category_name="Raw Materials", vendor_name="Bharat Castings Corp", bill_number="RM-882", expense_date=today - timedelta(days=12), amount=Decimal("112000.00"), tax_amount=Decimal("20160.00"), currency="INR"),
        Expense(company_id=c1.id, category_name="Software Subscriptions", vendor_name="Cloud & ERP Tools", bill_number="SAAS-209", expense_date=today - timedelta(days=4), amount=Decimal("14500.00"), tax_amount=Decimal("2610.00"), currency="INR"),
        Expense(company_id=c1.id, category_name="Transport", vendor_name="Western Highway Carriers", bill_number="TRN-441", expense_date=today - timedelta(days=2), amount=Decimal("28000.00"), tax_amount=Decimal("1400.00"), currency="INR"),
    ])

    # Tax Records (India GST)
    db.add_all([
        TaxRecord(
            company_id=c1.id, jurisdiction="IN", tax_type="GST (GSTR-3B)",
            period_label=today.strftime("%Y-%m"), output_tax=Decimal("248644.07"),
            input_tax_credit=Decimal("94170.00"), net_liability=Decimal("154474.07"),
            filing_due_date=today + timedelta(days=10), status="estimated", missing_docs_count=1,
        )
    ])

    # Employees & Payroll
    emp1 = Employee(company_id=c1.id, employee_code="EMP-001", full_name="Ramesh Deshmukh", department="Production", designation="Plant Supervisor", base_salary=Decimal("45000.00"), allowances=Decimal("8000.00"), deductions=Decimal("3200.00"), currency="INR")
    emp2 = Employee(company_id=c1.id, employee_code="EMP-002", full_name="Sneha Kulkarni", department="Quality", designation="QA Engineer", base_salary=Decimal("38000.00"), allowances=Decimal("6000.00"), deductions=Decimal("2600.00"), currency="INR")
    emp3 = Employee(company_id=c1.id, employee_code="EMP-003", full_name="Amitabh Verma", department="Sales", designation="Account Lead", base_salary=Decimal("52000.00"), allowances=Decimal("10000.00"), deductions=Decimal("4200.00"), currency="INR")
    db.add_all([emp1, emp2, emp3])
    db.flush()

    for emp in [emp1, emp2, emp3]:
        db.add(
            PayrollRecord(
                company_id=c1.id, employee_id=emp.id, period_label=today.strftime("%Y-%m"),
                gross_salary=emp.base_salary, allowances=emp.allowances, deductions=emp.deductions,
                net_payable=emp.base_salary + emp.allowances - emp.deductions,
                currency="INR", payment_status="pending",
            )
        )

    create_notification(
        db,
        company_id=c1.id,
        module="recovery",
        severity="warning",
        title="INV-1005 (₹5,00,000) Overdue by 45 Days",
        message="AI Recovery prepared an email reminder & detected a matching ₹5,00,000 NEFT deposit in Bank Reconciliation.",
        entity_type="invoice",
        entity_id=inv_5l.id,
    )

    # =========================================================================
    # TENANT 2: Al Noor Horizon Trading LLC (UAE Expansion Demo, AED, VAT)
    # =========================================================================
    c2 = Company(
        name="Al Noor Horizon Trading LLC",
        registration_number="CN-4029182",
        tax_id="100492817200003",
        industry="Wholesale Distribution",
        country="AE",
        currency="AED",
        financial_year_start_month=1,
        tax_regime="UAE VAT (5%)",
    )
    db.add(c2)
    db.flush()
    roles2 = provision_company_roles(db, c2.id)
    db.add(
        User(
            company_id=c2.id,
            role_id=roles2[RoleCode.OWNER.value].id,
            full_name="Tariq Al Mansoori",
            email="owner@alnoor.ae",
            password_hash=demo_pw,
        )
    )
    db.add(
        BankAccount(
            company_id=c2.id,
            account_name="Emirates NBD Operating (Sandbox)",
            bank_name="Emirates NBD",
            account_number_masked="XXXX-5510",
            currency="AED",
            opening_balance=Decimal("185000.00"),
            verified_balance=Decimal("185000.00"),
            is_primary=True,
        )
    )

    db.commit()
