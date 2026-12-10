import csv
import io
from datetime import date, timedelta
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.core.rbac import PermissionCode
from app.models.finance import Expense, PayrollRecord, TaxRecord
from app.models.invoices import Invoice
from app.models.parties import Customer, Employee, Supplier
from app.schemas.common import EmployeeCreateRequest, ExpenseCreateRequest, PayrollRunRequest
from app.services.event_bus import EventBus
from app.services.ledger import compute_aging_bucket, compute_company_financial_snapshot, d, post_ledger_entry, record_audit
from app.services.orchestrator import CentralFinanceOrchestrator

router = APIRouter(prefix="/api/finance", tags=["Module 2: AI Financial Operations"])


@router.get("/dashboard")
def finance_dashboard(
    ctx: AuthContext = Depends(require_permission(PermissionCode.FINANCE_DASHBOARD_VIEW.value)),
    db: Session = Depends(get_db),
):
    snap = compute_company_financial_snapshot(db, ctx.company.id)
    customers_count = len(db.scalars(select(Customer.id).where(Customer.company_id == ctx.company.id, Customer.is_deleted.is_(False))).all())
    suppliers_count = len(db.scalars(select(Supplier.id).where(Supplier.company_id == ctx.company.id, Supplier.is_deleted.is_(False))).all())
    taxes = db.scalars(select(TaxRecord).where(TaxRecord.company_id == ctx.company.id)).all()
    tax_liability = sum((d(t.net_liability) for t in taxes if t.status != "filed"), Decimal("0.00"))
    payroll_pending = sum(
        (d(p.net_payable) for p in db.scalars(select(PayrollRecord).where(PayrollRecord.company_id == ctx.company.id, PayrollRecord.payment_status != "paid")).all()),
        Decimal("0.00"),
    )
    forecast_30 = CentralFinanceOrchestrator.build_cashflow_forecast(db, ctx.company.id, ctx.company.currency, 30)
    return {
        "currency": ctx.company.currency,
        "total_customers": customers_count,
        "total_suppliers": suppliers_count,
        "tax_liability_pending": str(tax_liability),
        "payroll_obligations_pending": str(payroll_pending),
        "forecast_30d": forecast_30,
        **snap,
    }


@router.get("/accounts-receivable")
def get_accounts_receivable(
    ctx: AuthContext = Depends(require_permission(PermissionCode.FINANCE_DASHBOARD_VIEW.value)),
    db: Session = Depends(get_db),
):
    customers = db.scalars(select(Customer).where(Customer.company_id == ctx.company.id, Customer.is_deleted.is_(False))).all()
    invoices = db.scalars(
        select(Invoice).where(
            Invoice.company_id == ctx.company.id,
            Invoice.invoice_type == "sales",
            Invoice.validation_status == "validated",
            Invoice.is_deleted.is_(False),
        )
    ).all()
    today = date.today()
    by_customer = {}
    for c in customers:
        by_customer[c.id] = {
            "customer_id": c.id,
            "customer_name": c.business_name,
            "total_invoiced": Decimal("0.00"),
            "paid": Decimal("0.00"),
            "outstanding": Decimal("0.00"),
            "overdue": Decimal("0.00"),
            "invoice_count": 0,
        }
    for inv in invoices:
        if inv.customer_id not in by_customer:
            continue
        row = by_customer[inv.customer_id]
        row["invoice_count"] += 1
        row["total_invoiced"] += d(inv.total_amount)
        row["paid"] += d(inv.paid_amount)
        row["outstanding"] += d(inv.outstanding_amount)
        if d(inv.outstanding_amount) > Decimal("0.00") and inv.due_date < today:
            row["overdue"] += d(inv.outstanding_amount)

    return [
        {
            "customer_id": r["customer_id"],
            "customer_name": r["customer_name"],
            "invoice_count": r["invoice_count"],
            "total_invoiced": str(r["total_invoiced"]),
            "paid": str(r["paid"]),
            "outstanding": str(r["outstanding"]),
            "overdue": str(r["overdue"]),
        }
        for r in by_customer.values()
    ]


