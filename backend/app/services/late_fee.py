from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from app.models.invoices import Invoice


TWO_PLACES = Decimal("0.01")


def calculate_late_payment_charges(
    invoice: Invoice,
    *,
    as_of: date | None = None,
    legal_applicable: bool = True,
) -> dict:
    """
    Deterministic late-payment interest & fee engine.
    Strict safety rules:
    - Never uses LLM math.
    - Never imposes arbitrary penalties.
    - Returns zero charges if contract is not agreed, legal applicability is false,
      or invoice is disputed / paid.
    """
    today = as_of or date.today()
    outstanding = Decimal(str(invoice.outstanding_amount)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    if invoice.status == "paid" or outstanding <= Decimal("0.00"):
        return {
            "eligible": False,
            "reason": "Invoice is already settled.",
            "days_overdue": 0,
            "chargeable_days": 0,
            "interest_amount": "0.00",
            "total_with_charges": "0.00",
        }

    if invoice.is_disputed or invoice.status == "disputed":
        return {
            "eligible": False,
            "reason": "Late charges paused while invoice is under dispute.",
            "days_overdue": max(0, (today - invoice.due_date).days),
            "chargeable_days": 0,
            "interest_amount": "0.00",
            "total_with_charges": str(outstanding),
        }

    if not invoice.late_fee_contract_agreed or not legal_applicable:
        return {
            "eligible": False,
            "reason": "Contractual agreement or legal applicability not validated. No charges applied.",
            "days_overdue": max(0, (today - invoice.due_date).days),
            "chargeable_days": 0,
            "interest_amount": "0.00",
            "total_with_charges": str(outstanding),
        }

    days_overdue = max(0, (today - invoice.due_date).days)
    grace = max(0, invoice.late_fee_grace_days)
    chargeable_days = max(0, days_overdue - grace)

    if chargeable_days == 0 or Decimal(str(invoice.late_fee_annual_rate_pct)) <= Decimal("0"):
        return {
            "eligible": False,
            "reason": "Within grace period or 0% contractual rate.",
            "days_overdue": days_overdue,
            "chargeable_days": 0,
            "interest_amount": "0.00",
            "total_with_charges": str(outstanding),
        }

    annual_rate = Decimal(str(invoice.late_fee_annual_rate_pct)) / Decimal("100")
    interest = (
        outstanding * annual_rate * Decimal(chargeable_days) / Decimal("365")
    ).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    return {
        "eligible": True,
        "reason": f"Calculated deterministically at {invoice.late_fee_annual_rate_pct}% p.a. after {grace} grace days.",
        "days_overdue": days_overdue,
        "chargeable_days": chargeable_days,
        "annual_rate_pct": str(invoice.late_fee_annual_rate_pct),
        "principal_outstanding": str(outstanding),
        "interest_amount": str(interest),
        "total_with_charges": str((outstanding + interest).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)),
    }
