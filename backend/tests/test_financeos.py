import os
from datetime import date, timedelta
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

# Use isolated test DB
os.environ["DATABASE_URL"] = "sqlite:///./data/test_financeos.db"

from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    if os.path.exists("./data/test_financeos.db"):
        os.remove("./data/test_financeos.db")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c
    if os.path.exists("./data/test_financeos.db"):
        os.remove("./data/test_financeos.db")


def _login(client: TestClient, email: str, password: str = "DemoUser@2026") -> dict:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_health_and_seeded_login(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    headers = _login(client, "owner@bharatprecision.in")
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["currency"] == "INR"


def test_tenant_isolation(client: TestClient):
    bharat_headers = _login(client, "owner@bharatprecision.in")
    alnoor_headers = _login(client, "owner@alnoor.ae")

    c1 = client.get("/api/customers", headers=bharat_headers).json()
    c2 = client.get("/api/customers", headers=alnoor_headers).json()
    assert len(c1) >= 4
    assert len(c2) == 0


def test_rbac_hr_isolation_and_ar_ap_transfer_guard(client: TestClient):
    hr_headers = _login(client, "hr@bharatprecision.in")
    assert client.get("/api/finance/payroll", headers=hr_headers).status_code == 200
    assert client.get("/api/finance/employees", headers=hr_headers).status_code == 200
    assert client.get("/api/finance/dashboard", headers=hr_headers).status_code == 403
    assert client.get("/api/banking/accounts", headers=hr_headers).status_code == 403
    assert client.get("/api/recovery/dashboard", headers=hr_headers).status_code == 403
    assert client.get("/api/ai/approvals", headers=hr_headers).status_code == 403

    ar_headers = _login(client, "ar@bharatprecision.in")
    assert client.get("/api/recovery/overdue", headers=ar_headers).status_code == 200
    assert client.post("/api/payments/proposals", json={"invoice_id": "nonexistent"}, headers=ar_headers).status_code == 403
    assert client.post("/api/payments/execute/nonexistent", headers=ar_headers).status_code == 403

    ap_headers = _login(client, "ap@bharatprecision.in")
    assert client.post("/api/payments/approvals/nonexistent", headers=ap_headers).status_code == 403
    assert client.post("/api/payments/execute/nonexistent", headers=ap_headers).status_code == 403


def test_invoice_upload_draft_until_validated(client: TestClient):
    headers = _login(client, "owner@bharatprecision.in")
    before_ar = Decimal(client.get("/api/finance/dashboard", headers=headers).json()["accounts_receivable"])

    csv_bytes = (
        "invoice_number,invoice_type,customer_name,issue_date,due_date,subtotal_amount,tax_amount,total_amount\n"
        f"INV-CSV-901,sales,Shakti Heavy Engineering Ltd,{date.today().isoformat()},{(date.today() + timedelta(days=30)).isoformat()},10000.00,1800.00,11800.00\n"
    ).encode("utf-8")

    up = client.post(
        "/api/invoices/upload",
        files={"file": ("test_inv.csv", csv_bytes, "text/csv")},
        headers=headers,
    )
    assert up.status_code == 201, up.text
    inv_id = up.json()["id"]
    assert up.json()["validation_status"] == "draft_extracted"

    # Unvalidated draft must NOT change verified AR balance
    mid_ar = Decimal(client.get("/api/finance/dashboard", headers=headers).json()["accounts_receivable"])
    assert mid_ar == before_ar

    # Validate invoice -> now it reflects in verified AR
    val = client.post(f"/api/invoices/{inv_id}/validate", json={"approve": True}, headers=headers)
    assert val.status_code == 200
    after_ar = Decimal(client.get("/api/finance/dashboard", headers=headers).json()["accounts_receivable"])
    assert after_ar == before_ar + Decimal("11800.00")


def test_deterministic_late_fee_and_dispute_pause(client: TestClient):
    headers = _login(client, "owner@bharatprecision.in")
    overdue = client.get("/api/recovery/overdue", headers=headers).json()
    inv_1005 = next(x for x in overdue if x["invoice_number"] == "INV-1005")
    assert Decimal(inv_1005["late_fee"]["interest_amount"]) > Decimal("0.00")

    inv_1015 = next(x for x in overdue if x["invoice_number"] == "INV-1015")
    assert inv_1015["late_fee"]["eligible"] is False
    assert inv_1015["late_fee"]["interest_amount"] == "0.00"

    # Raise dispute on INV-1015 -> pauses automation
    dp = client.post(
        "/api/recovery/disputes",
        json={"invoice_id": inv_1015["id"], "reason_category": "pricing", "description": "Rate mismatch on PO"},
        headers=headers,
    )
    assert dp.status_code == 201
    assert dp.json()["automation_paused"] is True

    # Cannot generate reminder while disputed
    rem_attempt = client.post(
        "/api/recovery/reminders",
        json={"invoice_id": inv_1015["id"], "channel": "email"},
        headers=headers,
    )
    assert rem_attempt.status_code == 400


def test_end_to_end_5lakh_recovery_and_reconciliation_sync(client: TestClient):
    owner_headers = _login(client, "owner@bharatprecision.in")

    # 1) Check initial Finance snapshot & Recovery overdue
    fin_before = client.get("/api/finance/dashboard", headers=owner_headers).json()
    cash_before = Decimal(fin_before["cash_balance"])
    ar_before = Decimal(fin_before["accounts_receivable"])

    # 2) Approve & send pending reminder for INV-1005
    reminders = client.get("/api/recovery/reminders", headers=owner_headers).json()
    rem_1005 = next(r for r in reminders if r["invoice_number"] == "INV-1005" and r["approval_status"] == "pending_approval")
    sent_res = client.post(f"/api/recovery/reminders/{rem_1005['id']}/approve-send", headers=owner_headers)
    assert sent_res.status_code == 200
    assert sent_res.json()["approval_status"] == "sent"
    assert sent_res.json()["delivery"]["mode"] == "sandbox"

    # 3) Confirm ₹5,00,000 bank transaction reconciliation
    txs = client.get("/api/banking/transactions", headers=owner_headers).json()
    tx_5l = next(t for t in txs if Decimal(t["amount"]) == Decimal("500000.00") and t["reconciliation_status"] == "suggested")

    recon = client.post(
        "/api/banking/reconciliation",
        json={"bank_transaction_id": tx_5l["id"], "invoice_id": tx_5l["suggested_invoice_id"]},
        headers=owner_headers,
    )
    assert recon.status_code == 200
    assert recon.json()["invoice_status"] == "paid"
    assert recon.json()["outstanding_amount"] == "0.00"

    # 4) Verify BOTH modules updated atomically!
    fin_after = client.get("/api/finance/dashboard", headers=owner_headers).json()
    assert Decimal(fin_after["cash_balance"]) == cash_before + Decimal("500000.00")
    assert Decimal(fin_after["accounts_receivable"]) == ar_before - Decimal("500000.00")

    cases = client.get("/api/recovery/cases", headers=owner_headers).json()
    case_1005 = next(c for c in cases if c["invoice_number"] == "INV-1005")
    assert case_1005["recovery_status"] == "recovered"

    events = client.get("/api/ai/events", headers=owner_headers).json()
    event_names = [e["event_name"] for e in events]
    assert "payment.reconciled" in event_names
    assert "invoice.fully_paid" in event_names


def test_maker_checker_supplier_payment_and_ai_assistant(client: TestClient):
    ap_headers = _login(client, "ap@bharatprecision.in")
    owner_headers = _login(client, "owner@bharatprecision.in")

    ap_rows = client.get("/api/finance/accounts-payable", headers=ap_headers).json()
    bill_409 = next(b for b in ap_rows if b["invoice_number"] == "BILL-409")

    prop = client.post("/api/payments/proposals", json={"invoice_id": bill_409["invoice_id"]}, headers=ap_headers)
    assert prop.status_code == 201
    batch_id = prop.json()["id"]

    # AP exec cannot approve
    assert client.post(f"/api/payments/approvals/{batch_id}", headers=ap_headers).status_code == 403

    # Owner approves and executes in sandbox mode
    assert client.post(f"/api/payments/approvals/{batch_id}", headers=owner_headers).status_code == 200
    exec_res = client.post(f"/api/payments/execute/{batch_id}", headers=owner_headers)
    assert exec_res.status_code == 200
    assert exec_res.json()["status"] == "executed_sandbox"

    # AI Assistant query
    ai_res = client.post("/api/ai/chat", json={"message": "How much money does my company currently have and what are overdue invoices?"}, headers=owner_headers)
    assert ai_res.status_code == 200
    assert "Verified Cash Balance" in ai_res.json()["reply"]


def test_all_18_agents_diagnostics_and_csv_bank_upload(client: TestClient):
    owner_headers = _login(client, "owner@bharatprecision.in")
    hr_headers = _login(client, "hr@bharatprecision.in")

    # 1) All 18 agent components (1 Orchestrator + 17 Specialized Agents) operational for Owner
    diag_owner = client.post("/api/ai/agents/diagnostics", headers=owner_headers)
    assert diag_owner.status_code == 200
    body = diag_owner.json()
    assert body["total_agents"] == 18
    assert body["orchestrators"] == 1
    assert body["specialized_agents"] == 17
    assert body["accessible_operational"] == 18
    assert all(a["status"] == "operational" for a in body["agents"])

    # 2) For HR Limited, only Payroll Records Agent is operational; other 17 are RBAC-locked
    diag_hr = client.post("/api/ai/agents/diagnostics", headers=hr_headers)
    assert diag_hr.status_code == 200
    hr_body = diag_hr.json()
    assert hr_body["accessible_operational"] == 1
    active_hr = [a["id"] for a in hr_body["agents"] if a["status"] == "operational"]
    assert active_hr == ["m2_payroll_records"]

    # 3) Configurable reminder schedules
    sched = client.post(
        "/api/recovery/schedules",
        json={"name": "21 Days Escalation", "trigger_offset_days": 21, "channel": "whatsapp", "require_approval": True},
        headers=owner_headers,
    )
    assert sched.status_code == 201
    tog = client.patch(f"/api/recovery/schedules/{sched.json()['id']}", headers=owner_headers)
    assert tog.status_code == 200
    assert tog.json()["is_active"] is False

    # 4) CSV bank statement upload + smart matching + aging reports
    csv_bank = (
        "external_tx_id,tx_date,direction,amount,counterparty_name,description,reference\n"
        f"CSV-TX-501,{date.today().isoformat()},credit,180000.00,Surya Infra Contractors,NEFT SURYA INV-1015,UTR501\n"
    ).encode("utf-8")
    up = client.post(
        "/api/banking/transactions/upload-csv",
        files={"file": ("bank.csv", csv_bank, "text/csv")},
        headers=owner_headers,
    )
    assert up.status_code == 201
    assert up.json()["imported"] == 1

    aging = client.get("/api/finance/reports/aging", headers=owner_headers)
    assert aging.status_code == 200
    assert "ar_aging" in aging.json()


def test_2fa_totp_payout_stepup_connectors_and_image_ocr(client: TestClient):
    from app.core.security import compute_totp_code

    owner_headers = _login(client, "owner@bharatprecision.in")

    # 1) Setup & Enable 2FA TOTP on Owner
    setup = client.post("/api/auth/mfa/setup", headers=owner_headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    assert "otpauth://totp/" in setup.json()["otpauth_uri"]

    valid_otp = compute_totp_code(secret)
    enable = client.post("/api/auth/mfa/enable", json={"otp_code": valid_otp}, headers=owner_headers)
    assert enable.status_code == 200
    assert enable.json()["mfa_enabled"] is True

    # 2) Stage & approve BILL-401 supplier payout
    ap_rows = client.get("/api/finance/accounts-payable", headers=owner_headers).json()
    bill_401 = next(b for b in ap_rows if b["invoice_number"] == "BILL-401")
    prop = client.post("/api/payments/proposals", json={"invoice_id": bill_401["invoice_id"]}, headers=owner_headers)
    assert prop.status_code == 201
    batch_id = prop.json()["id"]
    assert client.post(f"/api/payments/approvals/{batch_id}", headers=owner_headers).status_code == 200

    # Executing without OTP must fail with 403
    no_otp = client.post(f"/api/payments/execute/{batch_id}", headers=owner_headers)
    assert no_otp.status_code == 403

    # Executing with wrong OTP must fail with 403
    bad_otp = client.post(f"/api/payments/execute/{batch_id}", json={"otp_code": "000000"}, headers=owner_headers)
    assert bad_otp.status_code == 403

    # Executing with valid TOTP succeeds
    good_otp = client.post(
        f"/api/payments/execute/{batch_id}",
        json={"otp_code": compute_totp_code(secret)},
        headers=owner_headers,
    )
    assert good_otp.status_code == 200
    assert good_otp.json()["mfa_verified"] is True

    # Disable MFA cleanly for test hygiene
    assert client.post("/api/auth/mfa/disable", json={"otp_code": compute_totp_code(secret)}, headers=owner_headers).status_code == 200

    # 3) Integration connectors probe & configure
    conns = client.get("/api/companies/integrations", headers=owner_headers).json()
    assert len(conns) >= 5
    probe = client.post(f"/api/companies/integrations/{conns[0]['id']}/sync-test", headers=owner_headers)
    assert probe.status_code == 200
    assert probe.json()["reachable"] is True

    # 4) Image / photo bill upload OCR fallback (still draft_extracted until validated)
    img_up = client.post(
        "/api/invoices/upload",
        files={"file": ("handwritten_bill.jpg", b"\xff\xd8\xff\xe0fake-jpeg-bytes", "image/jpeg")},
        headers=owner_headers,
    )
    assert img_up.status_code == 201
    assert img_up.json()["validation_status"] == "draft_extracted"
    assert img_up.json()["extracted"]["ocr_engine"] == "image_ocr_sandbox_fallback"