@router.get("/accounts-payable")
def get_accounts_payable(
    ctx: AuthContext = Depends(require_permission(PermissionCode.PURCHASE_INVOICES_VIEW.value)),
    db: Session = Depends(get_db),
):
    suppliers = {s.id: s for s in db.scalars(select(Supplier).where(Supplier.company_id == ctx.company.id, Supplier.is_deleted.is_(False))).all()}
    invoices = db.scalars(
        select(Invoice).where(
            Invoice.company_id == ctx.company.id,
            Invoice.invoice_type == "purchase",
            Invoice.validation_status == "validated",
            Invoice.is_deleted.is_(False),
        ).order_by(Invoice.due_date.asc())
    ).all()
    today = date.today()
    return [
        {
            "invoice_id": inv.id,
            "invoice_number": inv.invoice_number,
            "supplier_id": inv.supplier_id,
            "supplier_name": suppliers[inv.supplier_id].business_name if inv.supplier_id in suppliers else "Supplier",
            "due_date": inv.due_date.isoformat(),
            "days_until_due": (inv.due_date - today).days,
            "total_amount": str(inv.total_amount),
            "paid_amount": str(inv.paid_amount),
            "remaining_payable": str(inv.outstanding_amount),
            "status": inv.status,
            "due_soon_alert": d(inv.outstanding_amount) > Decimal("0.00") and (inv.due_date - today).days <= 7,
        }
        for inv in invoices
    ]


@router.get("/expenses")
def list_expenses(
    ctx: AuthContext = Depends(require_permission(PermissionCode.EXPENSES_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(Expense).where(Expense.company_id == ctx.company.id).order_by(Expense.expense_date.desc())).all()
    by_cat: dict[str, Decimal] = {}
    for e in rows:
        by_cat[e.category_name] = by_cat.get(e.category_name, Decimal("0.00")) + d(e.amount)
    return {
        "total_expenses": str(sum(by_cat.values(), Decimal("0.00"))),
        "category_breakdown": [{"category": k, "amount": str(v)} for k, v in sorted(by_cat.items(), key=lambda x: x[1], reverse=True)],
        "items": [
            {
                "id": e.id,
                "category_name": e.category_name,
                "vendor_name": e.vendor_name,
                "bill_number": e.bill_number,
                "expense_date": e.expense_date.isoformat(),
                "amount": str(e.amount),
                "tax_amount": str(e.tax_amount),
                "currency": e.currency,
                "is_unusual": e.is_unusual,
                "is_duplicate_flag": e.is_duplicate_flag,
                "status": e.status,
            }
            for e in rows
        ],
    }


@router.post("/expenses", status_code=201)
def create_expense(
    payload: ExpenseCreateRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.EXPENSES_WRITE.value)),
    db: Session = Depends(get_db),
):
    existing = db.scalars(select(Expense).where(Expense.company_id == ctx.company.id, Expense.category_name == payload.category_name)).all()
    avg_cat = (
        sum((d(e.amount) for e in existing), Decimal("0.00")) / Decimal(len(existing))
        if existing
        else Decimal("0.00")
    )
    is_unusual = bool(avg_cat > Decimal("0.00") and d(payload.amount) > avg_cat * Decimal("2.0"))
    is_dup = any(
        e.vendor_name.lower() == payload.vendor_name.lower()
        and d(e.amount) == d(payload.amount)
        and abs((e.expense_date - payload.expense_date).days) <= 2
        for e in existing
    )

    exp = Expense(
        company_id=ctx.company.id,
        category_name=payload.category_name,
        vendor_name=payload.vendor_name,
        bill_number=payload.bill_number,
        expense_date=payload.expense_date,
        amount=d(payload.amount),
        tax_amount=d(payload.tax_amount),
        currency=ctx.company.currency,
        is_unusual=is_unusual,
        is_duplicate_flag=is_dup,
        notes=payload.notes,
    )
    db.add(exp)
    db.flush()
    post_ledger_entry(
        db,
        company_id=ctx.company.id,
        entry_date=payload.expense_date,
        account_code="EXPENSE",
        entry_type="debit",
        amount=payload.amount,
        currency=ctx.company.currency,
        reference_type="expense",
        reference_id=exp.id,
        description=f"{payload.category_name} - {payload.vendor_name}",
        user_id=ctx.user.id,
    )
    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="expense.created",
        entity_type="expense",
        entity_id=exp.id,
        details={"amount": str(exp.amount), "unusual": is_unusual, "duplicate_flag": is_dup},
    )
    db.commit()
    return {"id": exp.id, "is_unusual": is_unusual, "is_duplicate_flag": is_dup}


@router.get("/cashflow")
def get_cashflow_forecasts(
    ctx: AuthContext = Depends(require_permission(PermissionCode.CASHFLOW_VIEW.value)),
    db: Session = Depends(get_db),
):
    horizons = [
        CentralFinanceOrchestrator.build_cashflow_forecast(db, ctx.company.id, ctx.company.currency, h)
        for h in (7, 30, 60, 90)
    ]
    if any(h["risk_flag"] for h in horizons[:2]):
        EventBus.emit(
            db,
            company_id=ctx.company.id,
            event_name="cashflow.risk_detected",
            source_module="finance",
            entity_type="cashflow",
            entity_id=ctx.company.id,
            payload={"summary": "Projected 30-day cash balance drops below threshold; review overdue AR and upcoming AP."},
        )
        db.commit()
    return {"currency": ctx.company.currency, "forecasts": horizons}


