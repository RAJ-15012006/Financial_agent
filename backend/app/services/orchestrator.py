import json
from datetime import date, timedelta
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.rbac import PermissionCode
from app.models.finance import Expense, PayrollRecord, TaxRecord
from app.models.invoices import Invoice
from app.models.parties import Customer, Supplier
from app.services.ledger import compute_company_financial_snapshot, d


def format_currency(amount: str | Decimal, currency: str = "INR") -> str:
    val = d(amount)
    if currency == "INR":
        # Indian numbering system formatting (e.g., 5,00,000.00)
        s = f"{val:.2f}"
        whole, dec = s.split(".")
        neg = whole.startswith("-")
        if neg:
            whole = whole[1:]
        if len(whole) > 3:
            last3 = whole[-3:]
            rest = whole[:-3]
            groups = []
            while len(rest) > 2:
                groups.insert(0, rest[-2:])
                rest = rest[:-2]
            if rest:
                groups.insert(0, rest)
            formatted = ",".join(groups) + "," + last3
        else:
            formatted = whole
        return f"{'-' if neg else ''}₹{formatted}.{dec}"
    symbol = {"AED": "AED ", "EUR": "€", "USD": "$"}.get(currency, f"{currency} ")
    return f"{symbol}{val:,.2f}"


class CentralFinanceOrchestrator:
    """
    Coordinates Module 1 (AI Recovery) and Module 2 (AI Finance) using verified database tools.
    Enforces RBAC permissions and prevents unauthorized actions.
    """

    @staticmethod
    def generate_reminder_draft(invoice: Invoice, customer: Customer, days_overdue: int) -> dict:
        due_str = invoice.due_date.strftime("%d %B %Y")
        amt_str = format_currency(invoice.outstanding_amount, invoice.currency)
        if days_overdue > 0:
            subject = f"Payment Reminder: Invoice {invoice.invoice_number} ({amt_str}) - {days_overdue} Days Overdue"
            body = (
                f"Dear {customer.contact_person or customer.name},\n\n"
                f"Our records indicate that invoice {invoice.invoice_number} for {amt_str}, "
                f"originally due on {due_str} (currently {days_overdue} days overdue), remains outstanding.\n\n"
                f"We kindly request you to arrange payment at your earliest convenience or share a proposed payment schedule.\n\n"
                f"Please contact our finance department if payment has already been made or if you need any clarification.\n\n"
                f"Regards,\nAccounts Receivable Team"
            )
        else:
            subject = f"Upcoming Payment Notice: Invoice {invoice.invoice_number} ({amt_str})"
            body = (
                f"Dear {customer.contact_person or customer.name},\n\n"
                f"This is a polite reminder that invoice {invoice.invoice_number} for {amt_str} is due on {due_str}.\n\n"
                f"Thank you for your continued business."
            )
        return {"subject": subject, "body": body}

    @staticmethod
    def evaluate_negotiation_proposal(
        invoice: Invoice,
        installments: list[dict],
        customer_message: str | None = None,
    ) -> dict:
        outstanding = d(invoice.outstanding_amount)
        total_proposed = sum((d(item.get("amount", "0")) for item in installments), Decimal("0.00"))
        diff = outstanding - total_proposed
        amt_fmt = format_currency(total_proposed, invoice.currency)
        out_fmt = format_currency(outstanding, invoice.currency)

        if diff > Decimal("0.00"):
            summary = (
                f"Customer proposed {len(installments)} installment(s) totaling {amt_fmt} against "
                f"outstanding balance {out_fmt} (shortfall of {format_currency(diff, invoice.currency)}). "
                "Prepared for Finance Owner review — AI cannot waive the remaining balance."
            )
        else:
            summary = (
                f"Customer proposed {len(installments)} installment(s) totaling {amt_fmt}, covering the full "
                f"outstanding balance of {out_fmt}. Ready for Finance Owner approval."
            )
        return {
            "total_committed_amount": str(total_proposed),
            "ai_summary": summary,
            "requires_human_approval": True,
        }

    @staticmethod
    def build_cashflow_forecast(db: Session, company_id: str, currency: str, horizon_days: int = 30) -> dict:
        snapshot = compute_company_financial_snapshot(db, company_id)
        starting_cash = d(snapshot["cash_balance"])
        today = date.today()
        horizon_end = today + timedelta(days=horizon_days)

        # Expected customer inflows (weighted conservatively for overdue invoices)
        sales_open = db.scalars(
            select(Invoice).where(
                Invoice.company_id == company_id,
                Invoice.invoice_type == "sales",
                Invoice.validation_status == "validated",
                Invoice.status.in_(["open", "partially_paid"]),
                Invoice.is_deleted.is_(False),
            )
        ).all()

        expected_inflows = Decimal("0.00")
        overdue_count = 0
        for inv in sales_open:
            out = d(inv.outstanding_amount)
            if inv.due_date <= horizon_end:
                if inv.due_date < today:
                    overdue_count += 1
                    expected_inflows += (out * Decimal("0.65")).quantize(Decimal("0.01"))
                else:
                    expected_inflows += (out * Decimal("0.90")).quantize(Decimal("0.01"))

        # Upcoming supplier outflows
        ap_open = db.scalars(
            select(Invoice).where(
                Invoice.company_id == company_id,
                Invoice.invoice_type == "purchase",
                Invoice.validation_status == "validated",
                Invoice.status.in_(["open", "partially_paid"]),
                Invoice.is_deleted.is_(False),
            )
        ).all()
        supplier_outflows = sum(
            (d(inv.outstanding_amount) for inv in ap_open if inv.due_date <= horizon_end),
            Decimal("0.00"),
        )

        # Pending payroll + tax obligations
        payroll_out = sum(
            (
                d(p.net_payable)
                for p in db.scalars(
                    select(PayrollRecord).where(
                        PayrollRecord.company_id == company_id,
                        PayrollRecord.payment_status != "paid",
                    )
                ).all()
            ),
            Decimal("0.00"),
        )
        tax_out = sum(
            (
                d(t.net_liability)
                for t in db.scalars(
                    select(TaxRecord).where(
                        TaxRecord.company_id == company_id,
                        TaxRecord.status != "filed",
                        TaxRecord.filing_due_date <= horizon_end,
                    )
                ).all()
            ),
            Decimal("0.00"),
        )

        # Monthly opex prorated
        expenses_30d = sum(
            (
                d(e.amount)
                for e in db.scalars(
                    select(Expense).where(
                        Expense.company_id == company_id,
                        Expense.expense_date >= today - timedelta(days=30),
                    )
                ).all()
            ),
            Decimal("0.00"),
        )
        prorated_opex = (expenses_30d * Decimal(horizon_days) / Decimal("30")).quantize(Decimal("0.01"))

        total_outflows = supplier_outflows + (payroll_out if horizon_days >= 15 else Decimal("0.00")) + tax_out + prorated_opex
        projected_cash = starting_cash + expected_inflows - total_outflows
        risk_flag = projected_cash < Decimal("200000.00")

        confidence = "high" if horizon_days <= 7 else ("medium" if horizon_days <= 30 else "low")
        recommendations = []
        if overdue_count > 0:
            recommendations.append(f"Follow up on {overdue_count} overdue customer invoice(s) via AI Recovery.")
        if supplier_outflows > Decimal("0.00"):
            recommendations.append("Review upcoming supplier payment schedules and batch approvals.")
        if risk_flag:
            recommendations.append("Review discretionary spending to maintain a healthy cash buffer.")

        return {
            "horizon_days": horizon_days,
            "starting_cash": str(starting_cash),
            "expected_inflows": str(expected_inflows),
            "expected_outflows": str(total_outflows),
            "breakdown": {
                "supplier_payables": str(supplier_outflows),
                "payroll_commitments": str(payroll_out if horizon_days >= 15 else Decimal("0.00")),
                "tax_obligations": str(tax_out),
                "prorated_operating_expenses": str(prorated_opex),
            },
            "projected_ending_cash": str(projected_cash),
            "confidence_level": confidence,
            "risk_flag": risk_flag,
            "disclaimer": "Projection based on recorded obligations & weighted receivables; not a guaranteed balance.",
            "recommendations": recommendations,
            "currency": currency,
        }

    @staticmethod
    def answer_user_query(
        db: Session,
        *,
        company_id: str,
        currency: str,
        user_permissions: set[str],
        prompt: str,
    ) -> dict:
        """
        Handles Unified AI Assistant queries using live, tenant-scoped DB queries.
        Respects strict RBAC boundaries (e.g., HR_LIMITED cannot query company cash or AR/AP).
        If OPENAI_API_KEY is set, enriches natural-language synthesis while keeping all numbers 100% DB-grounded.
        """
        q = prompt.lower().strip()
        tool_calls = []
        proposed_action = None

        can_view_finance = PermissionCode.FINANCE_DASHBOARD_VIEW.value in user_permissions
        can_view_recovery = PermissionCode.RECOVERY_VIEW.value in user_permissions
        can_view_payroll = PermissionCode.PAYROLL_VIEW.value in user_permissions

        # 1) Grounded data lookup based on intent + RBAC
        facts: dict = {}

        if any(k in q for k in ["overdue", "owe", "debtor", "reminder", "recovery", "30 days"]):
            if not can_view_recovery and not can_view_finance:
                return {
                    "reply": "Access denied: your current role does not have permission to view Accounts Receivable or Money Recovery records.",
                    "tool_calls": [{"tool": "rbac_guard", "status": "blocked"}],
                    "proposed_action": None,
                }
            today = date.today()
            sales_open = db.scalars(
                select(Invoice).where(
                    Invoice.company_id == company_id,
                    Invoice.invoice_type == "sales",
                    Invoice.validation_status == "validated",
                    Invoice.status.in_(["open", "partially_paid", "disputed"]),
                    Invoice.is_deleted.is_(False),
                )
            ).all()
            customers = {
                c.id: c
                for c in db.scalars(select(Customer).where(Customer.company_id == company_id)).all()
            }
            overdue_list = []
            customer_totals: dict[str, Decimal] = {}
            for inv in sales_open:
                out = d(inv.outstanding_amount)
                if inv.customer_id:
                    customer_totals[inv.customer_id] = customer_totals.get(inv.customer_id, Decimal("0.00")) + out
                days_over = (today - inv.due_date).days
                if days_over > 0:
                    overdue_list.append(
                        {
                            "invoice_id": inv.id,
                            "invoice_number": inv.invoice_number,
                            "customer": customers.get(inv.customer_id).business_name if inv.customer_id in customers else "Unknown",
                            "outstanding": format_currency(out, inv.currency),
                            "days_overdue": days_over,
                            "disputed": inv.is_disputed,
                        }
                    )
            overdue_list.sort(key=lambda x: x["days_overdue"], reverse=True)
            top_debtor = None
            if customer_totals:
                top_cid, top_amt = max(customer_totals.items(), key=lambda kv: kv[1])
                top_debtor = {
                    "customer": customers[top_cid].business_name if top_cid in customers else top_cid,
                    "outstanding": format_currency(top_amt, currency),
                }
            tool_calls.append({"tool": "query_overdue_receivables", "count": len(overdue_list)})
            facts["overdue_invoices"] = overdue_list
            facts["top_debtor"] = top_debtor

            if "prepare" in q or "reminder" in q:
                proposed_action = {
                    "action_type": "prepare_reminders",
                    "description": f"Prepared {len([o for o in overdue_list if not o['disputed']])} reminder draft(s) for authorized approval.",
                    "requires_approval": True,
                }

        if any(k in q for k in ["cash", "money", "balance", "supplier", "owe suppliers", "payable", "expense", "tax", "salary", "salaries", "forecast", "report"]):
            if not can_view_finance:
                if can_view_payroll and "salary" in q:
                    payroll_rows = db.scalars(
                        select(PayrollRecord).where(PayrollRecord.company_id == company_id)
                    ).all()
                    total_payroll = sum((d(p.net_payable) for p in payroll_rows), Decimal("0.00"))
                    tool_calls.append({"tool": "query_payroll_records", "count": len(payroll_rows)})
                    return {
                        "reply": f"Recorded payroll obligations total {format_currency(total_payroll, currency)} across {len(payroll_rows)} employee record(s). Note: General company cash balance is restricted for your role.",
                        "tool_calls": tool_calls,
                        "proposed_action": None,
                    }
                return {
                    "reply": "Access denied: your current role is restricted from viewing company-wide cash, payables, expenses, or financial reports.",
                    "tool_calls": [{"tool": "rbac_guard", "status": "blocked"}],
                    "proposed_action": None,
                }

            snap = compute_company_financial_snapshot(db, company_id)
            forecast_30 = CentralFinanceOrchestrator.build_cashflow_forecast(db, company_id, currency, 30)
            expenses = db.scalars(
                select(Expense).where(Expense.company_id == company_id).order_by(Expense.amount.desc())
            ).all()
            taxes = db.scalars(select(TaxRecord).where(TaxRecord.company_id == company_id)).all()
            suppliers = {
                s.id: s for s in db.scalars(select(Supplier).where(Supplier.company_id == company_id)).all()
            }
            ap_open = db.scalars(
                select(Invoice).where(
                    Invoice.company_id == company_id,
                    Invoice.invoice_type == "purchase",
                    Invoice.status.in_(["open", "partially_paid"]),
                    Invoice.is_deleted.is_(False),
                )
            ).all()
            tool_calls.append({"tool": "query_financial_operations_snapshot", "status": "ok"})
            facts["snapshot"] = snap
            facts["forecast_30d"] = forecast_30
            facts["top_expenses"] = [
                {"category": e.category_name, "vendor": e.vendor_name, "amount": format_currency(e.amount, e.currency)}
                for e in expenses[:5]
            ]
            facts["tax_liabilities"] = [
                {"period": t.period_label, "type": t.tax_type, "net": format_currency(t.net_liability, currency), "status": t.status}
                for t in taxes
            ]
            facts["ap_summary"] = [
                {
                    "invoice_number": inv.invoice_number,
                    "supplier": suppliers[inv.supplier_id].business_name if inv.supplier_id in suppliers else "Supplier",
                    "outstanding": format_currency(inv.outstanding_amount, inv.currency),
                    "due_date": inv.due_date.isoformat(),
                }
                for inv in ap_open
            ]
            if "prepare" in q and ("payment" in q or "supplier" in q):
                proposed_action = {
                    "action_type": "prepare_supplier_payment_proposal",
                    "description": "Ready to stage supplier payment proposals for maker-checker approval (AI cannot execute bank transfers).",
                    "requires_approval": True,
                }

        # Optional OpenAI phrasing if API key configured
        settings = get_settings()
        if settings.OPENAI_API_KEY and facts:
            try:
                from openai import OpenAI
                client = OpenAI(api_key=settings.OPENAI_API_KEY)
                resp = client.chat.completions.create(
                    model=settings.OPENAI_MODEL,
                    temperature=0.1,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are AI FinanceOS Assistant. Answer concisely using ONLY the verified JSON facts provided. "
                                "Never invent numbers, never claim bank transfers are automatic, and note when forecasts are projections."
                            ),
                        },
                        {"role": "user", "content": f"Question: {prompt}\n\nVerified DB Facts:\n{json.dumps(facts, default=str)}"},
                    ],
                )
                return {
                    "reply": resp.choices[0].message.content,
                    "tool_calls": tool_calls,
                    "proposed_action": proposed_action,
                }
            except Exception:
                pass

        # Deterministic high-clarity response builder
        if not facts:
            snap = compute_company_financial_snapshot(db, company_id) if can_view_finance else None
            if snap:
                return {
                    "reply": (
                        f"Here is your live AI FinanceOS pulse:\n"
                        f"• Verified Cash Balance: {format_currency(snap['cash_balance'], currency)}\n"
                        f"• Accounts Receivable: {format_currency(snap['accounts_receivable'], currency)} "
                        f"({format_currency(snap['overdue_receivables'], currency)} overdue across {snap['overdue_invoices_count']} invoice(s))\n"
                        f"• Accounts Payable: {format_currency(snap['accounts_payable'], currency)}\n"
                        f"• Unreconciled Bank Transactions: {snap['unreconciled_transactions']}\n\n"
                        f"Ask me about overdue invoices, top debtors, 30-day cash flow, top expenses, tax liabilities, or reminder/payment proposals."
                    ),
                    "tool_calls": [{"tool": "query_overview_pulse", "status": "ok"}],
                    "proposed_action": None,
                }
            return {
                "reply": "I can help with tasks permitted for your role. Try asking about overdue invoices or payroll obligations.",
                "tool_calls": tool_calls,
                "proposed_action": None,
            }

        lines = []
        if "overdue_invoices" in facts:
            ov = facts["overdue_invoices"]
            if "more than 30" in q or "30 days" in q:
                ov_30 = [i for i in ov if i["days_overdue"] > 30]
                lines.append(f"**Invoices overdue > 30 days ({len(ov_30)}):**")
                for item in ov_30:
                    lines.append(f"• {item['invoice_number']} — {item['customer']}: {item['outstanding']} ({item['days_overdue']} days overdue)")
            else:
                lines.append(f"**Overdue Invoices ({len(ov)}):**")
                for item in ov[:6]:
                    tag = " [Disputed - Paused]" if item["disputed"] else ""
                    lines.append(f"• {item['invoice_number']} — {item['customer']}: {item['outstanding']} ({item['days_overdue']}d overdue){tag}")
            if facts.get("top_debtor"):
                lines.append(f"**Highest Outstanding Customer:** {facts['top_debtor']['customer']} ({facts['top_debtor']['outstanding']})")

        if "snapshot" in facts:
            s = facts["snapshot"]
            fc = facts["forecast_30d"]
            if any(k in q for k in ["cash", "money", "balance", "forecast", "salary", "salaries"]):
                lines.append(f"**Verified Cash Balance:** {format_currency(s['cash_balance'], currency)}")
                lines.append(
                    f"**30-Day Forecast ({fc['confidence_level']} confidence):** Projected ending cash is {format_currency(fc['projected_ending_cash'], currency)} "
                    f"(Inflows {format_currency(fc['expected_inflows'], currency)} vs Outflows {format_currency(fc['expected_outflows'], currency)})."
                )
                lines.append(f"_{fc['disclaimer']}_")
            if any(k in q for k in ["supplier", "payable", "owe suppliers"]):
                lines.append(f"**Total Accounts Payable:** {format_currency(s['accounts_payable'], currency)}")
                for ap in facts["ap_summary"][:5]:
                    lines.append(f"• {ap['invoice_number']} — {ap['supplier']}: {ap['outstanding']} (Due {ap['due_date']})")
            if "expense" in q:
                lines.append(f"**Top Recorded Expenses (Total {format_currency(s['total_expenses'], currency)}):**")
                for ex in facts["top_expenses"]:
                    lines.append(f"• {ex['category']} ({ex['vendor']}): {ex['amount']}")
            if "tax" in q:
                lines.append("**Recorded Tax Liabilities:**")
                for tx in facts["tax_liabilities"]:
                    lines.append(f"• {tx['tax_type' if 'tax_type' in tx else 'type']} ({tx['period']}): {tx['net']} [{tx['status']}]")

        return {
            "reply": "\n".join(lines),
            "tool_calls": tool_calls,
            "proposed_action": proposed_action,
        }
