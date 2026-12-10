# AI FinanceOS — AI-Powered MSME Money Recovery & Financial Operations Platform

> **Made by Raj** • Repository: [`github.com/RAJ-15012006/Financial_agent`](https://github.com/RAJ-15012006/Financial_agent)

## 1. What Is This Project About? (Brief Overview)
**AI FinanceOS** is a unified, multi-tenant financial automation platform built for MSMEs, manufacturers, wholesalers, distributors, and service businesses. Instead of keeping collections and accounting in disconnected tools, it unifies **AI Money Recovery** and **AI Financial Operations** on top of a single verified financial ledger, double-entry transaction audit trail, and event-driven orchestrator.

### Main Motive of This Project
MSMEs frequently lose cash flow to delayed customer payments (e.g., an invoice of ₹5,00,000 sitting unpaid 45 days past its 30-day credit term) while simultaneously juggling manual invoicing, supplier payables, bank reconciliation, GST/VAT records, and payroll in spreadsheets.

The motive of **AI FinanceOS** is to:
1. **Accelerate collections** through automated due-date monitoring, approval-gated reminders, structured payment-plan negotiation, and instant dispute pausing.
2. **Automate financial administration** across Accounts Receivable, Accounts Payable, Bank Reconciliation, Expenses, Cash Flow Forecasting, Tax, Payroll, and Financial Reporting.
3. **Keep financial data 100% consistent and safe**: when **AI Recovery** follows up on an overdue invoice and **Bank Reconciliation** confirms the incoming payment, **both modules update atomically** from the same ledger—while AI is strictly prevented from transferring money, waiving debts, or inventing tax/late-fee math.

---

## 2. How Many Agents Are There? (**18 Agent Components: 1 Orchestrator + 17 Specialized Agents**)

AI FinanceOS is architected around **1 Central AI Finance Orchestrator** coordinating **17 specialized domain agents** (**8 in Module 1** + **9 in Module 2**). You can verify every agent live inside the app under **AI Agents (18) → Run Live Agent Diagnostics** or via `POST /api/ai/agents/diagnostics`.

### Core Orchestration (1)
| # | Agent Name | What It Does |
|---|---|---|
| 1 | **Central AI Finance Orchestrator** | Coordinates Module 1 & Module 2, enforces role-based access control (RBAC), runs grounded database tool queries for the AI Assistant, and propagates cross-module domain events. |

### Module 1: AI MSME Money Recovery (8 Agents)
| # | Agent Name | What It Does |
|---|---|---|
| 2 | **Invoice Processing Agent (Recovery)** | Extracts sales invoices from PDF, CSV, Excel, JSON, and image uploads, checks SHA-256 duplicates, and holds drafts until human validation. |
| 3 | **Due Date Monitoring Agent** | Sweeps validated receivables into 10 aging buckets (`upcoming`, `due_today`, `due_7d`, `overdue_1_15`, `overdue_16_30`, `overdue_31_60`, `overdue_60_plus`, `partially_paid`, `fully_paid`, `disputed`). |
| 4 | **Customer Communication Agent** | Maintains authorized customer email/WhatsApp/SMS channels and opt-in records without scraping or exposing unauthorized private contacts. |
| 5 | **Payment Reminder Agent** | Generates personalized overdue/upcoming notices and routes them through maker-checker approval before dispatching via Email/WhatsApp/SMS adapters. |
| 6 | **Negotiation Agent** | Evaluates customer partial/installment payment proposals and prepares structured schedules for Owner approval (never unilaterally waives balances). |
| 7 | **Recovery Tracking Agent** | Tracks original vs. paid vs. outstanding amounts, active commitments, and deterministic contractual late-payment interest (`Decimal` math only). |
| 8 | **Dispute Management Agent** | Logs billing disputes with supporting references and immediately pauses all automated collection reminders on disputed invoices. |
| 9 | **Recovery Analytics Agent** | Computes real-time recovery rate, overdue exposure, aging distribution, and top debtor concentration. |

### Module 2: AI Financial Operations (9 Agents)
| # | Agent Name | What It Does |
|---|---|---|
| 10 | **Accounts Receivable Agent** | Computes customer-wise financial statements (invoiced, received, outstanding, overdue) directly from verified ledger records. |
| 11 | **Accounts Payable Agent** | Tracks supplier bills, flags upcoming 7-day payment dues, and stages maker-checker supplier payment batches with duplicate checks. |
| 12 | **Invoice Processing Agent (Finance)** | Separates sales vs. purchase bills, extracts tax, and posts double-entry `ledger_entries` upon human validation. |
| 13 | **Bank Reconciliation Agent** | Imports bank feeds or CSV bank statements, suggests invoice matches with confidence scores, and updates cash + recovery status upon human confirmation. |
| 14 | **Expense Management Agent** | Categorizes operational expenses and automatically flags unusual spend spikes (>2x category average) and possible duplicate bills. |
| 15 | **Cash Flow Forecasting Agent** | Produces 7, 30, 60, and 90-day projections combining verified cash, weighted receivables, payables, payroll, tax, and prorated expenses with risk alerts. |
| 16 | **Tax & Compliance Assistant** | Deterministically summarizes output tax vs. input tax credit and filing deadlines for India GST (with UAE VAT & EU VAT multi-market support). |
| 17 | **Payroll Records Agent** | Manages employee records and payroll runs under strict RBAC isolation (`hr_limited` cannot access company cash, banking, or AR/AP). |
| 18 | **Financial Reporting Agent** | Generates Profit & Loss, Balance Snapshot, AR/AP Aging, CSV exports, and printable PDF executive reports traceable to ledger entries. |

---

## 3. Automatic Cross-Module Synchronization Flow
```text
Overdue Invoice (INV-1005: ₹5,00,000)
   ├──▶ Due Date Monitoring Agent flags 45d overdue
   ├──▶ Payment Reminder Agent drafts notice ─▶ Owner approves & sends (Sandbox)
   ├──▶ Customer transfers ₹5,00,000 ─▶ Bank Reconciliation Agent suggests 95% match
   └──▶ Finance Manager confirms match:
          ├── Double-entry ledger updated (CASH_BANK debit / ACCOUNTS_RECEIVABLE credit)
          ├── EventBus emits `payment.reconciled` & `invoice.fully_paid`
          ├── AI Recovery marks INV-1005 as `recovered`
          └── AI Finance increases verified cash by ₹5,00,000 & decreases AR by ₹5,00,000
```

---

## 4. How Anyone Can Use AI FinanceOS (Step-by-Step User Guide)

AI FinanceOS is designed to be intuitive for both MSME business owners and finance teams:

1. **Sign In or Register Your Company**:
   - Use any **1-Click Seeded Demo Account** on the login page (start with **Raj — Super Admin**), or switch to **Register New Company** to create an isolated workspace in India (`INR` / GST), UAE (`AED` / VAT), or Europe (`EUR` / VAT).
2. **Track & Recover Overdue Payments (`Money Recovery Hub`)**:
   - Open **Money Recovery Hub** to see overdue receivables (including `INV-1005` for `₹5,00,000.00`, 45 days overdue) with deterministic late-fee calculations.
   - Click **Email** or **WhatsApp** to draft a polite reminder, then click **Approve & Send** in the **AI Reminders** tab.
   - Click **Plan** to record a customer's partial installment schedule for Owner approval, or **Dispute** to immediately pause automated reminders on a contested bill.
   - Configure custom follow-up rules in the **Schedules** tab.
3. **Upload & Validate Invoices (`Invoices (AR & AP)`)**:
   - Upload PDF, CSV, Excel (`.xlsx`), JSON, or photo bills. Extracted documents are held safely as **`Draft — Needs Validation`** until a human clicks **Validate & Post** (preventing unverified AI extractions from corrupting balances).
4. **Reconcile Bank Deposits & Watch Both Modules Sync (`Bank Reconciliation`)**:
   - Upload a bank CSV (`Import Bank CSV`) or review AI-suggested matches (e.g., `₹5,00,000.00` NEFT deposit matched at `95%` confidence to `INV-1005`).
   - Click **Confirm Match** — verified cash rises immediately, `INV-1005` marks `paid`, AI Recovery closes the case as `recovered`, and the **Cross-Module Event Sync Stream** logs `payment.reconciled` & `invoice.fully_paid`.
5. **Manage Suppliers, Expenses, Cash Flow, Tax & Payroll**:
   - Stage supplier payouts in **Suppliers & AP** → approve & execute with optional **2FA TOTP** in **Payments & Approvals**.
   - Check 7/30/60/90-day projections in **Cash Flow Forecast**, unusual spend alerts in **Expenses**, GST/VAT summaries in **Tax & Compliance**, and export CSV or printable PDF statements in **Financial Reports**.
6. **Ask the Unified AI Assistant & Verify All 18 Agents**:
   - Ask plain-English questions in **AI Assistant** (e.g., *"Show all overdue invoices"*, *"Will we have enough cash for salaries next month?"*).
   - Open **AI Agents (18) → Run Live Agent Diagnostics** to inspect real-time telemetry and RBAC isolation across all 18 agent components.

---

## 5. Tech Stack & Safety Controls
- **Backend**: Python 3.11, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, PostgreSQL / SQLite, Redis / Celery-ready tasks, Pytest.
- **Frontend**: Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, Recharts, Lucide Icons.
- **Financial Safety**: `Decimal`-only monetary arithmetic, append-only `ledger_entries`, maker-checker authorization for payouts and external reminders, RFC 6238 TOTP 2FA step-up verification for payout execution, strict tenant isolation (`company_id`), 8-role RBAC, and honest Sandbox Mode labels when external provider keys are unset.
- **Live Integrations & Vision OCR**: Pluggable adapters for WhatsApp Business Cloud API, SendGrid Email, RazorpayX Payouts, RBI Account Aggregator, Zoho Books / Tally Sync, plus OpenAI Vision & Google Document AI OCR hooks for photo-captured/handwritten bills.
- **CI/CD & Containers**: GitHub Actions (`.github/workflows/ci.yml`) + Docker Compose (`docker-compose.yml`).

---

## 6. Quick Start (Local Development)

### Backend (FastAPI)
```bash
cd backend
python3 -m uvicorn app.main:app --reload --port 8010
```
API docs: `http://127.0.0.1:8010/docs`

### Frontend (Next.js)
```bash
cd frontend
npm install
npm run dev
```
Open: `http://localhost:3000`

### Run Automated Tests (All 9 Integration, RBAC, 2FA & Agent Tests)
```bash
cd backend
python3 -m pytest -v
```

### Optional Live Provider Keys (`backend/.env`)
By default, AI FinanceOS runs with zero external keys in clearly labeled **Sandbox Mode**. To enable live providers, create `backend/.env`:
```env
OPENAI_API_KEY=sk-...                # Enables LLM phrasing + Vision OCR for photo bills
EMAIL_PROVIDER_MODE=live
SENDGRID_API_KEY=SG....
WHATSAPP_PROVIDER_MODE=live
WHATSAPP_ACCESS_TOKEN=EAAG...
WHATSAPP_PHONE_NUMBER_ID=1234567890
PAYMENT_GATEWAY_MODE=live
RAZORPAYX_KEY_ID=rzp_live_...
RAZORPAYX_KEY_SECRET=...
RAZORPAYX_ACCOUNT_NUMBER=...
```

### Seeded Demo Accounts (Password: `DemoUser@2026`)
- `owner@bharatprecision.in` — **Raj** (Company Owner / Super Admin — India INR, GST)
- `finance@bharatprecision.in` — Finance Manager
- `ar@bharatprecision.in` — Accounts Receivable Executive
- `ap@bharatprecision.in` — Accounts Payable Executive
- `hr@bharatprecision.in` — HR Administrator (Restricted to Payroll only)
- `auditor@bharatprecision.in` — Read-only Auditor
- `owner@alnoor.ae` — UAE Tenant (AED, VAT 5% — demonstrates multi-tenant isolation)