@router.get("/tax")
def get_tax_records(
    ctx: AuthContext = Depends(require_permission(PermissionCode.TAX_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(TaxRecord).where(TaxRecord.company_id == ctx.company.id).order_by(TaxRecord.filing_due_date.asc())).all()
    # Also compute deterministic tax from validated invoices
    sales_tax = sum(
        (
            d(i.tax_amount)
            for i in db.scalars(
                select(Invoice).where(Invoice.company_id == ctx.company.id, Invoice.invoice_type == "sales", Invoice.validation_status == "validated")
            ).all()
        ),
        Decimal("0.00"),
    )
    purchase_tax = sum(
        (
            d(i.tax_amount)
            for i in db.scalars(
                select(Invoice).where(Invoice.company_id == ctx.company.id, Invoice.invoice_type == "purchase", Invoice.validation_status == "validated")
            ).all()
        ),
        Decimal("0.00"),
    )
    return {
        "regime": ctx.company.tax_regime,
        "jurisdiction": ctx.company.country,
        "computed_output_tax": str(sales_tax),
        "computed_input_credit": str(purchase_tax),
        "computed_net_estimated": str(max(Decimal("0.00"), sales_tax - purchase_tax)),
        "disclaimer": "Deterministic estimate from recorded invoices. Obtain professional CA/tax review before filing.",
        "records": [
            {
                "id": t.id,
                "jurisdiction": t.jurisdiction,
                "tax_type": t.tax_type,
                "period_label": t.period_label,
                "output_tax": str(t.output_tax),
                "input_tax_credit": str(t.input_tax_credit),
                "net_liability": str(t.net_liability),
                "filing_due_date": t.filing_due_date.isoformat(),
                "status": t.status,
                "missing_docs_count": t.missing_docs_count,
            }
            for t in rows
        ],
    }


@router.get("/employees")
def list_employees(
    ctx: AuthContext = Depends(require_permission(PermissionCode.EMPLOYEES_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(Employee).where(Employee.company_id == ctx.company.id, Employee.is_deleted.is_(False))).all()
    return [
        {
            "id": e.id,
            "employee_code": e.employee_code,
            "full_name": e.full_name,
            "department": e.department,
            "designation": e.designation,
            "base_salary": str(e.base_salary),
            "allowances": str(e.allowances),
            "deductions": str(e.deductions),
            "net_monthly": str(d(e.base_salary) + d(e.allowances) - d(e.deductions)),
            "status": e.status,
        }
        for e in rows
    ]


@router.post("/employees", status_code=201)
def create_employee(
    payload: EmployeeCreateRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.EMPLOYEES_WRITE.value)),
    db: Session = Depends(get_db),
):
    emp = Employee(company_id=ctx.company.id, currency=ctx.company.currency, **payload.model_dump())
    db.add(emp)
    db.commit()
    return {"id": emp.id, "full_name": emp.full_name}


@router.get("/payroll")
def list_payroll(
    ctx: AuthContext = Depends(require_permission(PermissionCode.PAYROLL_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(PayrollRecord).where(PayrollRecord.company_id == ctx.company.id).order_by(PayrollRecord.period_label.desc())).all()
    emps = {e.id: e for e in db.scalars(select(Employee).where(Employee.company_id == ctx.company.id)).all()}
    return [
        {
            "id": p.id,
            "employee_id": p.employee_id,
            "employee_name": emps[p.employee_id].full_name if p.employee_id in emps else "",
            "department": emps[p.employee_id].department if p.employee_id in emps else "",
            "period_label": p.period_label,
            "gross_salary": str(p.gross_salary),
            "allowances": str(p.allowances),
            "deductions": str(p.deductions),
            "net_payable": str(p.net_payable),
            "payment_status": p.payment_status,
            "paid_on": p.paid_on.isoformat() if p.paid_on else None,
        }
        for p in rows
    ]


@router.post("/payroll/run", status_code=201)
def generate_payroll_period(
    payload: PayrollRunRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.PAYROLL_WRITE.value)),
    db: Session = Depends(get_db),
):
    emps = db.scalars(select(Employee).where(Employee.company_id == ctx.company.id, Employee.status == "active")).all()
    created = 0
    for e in emps:
        existing = db.scalar(
            select(PayrollRecord).where(
                PayrollRecord.company_id == ctx.company.id,
                PayrollRecord.employee_id == e.id,
                PayrollRecord.period_label == payload.period_label,
            )
        )
        if existing:
            continue
        net = max(Decimal("0.00"), d(e.base_salary) + d(e.allowances) - d(e.deductions))
        db.add(
            PayrollRecord(
                company_id=ctx.company.id,
                employee_id=e.id,
                period_label=payload.period_label,
                gross_salary=d(e.base_salary),
                allowances=d(e.allowances),
                deductions=d(e.deductions),
                net_payable=net,
                currency=ctx.company.currency,
                payment_status="pending",
            )
        )
        created += 1
    db.commit()
    return {"period_label": payload.period_label, "records_created": created}


@router.get("/reports")
def get_financial_reports(
    ctx: AuthContext = Depends(require_permission(PermissionCode.REPORTS_VIEW.value)),
    db: Session = Depends(get_db),
):
    snap = compute_company_financial_snapshot(db, ctx.company.id)
    sales_invs = db.scalars(
        select(Invoice).where(Invoice.company_id == ctx.company.id, Invoice.invoice_type == "sales", Invoice.validation_status == "validated")
    ).all()
    purchase_invs = db.scalars(
        select(Invoice).where(Invoice.company_id == ctx.company.id, Invoice.invoice_type == "purchase", Invoice.validation_status == "validated")
    ).all()
    expenses = db.scalars(select(Expense).where(Expense.company_id == ctx.company.id)).all()
    payroll = db.scalars(select(PayrollRecord).where(PayrollRecord.company_id == ctx.company.id)).all()

    revenue = sum((d(i.subtotal_amount) for i in sales_invs), Decimal("0.00"))
    cogs_ap = sum((d(i.subtotal_amount) for i in purchase_invs), Decimal("0.00"))
    opex = sum((d(e.amount) for e in expenses), Decimal("0.00"))
    payroll_cost = sum((d(p.net_payable) for p in payroll), Decimal("0.00"))
    net_profit = revenue - cogs_ap - opex - payroll_cost

    return {
        "currency": ctx.company.currency,
        "pnl": {
            "recognized_revenue": str(revenue),
            "purchase_costs": str(cogs_ap),
            "operating_expenses": str(opex),
            "payroll_expenses": str(payroll_cost),
            "net_operating_profit": str(net_profit),
        },
        "balance_snapshot": {
            "verified_cash": snap["cash_balance"],
            "accounts_receivable": snap["accounts_receivable"],
            "accounts_payable": snap["accounts_payable"],
        },
        "snapshot": snap,
    }


@router.get("/reports/aging")
def get_aging_reports(
    ctx: AuthContext = Depends(require_permission(PermissionCode.REPORTS_VIEW.value)),
    db: Session = Depends(get_db),
):
    invoices = db.scalars(
        select(Invoice).where(
            Invoice.company_id == ctx.company.id,
            Invoice.validation_status == "validated",
            Invoice.is_deleted.is_(False),
        )
    ).all()
    customers = {c.id: c.business_name for c in db.scalars(select(Customer).where(Customer.company_id == ctx.company.id)).all()}
    suppliers = {s.id: s.business_name for s in db.scalars(select(Supplier).where(Supplier.company_id == ctx.company.id)).all()}

    ar_buckets: dict[str, Decimal] = {}
    ap_buckets: dict[str, Decimal] = {}
    for inv in invoices:
        bucket, _ = compute_aging_bucket(inv)
        amt = d(inv.outstanding_amount)
        if inv.invoice_type == "sales":
            ar_buckets[bucket] = ar_buckets.get(bucket, Decimal("0.00")) + amt
        else:
            ap_buckets[bucket] = ap_buckets.get(bucket, Decimal("0.00")) + amt

    return {
        "currency": ctx.company.currency,
        "ar_aging": [{"bucket": k, "amount": str(v)} for k, v in ar_buckets.items()],
        "ap_aging": [{"bucket": k, "amount": str(v)} for k, v in ap_buckets.items()],
        "customer_count": len(customers),
        "supplier_count": len(suppliers),
    }


@router.get("/reports/export")
def export_reports_csv(
    ctx: AuthContext = Depends(require_permission(PermissionCode.REPORTS_VIEW.value)),
    db: Session = Depends(get_db),
):
    invoices = db.scalars(
        select(Invoice).where(Invoice.company_id == ctx.company.id, Invoice.validation_status == "validated")
    ).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Invoice Number", "Type", "Issue Date", "Due Date", "Total", "Paid", "Outstanding", "Status"])
    for i in invoices:
        writer.writerow([i.invoice_number, i.invoice_type, i.issue_date, i.due_date, i.total_amount, i.paid_amount, i.outstanding_amount, i.status])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=ai_financeos_report.csv"},
    )
