"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileUp,
  Landmark,
  Lock,
  Plus,
  Printer,
  Receipt,
  ShieldCheck,
  UserPlus,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch, AuthUser, getStoredToken, setAuthSession } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { Badge, Button, Card, Modal, SectionHeader, StatCard } from "./ui/Primitives";

export function BankingReconciliationView({
  user,
  onSyncTrigger,
}: {
  user: AuthUser;
  onSyncTrigger: () => void;
}) {
  const cur = user.currency || "INR";
  const [accounts, setAccounts] = useState<any[]>([]);
  const [txs, setTxs] = useState<any[]>([]);
  const [invoices, setInvoices] = useState<any[]>([]);
  const [toast, setToast] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [selectedMatch, setSelectedMatch] = useState<Record<string, string>>({});

  async function load() {
    const [a, t, inv] = await Promise.all([
      apiFetch<any[]>("/api/banking/accounts"),
      apiFetch<any[]>("/api/banking/transactions"),
      apiFetch<any[]>("/api/invoices"),
    ]);
    setAccounts(a);
    setTxs(t);
    setInvoices(inv.filter((i) => i.status !== "paid" && i.validation_status === "validated"));
    const init: Record<string, string> = {};
    t.forEach((row) => {
      if (row.suggested_invoice_id) init[row.id] = row.suggested_invoice_id;
    });
    setSelectedMatch(init);
  }

  useEffect(() => {
    load();
  }, []);

  async function confirmMatch(txId: string) {
    const invId = selectedMatch[txId];
    if (!invId) {
      setToast("Select a matching invoice before confirming.");
      return;
    }
    setBusy(txId);
    try {
      const res: any = await apiFetch("/api/banking/reconciliation", {
        method: "POST",
        body: JSON.stringify({ bank_transaction_id: txId, invoice_id: invId }),
      });
      setToast(
        `Reconciliation confirmed! Invoice status is now '${res.invoice_status}'. Cash & Recovery updated in sync.`
      );
      await load();
      onSyncTrigger();
    } catch (e) {
      setToast(e instanceof Error ? e.message : "Reconciliation failed");
    } finally {
      setBusy(null);
    }
  }

  const canReconcile = user.permissions.includes("banking:reconcile");

  async function handleBankCsvUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res: any = await apiFetch("/api/banking/transactions/upload-csv", { method: "POST", body: fd });
      setToast(`Imported ${res.imported} bank transaction(s) (${res.duplicates_skipped} duplicate(s) skipped) with AI matching.`);
      await load();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "CSV upload failed");
    } finally {
      e.target.value = "";
    }
  }

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Bank Reconciliation Agent"
        subtitle="AI matches incoming & outgoing bank feeds • Human confirmation updates cash & closes recovery cases"
        badge={<Badge variant="sapphire">Authoritative Balance Gate</Badge>}
        actions={
          canReconcile && (
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#DCE3EE] bg-white px-3.5 py-2 text-xs font-semibold text-[#0B1736] hover:bg-slate-50">
              <FileUp className="h-3.5 w-3.5 text-blue-600" /> Import Bank CSV
              <input type="file" accept=".csv" onChange={handleBankCsvUpload} className="hidden" />
            </label>
          )
        }
      />

      {toast && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900">
          <span>{toast}</span>
          <button onClick={() => setToast(null)} className="font-bold">Dismiss</button>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {accounts.map((a) => (
          <Card key={a.id} className="p-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <Landmark className="h-4 w-4 shrink-0 text-blue-600" />
                <span className="font-bold text-[#0B1736]">{a.account_name}</span>
                <Badge variant="amber">{a.connection_mode}</Badge>
              </div>
              <div className="mt-1 text-xs text-slate-500">
                {a.bank_name} • {a.account_number_masked} • {a.ifsc_or_iban}
              </div>
            </div>
            <div className="sm:text-right shrink-0">
              <div className="text-xs text-slate-500">Verified Cash</div>
              <div className="text-xl font-bold text-emerald-700 whitespace-nowrap">{formatMoney(a.verified_balance, cur)}</div>
            </div>
          </Card>
        ))}
      </div>

      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-3.5 flex items-center justify-between">
          <span className="font-bold text-sm text-[#0B1736]">Bank Feed Transactions</span>
          <span className="text-xs text-slate-500">Confirm a suggested match to trigger cross-module sync</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Date & Ref</th>
                <th className="px-4 py-3">Counterparty / Narration</th>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">AI Suggested Match</th>
                <th className="px-4 py-3 text-right">Confirm</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {txs.map((tx) => (
                <tr key={tx.id} className="hover:bg-slate-50/60">
                  <td className="px-4 py-3.5 text-xs whitespace-nowrap">
                    <div className="font-bold text-[#0B1736]">{tx.tx_date}</div>
                    <div className="font-mono text-[11px] text-slate-400">{tx.external_tx_id}</div>
                  </td>
                  <td className="px-4 py-3.5">
                    <div className="font-semibold text-slate-800">{tx.counterparty_name}</div>
                    <div className="text-xs text-slate-500">{tx.description}</div>
                  </td>
                  <td className="px-4 py-3.5 whitespace-nowrap">
                    <span className={`font-bold ${tx.direction === "credit" ? "text-emerald-700" : "text-rose-700"}`}>
                      {tx.direction === "credit" ? "+" : "-"}{formatMoney(tx.amount, cur)}
                    </span>
                  </td>
                  <td className="px-4 py-3.5">
                    {tx.reconciliation_status === "reconciled" ? (
                      <Badge variant="emerald">Reconciled ({tx.suggested_invoice_number})</Badge>
                    ) : (
                      <div className="space-y-1">
                        <select
                          value={selectedMatch[tx.id] || ""}
                          onChange={(e) => setSelectedMatch({ ...selectedMatch, [tx.id]: e.target.value })}
                          className="w-full max-w-[230px] rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
                        >
                          <option value="">Select Invoice...</option>
                          {invoices
                            .filter((i) => (tx.direction === "credit" ? i.invoice_type === "sales" : i.invoice_type === "purchase"))
                            .map((i) => (
                              <option key={i.id} value={i.id}>
                                {i.invoice_number} ({formatMoney(i.outstanding_amount, cur)})
                              </option>
                            ))}
                        </select>
                        {tx.confidence_score > 0 && (
                          <div className="text-[11px] font-semibold text-blue-600">
                            AI Confidence: {tx.confidence_score}%
                          </div>
                        )}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3.5 text-right">
                    {tx.reconciliation_status !== "reconciled" && canReconcile ? (
                      <Button
                        size="sm"
                        variant="emerald"
                        disabled={busy === tx.id}
                        onClick={() => confirmMatch(tx.id)}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Confirm Match
                      </Button>
                    ) : (
                      <span className="text-xs text-slate-400">Verified</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

export function CashflowAndTaxView({
  mode,
  user,
}: {
  mode: "cashflow" | "tax" | "expenses" | "reports";
  user: AuthUser;
}) {
  const cur = user.currency || "INR";
  const [cashflow, setCashflow] = useState<any>(null);
  const [tax, setTax] = useState<any>(null);
  const [expenses, setExpenses] = useState<any>(null);
  const [reports, setReports] = useState<any>(null);
  const [expOpen, setExpOpen] = useState(false);
  const [expForm, setExpForm] = useState({
    category_name: "Raw Materials",
    vendor_name: "",
    expense_date: new Date().toISOString().slice(0, 10),
    amount: "",
    tax_amount: "0",
  });

  async function load() {
    if (mode === "cashflow") setCashflow(await apiFetch("/api/finance/cashflow"));
    if (mode === "tax") setTax(await apiFetch("/api/finance/tax"));
    if (mode === "expenses") setExpenses(await apiFetch("/api/finance/expenses"));
    if (mode === "reports") setReports(await apiFetch("/api/finance/reports"));
  }

  useEffect(() => {
    load();
  }, [mode]);

  async function addExpense(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch("/api/finance/expenses", { method: "POST", body: JSON.stringify(expForm) });
    setExpOpen(false);
    setExpForm({ ...expForm, vendor_name: "", amount: "" });
    load();
  }

  async function downloadCsv() {
    const csv = await apiFetch<string>("/api/finance/reports/export");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "ai_financeos_report.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  if (mode === "cashflow" && cashflow) {
    const chartData = cashflow.forecasts.map((f: any) => ({
      horizon: `${f.horizon_days} Days`,
      Inflows: Number(f.expected_inflows),
      Outflows: Number(f.expected_outflows),
      EndingCash: Number(f.projected_ending_cash),
    }));
    return (
      <div className="space-y-6">
        <SectionHeader
          title="Cash Flow Forecasting Agent"
          subtitle="7, 30, 60, and 90-day projections across verified cash, weighted AR, AP, payroll & tax"
          badge={<Badge variant="amber">Projection — Not Guaranteed</Badge>}
        />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {cashflow.forecasts.map((f: any) => (
            <Card key={f.horizon_days} className="p-5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase text-slate-500">{f.horizon_days}-Day Forecast</span>
                <Badge variant={f.risk_flag ? "rose" : "emerald"}>{f.confidence_level} conf.</Badge>
              </div>
              <div className="text-2xl font-bold text-[#0B1736]">{formatMoney(f.projected_ending_cash, cur)}</div>
              <div className="text-xs text-slate-500">
                In: {formatMoney(f.expected_inflows, cur)} • Out: {formatMoney(f.expected_outflows, cur)}
              </div>
              {f.recommendations?.length > 0 && (
                <div className="pt-2 border-t border-slate-100 text-[11px] text-amber-800">
                  {f.recommendations[0]}
                </div>
              )}
            </Card>
          ))}
        </div>
        <Card className="p-5">
          <h3 className="mb-4 text-base font-bold text-[#0B1736]">Inflows vs Outflows & Ending Cash</h3>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" />
                <XAxis dataKey="horizon" />
                <YAxis />
                <Tooltip formatter={(val: any) => formatMoney(val, cur)} />
                <Bar dataKey="Inflows" fill="#059669" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Outflows" fill="#2563EB" radius={[4, 4, 0, 0]} />
                <Bar dataKey="EndingCash" fill="#0B1736" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
    );
  }

  if (mode === "expenses" && expenses) {
    return (
      <div className="space-y-6">
        <SectionHeader
          title="Expense Management Agent"
          subtitle="Categorized operational spend with automatic unusual spike & duplicate bill detection"
          actions={
            user.permissions.includes("expenses:write") && (
              <Button size="sm" onClick={() => setExpOpen(true)}>
                <Plus className="h-3.5 w-3.5" /> Record Expense
              </Button>
            )
          }
        />
        <div className="grid gap-4 sm:grid-cols-3">
          <StatCard label="Total Recorded Expenses" value={formatMoney(expenses.total_expenses, cur)} accent="sapphire" icon={<Receipt className="h-4 w-4" />} />
          <StatCard label="Categories Tracked" value={String(expenses.category_breakdown.length)} accent="navy" />
          <StatCard
            label="Unusual / Duplicate Alerts"
            value={String(expenses.items.filter((i: any) => i.is_unusual || i.is_duplicate_flag).length)}
            accent="amber"
            icon={<AlertTriangle className="h-4 w-4" />}
          />
        </div>
        <Card className="overflow-hidden">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-[11px] font-bold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Vendor</th>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">AI Anomaly Check</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {expenses.items.map((e: any) => (
                <tr key={e.id}>
                  <td className="px-4 py-3 text-xs text-slate-500">{e.expense_date}</td>
                  <td className="px-4 py-3 font-semibold">{e.category_name}</td>
                  <td className="px-4 py-3">{e.vendor_name}</td>
                  <td className="px-4 py-3 font-bold">{formatMoney(e.amount, cur)}</td>
                  <td className="px-4 py-3">
                    {e.is_unusual && <Badge variant="amber">Unusual Spike</Badge>}
                    {e.is_duplicate_flag && <Badge variant="rose">Possible Duplicate</Badge>}
                    {!e.is_unusual && !e.is_duplicate_flag && <Badge variant="emerald">Normal</Badge>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Modal open={expOpen} onClose={() => setExpOpen(false)} title="Record Operational Expense">
          <form onSubmit={addExpense} className="space-y-3">
            <select value={expForm.category_name} onChange={(e) => setExpForm({ ...expForm, category_name: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm">
              {["Rent", "Electricity", "Raw Materials", "Transport", "Software Subscriptions", "Marketing", "Maintenance"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
            <input required placeholder="Vendor Name" value={expForm.vendor_name} onChange={(e) => setExpForm({ ...expForm, vendor_name: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
            <input type="date" value={expForm.expense_date} onChange={(e) => setExpForm({ ...expForm, expense_date: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
            <input required type="number" step="0.01" placeholder="Amount" value={expForm.amount} onChange={(e) => setExpForm({ ...expForm, amount: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
            <Button type="submit" variant="emerald" className="w-full">Save Expense</Button>
          </form>
        </Modal>
      </div>
    );
  }

  if (mode === "tax" && tax) {
    return (
      <div className="space-y-6">
        <SectionHeader
          title="Tax & Compliance Assistant"
          subtitle={`Jurisdiction: ${tax.regime} • Deterministic calculations from validated invoices`}
          badge={<Badge variant="amber">CA / Tax Review Required</Badge>}
        />
        <div className="grid gap-4 sm:grid-cols-3">
          <StatCard label="Output Tax (Sales)" value={formatMoney(tax.computed_output_tax, cur)} accent="sapphire" />
          <StatCard label="Input Tax Credit (Purchases)" value={formatMoney(tax.computed_input_credit, cur)} accent="emerald" />
          <StatCard label="Net Estimated Liability" value={formatMoney(tax.computed_net_estimated, cur)} accent="amber" />
        </div>
        <Card className="p-5">
          <p className="mb-4 text-xs text-slate-600">{tax.disclaimer}</p>
          <div className="space-y-2">
            {tax.records.map((r: any) => (
              <div key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 p-3.5 text-sm">
                <div>
                  <span className="font-bold text-[#0B1736]">{r.tax_type}</span> • Period {r.period_label}
                  <div className="text-xs text-slate-500">Filing Due: {r.filing_due_date} • Missing Docs: {r.missing_docs_count}</div>
                </div>
                <div className="flex items-center gap-3">
                  <span className="font-bold">{formatMoney(r.net_liability, cur)}</span>
                  <Badge variant="amber">{r.status}</Badge>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    );
  }

  if (mode === "reports" && reports) {
    return (
      <div className="space-y-6">
        <SectionHeader
          title="Financial Reporting Agent"
          subtitle="Auditable P&L, Balance Snapshot & CSV/PDF Exports traceable to underlying transactions"
          actions={
            <>
              <Button size="sm" variant="secondary" onClick={() => window.print()}>
                <Printer className="h-3.5 w-3.5" /> Print / Save PDF
              </Button>
              <Button size="sm" variant="emerald" onClick={downloadCsv}>
                <Download className="h-3.5 w-3.5" /> Export Verified Invoices CSV
              </Button>
            </>
          }
        />
        <div className="grid gap-6 md:grid-cols-2">
          <Card className="p-5 space-y-3">
            <h3 className="font-bold text-[#0B1736]">Profit & Loss Summary</h3>
            <div className="space-y-2 text-sm">
              <div className="flex justify-between py-1.5 border-b border-slate-100">
                <span className="text-slate-600">Recognized Revenue (Excl. Tax)</span>
                <span className="font-bold text-emerald-700">{formatMoney(reports.pnl.recognized_revenue, cur)}</span>
              </div>
              <div className="flex justify-between py-1.5 border-b border-slate-100">
                <span className="text-slate-600">Purchase Costs (AP)</span>
                <span className="font-semibold">{formatMoney(reports.pnl.purchase_costs, cur)}</span>
              </div>
              <div className="flex justify-between py-1.5 border-b border-slate-100">
                <span className="text-slate-600">Operating Expenses</span>
                <span className="font-semibold">{formatMoney(reports.pnl.operating_expenses, cur)}</span>
              </div>
              <div className="flex justify-between py-1.5 border-b border-slate-100">
                <span className="text-slate-600">Payroll Expenses</span>
                <span className="font-semibold">{formatMoney(reports.pnl.payroll_expenses, cur)}</span>
              </div>
              <div className="flex justify-between pt-2 text-base font-bold text-[#0B1736]">
                <span>Net Operating Profit</span>
                <span>{formatMoney(reports.pnl.net_operating_profit, cur)}</span>
              </div>
            </div>
          </Card>
          <Card className="p-5 space-y-3">
            <h3 className="font-bold text-[#0B1736]">Balance Sheet Snapshot</h3>
            <div className="space-y-2 text-sm">
              <div className="flex justify-between py-1.5 border-b border-slate-100">
                <span className="text-slate-600">Verified Cash & Bank</span>
                <span className="font-bold text-emerald-700">{formatMoney(reports.balance_snapshot.verified_cash, cur)}</span>
              </div>
              <div className="flex justify-between py-1.5 border-b border-slate-100">
                <span className="text-slate-600">Accounts Receivable</span>
                <span className="font-bold text-blue-700">{formatMoney(reports.balance_snapshot.accounts_receivable, cur)}</span>
              </div>
              <div className="flex justify-between py-1.5 border-b border-slate-100">
                <span className="text-slate-600">Accounts Payable</span>
                <span className="font-bold text-amber-700">{formatMoney(reports.balance_snapshot.accounts_payable, cur)}</span>
              </div>
            </div>
          </Card>
        </div>
      </div>
    );
  }

  return <div className="py-12 text-center text-sm text-slate-400">Loading financial module...</div>;
}

export function PayrollView({ user }: { user: AuthUser }) {
  const cur = user.currency || "INR";
  const [employees, setEmployees] = useState<any[]>([]);
  const [payroll, setPayroll] = useState<any[]>([]);

  useEffect(() => {
    Promise.all([
      apiFetch<any[]>("/api/finance/employees"),
      apiFetch<any[]>("/api/finance/payroll"),
    ]).then(([e, p]) => {
      setEmployees(e);
      setPayroll(p);
    });
  }, []);

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Payroll & Employee Records"
        subtitle="Access strictly restricted to Owner, Finance Manager, Payroll Admin & Limited HR"
        badge={<Badge variant="purple"><Lock className="h-3 w-3" /> Role-Isolated</Badge>}
      />
      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-3.5 font-bold text-sm text-[#0B1736]">
          Employee Directory & Compensation ({employees.length})
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-[11px] font-bold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Employee</th>
                <th className="px-4 py-3">Department</th>
                <th className="px-4 py-3">Base + Allowances</th>
                <th className="px-4 py-3">Deductions</th>
                <th className="px-4 py-3">Net Monthly</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {employees.map((e) => (
                <tr key={e.id}>
                  <td className="px-4 py-3 font-mono text-xs">{e.employee_code}</td>
                  <td className="px-4 py-3 font-bold text-[#0B1736]">{e.full_name}</td>
                  <td className="px-4 py-3 text-xs">{e.department} • {e.designation}</td>
                  <td className="px-4 py-3">{formatMoney(Number(e.base_salary) + Number(e.allowances), cur)}</td>
                  <td className="px-4 py-3 text-rose-600">{formatMoney(e.deductions, cur)}</td>
                  <td className="px-4 py-3 font-bold text-emerald-700">{formatMoney(e.net_monthly, cur)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-3.5 font-bold text-sm text-[#0B1736]">
          Payroll Period Obligations ({payroll.length})
        </div>
        <div className="divide-y divide-slate-100">
          {payroll.map((p) => (
            <div key={p.id} className="flex items-center justify-between px-5 py-3 text-sm">
              <div>
                <span className="font-bold text-[#0B1736]">{p.employee_name}</span> • {p.period_label}
              </div>
              <div className="flex items-center gap-3">
                <span className="font-bold">{formatMoney(p.net_payable, cur)}</span>
                <Badge variant={p.payment_status === "paid" ? "emerald" : "amber"}>{p.payment_status}</Badge>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function ApprovalsAndGovernanceView({
  mode,
  user,
  onSyncTrigger,
}: {
  mode: "approvals" | "governance";
  user: AuthUser;
  onSyncTrigger: () => void;
}) {
  const cur = user.currency || "INR";
  const [batches, setBatches] = useState<any[]>([]);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [team, setTeam] = useState<any[]>([]);
  const [audit, setAudit] = useState<any[]>([]);
  const [integrations, setIntegrations] = useState<any[]>([]);
  const [companyInfo, setCompanyInfo] = useState<any>(null);
  const [memberOpen, setMemberOpen] = useState(false);
  const [mfaSetup, setMfaSetup] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [mfaOtp, setMfaOtp] = useState("");
  const [mfaActive, setMfaActive] = useState(Boolean(user.mfa_enabled));
  const [execBatchId, setExecBatchId] = useState<string | null>(null);
  const [execOtp, setExecOtp] = useState("");
  const [probeMsg, setProbeMsg] = useState<string | null>(null);
  const [memberForm, setMemberForm] = useState({
    full_name: "",
    email: "",
    password: "DemoUser@2026",
    role_code: "ar_executive",
  });
  const [toast, setToast] = useState<string | null>(null);

  async function load() {
    if (mode === "approvals") {
      const [b, a] = await Promise.all([
        user.permissions.includes("purchase_invoices:view") ? apiFetch<any[]>("/api/payments/proposals") : Promise.resolve([]),
        apiFetch<any[]>("/api/ai/approvals"),
      ]);
      setBatches(b);
      setApprovals(a);
    } else {
      const [t, au, integ, comp] = await Promise.all([
        user.permissions.includes("users:manage") ? apiFetch<any[]>("/api/companies/team") : Promise.resolve([]),
        user.permissions.includes("audit:view") ? apiFetch<any[]>("/api/ai/audit-logs") : Promise.resolve([]),
        apiFetch<any[]>("/api/companies/integrations"),
        apiFetch<any>("/api/companies"),
      ]);
      setTeam(t);
      setAudit(au);
      setIntegrations(integ);
      setCompanyInfo(comp);
    }
  }

  useEffect(() => {
    load();
  }, [mode]);

  async function approveBatch(id: string) {
    await apiFetch(`/api/payments/approvals/${id}?approve=true`, { method: "POST" });
    setToast("Supplier payment batch approved. Ready for authorized execution.");
    load();
    onSyncTrigger();
  }

  async function executeBatch(id: string, otpCode?: string) {
    try {
      const res: any = await apiFetch(`/api/payments/execute/${id}`, {
        method: "POST",
        body: JSON.stringify({ otp_code: otpCode || null }),
      });
      setExecBatchId(null);
      setExecOtp("");
      setToast(
        `Payout executed (${res.status} • Ref: ${res.gateway?.provider_confirmation_ref}${
          res.mfa_verified ? " • 2FA Verified" : ""
        }).`
      );
      load();
      onSyncTrigger();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Execution failed";
      if (msg.toLowerCase().includes("mfa") || msg.toLowerCase().includes("otp")) {
        setExecBatchId(id);
      } else {
        setToast(msg);
      }
    }
  }

  if (mode === "approvals") {
    return (
      <div className="space-y-6">
        <SectionHeader
          title="Payments & Maker-Checker Approvals"
          subtitle="AI never initiates bank transfers directly • All payouts require authorized approval"
          badge={<Badge variant="amber">Maker-Checker Guarded</Badge>}
        />
        {toast && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900">
            {toast}
          </div>
        )}

        <Card className="p-5 space-y-3">
          <h3 className="font-bold text-[#0B1736]">Supplier Payment Batches</h3>
          {batches.map((b) => (
            <div key={b.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 p-3.5 text-sm">
              <div>
                <div className="font-bold text-[#0B1736]">{b.batch_reference} — {b.beneficiary_name}</div>
                <div className="text-xs text-slate-500">
                  Invoice {b.invoice_number} • Account {b.beneficiary_account_masked} • Duplicate Check: Passed
                </div>
              </div>
              <div className="flex items-center gap-2">
                <span className="font-bold">{formatMoney(b.amount, cur)}</span>
                <Badge variant={b.status === "executed_sandbox" ? "emerald" : b.status === "approved_ready" ? "sapphire" : "amber"}>
                  {b.status}
                </Badge>
                {b.status === "pending_approval" && user.permissions.includes("payments:approve") && (
                  <Button size="sm" variant="emerald" onClick={() => approveBatch(b.id)}>Approve</Button>
                )}
                {b.status === "approved_ready" && user.permissions.includes("payments:execute") && (
                  <Button
                    size="sm"
                    onClick={() => {
                      if (mfaActive) {
                        setExecBatchId(b.id);
                      } else {
                        executeBatch(b.id);
                      }
                    }}
                  >
                    Execute Payout {mfaActive ? "(2FA)" : "(Sandbox)"}
                  </Button>
                )}
              </div>
            </div>
          ))}
          {batches.length === 0 && <p className="text-xs text-slate-400">No supplier payment batches staged yet.</p>}
        </Card>

        <Card className="p-5 space-y-2.5">
          <h3 className="font-bold text-[#0B1736]">All Platform Approval Requests</h3>
          {approvals.map((a) => (
            <div key={a.id} className="flex items-center justify-between rounded-xl border border-slate-100 p-3 text-xs">
              <div>
                <div className="font-bold text-[#0B1736]">{a.title}</div>
                <div className="text-slate-500">{a.summary}</div>
              </div>
              <Badge variant={a.status === "approved" ? "emerald" : a.status === "pending" ? "amber" : "rose"}>
                {a.status}
              </Badge>
            </div>
          ))}
        </Card>

        <Modal open={Boolean(execBatchId)} onClose={() => setExecBatchId(null)} title="2FA Step-Up Required for Payout">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (execBatchId) executeBatch(execBatchId, execOtp);
            }}
            className="space-y-4"
          >
            <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-xs text-amber-900">
              Enter the 6-digit TOTP code from your Authenticator app to authorize releasing this supplier payout.
            </div>
            <input
              required
              maxLength={6}
              placeholder="6-digit OTP (e.g. 123456)"
              value={execOtp}
              onChange={(e) => setExecOtp(e.target.value)}
              className="w-full rounded-xl border border-slate-200 p-3 text-center font-mono text-lg tracking-widest"
            />
            <Button type="submit" variant="emerald" className="w-full">
              Verify 2FA & Execute Payout
            </Button>
          </form>
        </Modal>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Team RBAC, Integrations & Audit Trail"
        subtitle="Least-privilege role management, multi-market configuration, sandbox transparency & immutable audit log"
        actions={
          user.permissions.includes("users:manage") && (
            <Button size="sm" onClick={() => setMemberOpen(true)}>
              <UserPlus className="h-3.5 w-3.5" /> Add Team Member
            </Button>
          )
        }
      />
      {toast && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900">
          {toast}
        </div>
      )}

      {companyInfo && user.permissions.includes("company:manage") && (
        <Card className="p-5 space-y-3">
          <h3 className="font-bold text-[#0B1736]">Company Configuration (India / UAE / Europe Ready)</h3>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              await apiFetch(`/api/companies/${companyInfo.id}/settings`, {
                method: "PUT",
                body: JSON.stringify({
                  name: companyInfo.name,
                  country: companyInfo.country,
                  currency: companyInfo.currency,
                  tax_regime: companyInfo.tax_regime,
                  industry: companyInfo.industry,
                }),
              });
              setToast("Company configuration updated.");
            }}
            className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5 items-end"
          >
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-500">Company Name</label>
              <input value={companyInfo.name} onChange={(e) => setCompanyInfo({ ...companyInfo, name: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2 text-xs" />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-500">Market</label>
              <select
                value={companyInfo.country}
                onChange={(e) => {
                  const c = e.target.value;
                  setCompanyInfo({
                    ...companyInfo,
                    country: c,
                    currency: c === "IN" ? "INR" : c === "AE" ? "AED" : "EUR",
                    tax_regime: c === "IN" ? "India GST" : c === "AE" ? "UAE VAT (5%)" : "EU VAT",
                  });
                }}
                className="w-full rounded-xl border border-slate-200 p-2 text-xs"
              >
                <option value="IN">India (INR • GST)</option>
                <option value="AE">UAE (AED • VAT)</option>
                <option value="EU">Europe (EUR • VAT)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-500">Tax Regime</label>
              <input value={companyInfo.tax_regime} onChange={(e) => setCompanyInfo({ ...companyInfo, tax_regime: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2 text-xs" />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-slate-500">Industry</label>
              <input value={companyInfo.industry} onChange={(e) => setCompanyInfo({ ...companyInfo, industry: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2 text-xs" />
            </div>
            <Button type="submit" size="sm" variant="emerald">Save Settings</Button>
          </form>
        </Card>
      )}

      <Modal open={memberOpen} onClose={() => setMemberOpen(false)} title="Add Finance Team Member">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await apiFetch("/api/companies/team", { method: "POST", body: JSON.stringify(memberForm) });
            setMemberOpen(false);
            setMemberForm({ full_name: "", email: "", password: "DemoUser@2026", role_code: "ar_executive" });
            setToast("Team member created with assigned RBAC permissions.");
            load();
          }}
          className="space-y-3"
        >
          <input required placeholder="Full Name" value={memberForm.full_name} onChange={(e) => setMemberForm({ ...memberForm, full_name: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
          <input required type="email" placeholder="Work Email" value={memberForm.email} onChange={(e) => setMemberForm({ ...memberForm, email: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
          <select value={memberForm.role_code} onChange={(e) => setMemberForm({ ...memberForm, role_code: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm">
            <option value="finance_manager">Finance Manager</option>
            <option value="ar_executive">Accounts Receivable Executive</option>
            <option value="ap_executive">Accounts Payable Executive</option>
            <option value="accountant">Accountant</option>
            <option value="payroll_admin">Payroll Administrator</option>
            <option value="hr_limited">HR Administrator (Limited Payroll)</option>
            <option value="auditor">Read-only Auditor</option>
          </select>
          <input required type="password" minLength={6} value={memberForm.password} onChange={(e) => setMemberForm({ ...memberForm, password: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
          <Button type="submit" variant="emerald" className="w-full">Create Team Member</Button>
        </form>
      </Modal>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2 font-bold text-[#0B1736]">
            <Users className="h-4 w-4 text-blue-600" /> Workspace Team ({team.length})
          </div>
          {team.map((u) => (
            <div key={u.id} className="flex items-center justify-between rounded-xl border border-slate-100 p-3 text-xs">
              <div>
                <div className="font-bold text-[#0B1736]">{u.full_name}</div>
                <div className="text-slate-500">{u.email}</div>
              </div>
              <Badge variant="sapphire">{u.role_name}</Badge>
            </div>
          ))}
          {team.length === 0 && <p className="text-xs text-slate-400">Team management requires Owner permissions.</p>}
        </Card>

        <Card className="p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 font-bold text-[#0B1736]">
              <ShieldCheck className="h-4 w-4 text-emerald-600" /> Connected Adapters (Live & Sandbox)
            </div>
            {probeMsg && <span className="text-[11px] font-medium text-blue-700">{probeMsg}</span>}
          </div>
          {integrations.map((i) => (
            <div key={i.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 p-3 text-xs">
              <div>
                <div className="font-bold text-[#0B1736]">{i.provider_name}</div>
                <div className="uppercase text-[10px] text-slate-400">{i.category} • mode: {i.mode}</div>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={i.status === "live_configured" ? "emerald" : "amber"}>{i.status}</Badge>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={async () => {
                    const res: any = await apiFetch(`/api/companies/integrations/${i.id}/sync-test`, { method: "POST" });
                    setProbeMsg(`${i.provider_name}: ${res.message}`);
                  }}
                >
                  Probe
                </Button>
                {user.permissions.includes("company:manage") && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={async () => {
                      const nextMode = i.mode === "sandbox" ? "live" : "sandbox";
                      const res: any = await apiFetch(`/api/companies/integrations/${i.id}/configure`, {
                        method: "POST",
                        body: JSON.stringify({ mode: nextMode }),
                      });
                      setProbeMsg(`${i.provider_name}: ${res.probe?.message}`);
                      load();
                    }}
                  >
                    Switch Mode
                  </Button>
                )}
              </div>
            </div>
          ))}
        </Card>
      </div>

      {/* 2FA / TOTP Step-Up Configuration Card */}
      <Card className="p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-bold text-[#0B1736] flex items-center gap-2">
              <Lock className="h-4 w-4 text-blue-600" /> 2FA / TOTP Step-Up Security for Payouts
            </h3>
            <p className="text-xs text-slate-500">
              Require a 6-digit Authenticator OTP code before executing approved supplier bank payouts.
            </p>
          </div>
          <Badge variant={mfaActive ? "emerald" : "amber"}>{mfaActive ? "2FA Enabled" : "2FA Not Enabled"}</Badge>
        </div>
        {!mfaActive && !mfaSetup && (
          <Button
            size="sm"
            onClick={async () => {
              const res = await apiFetch<{ secret: string; otpauth_uri: string }>("/api/auth/mfa/setup", {
                method: "POST",
              });
              setMfaSetup(res);
            }}
          >
            Setup TOTP Authenticator
          </Button>
        )}
        {mfaSetup && !mfaActive && (
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-3 text-xs">
            <div>
              <strong>Secret Key (Add to Google Authenticator / Authy):</strong>{" "}
              <code className="rounded bg-white px-2 py-0.5 font-mono font-bold border border-slate-200">{mfaSetup.secret}</code>
            </div>
            <div className="truncate text-[11px] text-slate-500">URI: {mfaSetup.otpauth_uri}</div>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                await apiFetch("/api/auth/mfa/enable", {
                  method: "POST",
                  body: JSON.stringify({ otp_code: mfaOtp }),
                });
                setMfaActive(true);
                setMfaSetup(null);
                setMfaOtp("");
                const tok = getStoredToken();
                if (tok) setAuthSession(tok, { ...user, mfa_enabled: true });
                setToast("2FA TOTP enabled! Future payout executions will require your 6-digit OTP.");
              }}
              className="flex gap-2 max-w-sm"
            >
              <input
                required
                maxLength={6}
                placeholder="Enter 6-digit code"
                value={mfaOtp}
                onChange={(e) => setMfaOtp(e.target.value)}
                className="flex-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 font-mono text-sm"
              />
              <Button type="submit" size="sm" variant="emerald">Enable 2FA</Button>
            </form>
          </div>
        )}
      </Card>

      <Card className="p-5 space-y-2.5">
        <h3 className="font-bold text-[#0B1736]">Immutable Audit Log</h3>
        <div className="max-h-72 overflow-y-auto space-y-2">
          {audit.map((a) => (
            <div key={a.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs">
              <div>
                <span className="font-mono font-bold text-[#0B1736]">{a.action}</span>
                <span className="ml-2 text-slate-500">{a.entity_type}</span>
              </div>
              <span className="text-[11px] text-slate-400">{new Date(a.created_at).toLocaleString()}</span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
