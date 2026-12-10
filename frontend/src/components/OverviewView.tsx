"use client";

import React from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  Landmark,
  RefreshCw,
  ShieldCheck,
  TrendingUp,
  Wallet,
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
import { AuthUser } from "@/lib/api";
import { AGING_LABELS, formatMoney, formatShortMoney } from "@/lib/format";
import { Badge, Button, Card, SectionHeader, StatCard } from "./ui/Primitives";

export interface OverviewData {
  finance?: any;
  recovery?: any;
  events: any[];
  approvals: any[];
  cashflow?: any;
}

export function OverviewView({
  user,
  data,
  onNavigate,
  onRefresh,
}: {
  user: AuthUser;
  data: OverviewData;
  onNavigate: (tab: string) => void;
  onRefresh: () => void;
}) {
  const cur = user.currency || "INR";
  const fin = data.finance;
  const rec = data.recovery;
  const pendingApprovals = data.approvals.filter((a) => a.status === "pending");

  const SHORT_AGING_LABELS: Record<string, string> = {
    upcoming: "Upcoming",
    due_today: "Due Today",
    due_7d: "Due ≤7d",
    overdue_1_15: "1–15d",
    overdue_16_30: "16–30d",
    overdue_31_60: "31–60d",
    overdue_60_plus: "60+d",
    partially_paid: "Partial",
    fully_paid: "Paid",
    disputed: "Disputed",
  };

  const agingChart = (rec?.aging_breakdown || [])
    .filter((b: any) => Number(b.amount) > 0)
    .map((b: any) => ({
      name: SHORT_AGING_LABELS[b.bucket] || AGING_LABELS[b.bucket] || b.bucket,
      amount: Number(b.amount),
      count: b.count,
    }));

  const cashflowChart = (data.cashflow?.forecasts || []).map((f: any) => ({
    horizon: `${f.horizon_days}d`,
    Inflows: Number(f.expected_inflows),
    Outflows: Number(f.expected_outflows),
    ProjectedCash: Number(f.projected_ending_cash),
  }));

  return (
    <div className="space-y-6">
      <SectionHeader
        title={`Welcome back, ${user.full_name.split(" ")[0]}`}
        subtitle={`${user.company_name} • Real-time verified financial state across AI Recovery & AI Finance`}
        badge={
          <>
            <Badge variant="emerald">Shared Ledger Synced</Badge>
            {user.role_code === "owner" && <Badge variant="sapphire">Super Admin • Made by Raj</Badge>}
          </>
        }
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={onRefresh}>
              <RefreshCw className="h-3.5 w-3.5" /> Refresh Live Data
            </Button>
            {user.permissions.includes("ai:use") && (
              <Button size="sm" onClick={() => onNavigate("assistant")}>
                Ask AI FinanceOS
              </Button>
            )}
          </>
        }
      />

      {/* Restricted HR Notice if HR Limited */}
      {!fin && !rec && (
        <Card className="border-amber-200 bg-amber-50/70 p-6">
          <div className="flex items-start gap-3">
            <ShieldCheck className="mt-0.5 h-6 w-6 text-amber-700" />
            <div>
              <h3 className="font-bold text-[#0B1736]">Role-Restricted Payroll Workspace</h3>
              <p className="mt-1 text-sm text-slate-600">
                Your role (<strong>{user.role_name}</strong>) is authorized exclusively for Employee Records and
                Payroll Administration. General company cash balances, bank accounts, and AR/AP are strictly isolated.
              </p>
              <Button className="mt-4" size="sm" onClick={() => onNavigate("payroll")}>
                Open Payroll & Employees
              </Button>
            </div>
          </div>
        </Card>
      )}

      {/* Guided Onboarding for Freshly Registered Workspaces */}
      {fin && Number(fin.total_invoiced_ar) === 0 && Number(fin.accounts_payable) === 0 && (
        <Card className="border-emerald-200 bg-emerald-50/50 p-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h3 className="text-sm font-bold text-[#0B1736]">Quick 3-Step Workspace Setup</h3>
              <p className="mt-0.5 text-xs text-slate-600">
                Your isolated company workspace is ready! Start by adding customers, uploading your first invoice, or importing a bank CSV.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="emerald" onClick={() => onNavigate("customers")}>
                1. Add Customers
              </Button>
              <Button size="sm" variant="secondary" onClick={() => onNavigate("invoices")}>
                2. Upload / Create Invoice
              </Button>
              <Button size="sm" variant="secondary" onClick={() => onNavigate("banking")}>
                3. Import Bank CSV
              </Button>
            </div>
          </div>
        </Card>
      )}

      {/* Flagship Cross-Module Sync Banner */}
      {(fin || rec) && (
        <Card className="overflow-hidden border-blue-200/80 bg-gradient-to-r from-[#0B1736] via-[#132959] to-[#0E4B45] p-5 text-white">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-emerald-400/20 px-2.5 py-0.5 text-[11px] font-bold text-emerald-300 border border-emerald-400/30">
                  AUTOMATIC FINANCIAL SYNCHRONIZATION
                </span>
                {fin?.unreconciled_transactions > 0 && (
                  <span className="rounded-full bg-amber-400/20 px-2.5 py-0.5 text-[11px] font-bold text-amber-200 border border-amber-400/30">
                    {fin.unreconciled_transactions} Bank Match(es) Ready
                  </span>
                )}
              </div>
              <h2 className="text-lg font-bold">
                One payment, one authoritative ledger — both AI Recovery & AI Finance update together.
              </h2>
              <p className="text-xs text-slate-300 max-w-2xl">
                Review overdue receivables in AI Recovery, approve reminders or payment plans, then confirm bank
                deposits in Reconciliation to watch cash balance and recovery metrics sync instantaneously.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {rec && (
                <Button variant="emerald" size="sm" onClick={() => onNavigate("recovery")}>
                  AI Recovery ({rec.total_overdue_invoices} Overdue)
                </Button>
              )}
              {user.permissions.includes("banking:view") && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => onNavigate("banking")}
                >
                  Bank Reconciliation ({fin?.unreconciled_transactions ?? 0})
                </Button>
              )}
            </div>
          </div>
        </Card>
      )}

      {/* Primary KPI Grid */}
      {(fin || rec) && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {fin && (
            <StatCard
              label="Verified Cash Balance"
              value={formatMoney(fin.cash_balance, cur)}
              subtext="Confirmed across connected bank accounts"
              accent="emerald"
              icon={<Wallet className="h-4 w-4" />}
            />
          )}
          <StatCard
            label="Accounts Receivable"
            value={formatMoney(fin ? fin.accounts_receivable : rec?.total_outstanding_amount, cur)}
            subtext={`Recovery Rate: ${fin ? fin.recovery_rate_pct : rec?.recovery_rate_pct}%`}
            accent="sapphire"
            icon={<ArrowDownRight className="h-4 w-4" />}
          />
          <StatCard
            label="Overdue Receivables"
            value={formatMoney(fin ? fin.overdue_receivables : rec?.total_overdue_amount, cur)}
            subtext={`${fin ? fin.overdue_invoices_count : rec?.total_overdue_invoices} overdue invoice(s)`}
            accent="rose"
            icon={<AlertTriangle className="h-4 w-4" />}
            badge={<Badge variant="rose">AI Recovery</Badge>}
          />
          {fin && (
            <StatCard
              label="Accounts Payable"
              value={formatMoney(fin.accounts_payable, cur)}
              subtext={`Due ≤ 7 days: ${formatShortMoney(fin.upcoming_ap_7d, cur)}`}
              accent="amber"
              icon={<ArrowUpRight className="h-4 w-4" />}
              badge={<Badge variant="sapphire">AI Finance</Badge>}
            />
          )}
        </div>
      )}

      {/* Secondary Operational Metrics */}
      {fin && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card className="p-4 flex items-center justify-between">
            <div>
              <div className="text-xs font-semibold text-slate-500">Tax Liability (Pending)</div>
              <div className="mt-1 text-lg font-bold text-[#0B1736]">{formatMoney(fin.tax_liability_pending, cur)}</div>
            </div>
            <Badge variant="amber">GST / VAT</Badge>
          </Card>
          <Card className="p-4 flex items-center justify-between">
            <div>
              <div className="text-xs font-semibold text-slate-500">Monthly Expenses</div>
              <div className="mt-1 text-lg font-bold text-[#0B1736]">{formatMoney(fin.total_expenses, cur)}</div>
            </div>
            <Badge variant="neutral">Tracked</Badge>
          </Card>
          <Card className="p-4 flex items-center justify-between">
            <div>
              <div className="text-xs font-semibold text-slate-500">Payroll Obligations</div>
              <div className="mt-1 text-lg font-bold text-[#0B1736]">{formatMoney(fin.payroll_obligations_pending, cur)}</div>
            </div>
            <Badge variant="sapphire">Payroll</Badge>
          </Card>
          <Card className="p-4 flex items-center justify-between">
            <div>
              <div className="text-xs font-semibold text-slate-500">Pending Approvals</div>
              <div className="mt-1 text-lg font-bold text-[#0B1736]">{pendingApprovals.length}</div>
            </div>
            <Button size="sm" variant="secondary" onClick={() => onNavigate("approvals")}>
              Review
            </Button>
          </Card>
        </div>
      )}

      {/* Charts Row */}
      {(agingChart.length > 0 || cashflowChart.length > 0) && (
        <div className="grid gap-6 xl:grid-cols-2">
          {agingChart.length > 0 && (
            <Card className="p-5">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h3 className="text-base font-bold text-[#0B1736]">Receivables Aging Breakdown</h3>
                  <p className="text-xs text-slate-500">Live Module 1 (AI Recovery) classification</p>
                </div>
                <Badge variant="emerald">AI Recovery</Badge>
              </div>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={agingChart} margin={{ top: 10, right: 16, left: 4, bottom: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" />
                    <XAxis dataKey="name" interval={0} tick={{ fontSize: 10, fill: "#64748B" }} />
                    <YAxis tickFormatter={(v) => formatShortMoney(v, cur)} tick={{ fontSize: 11, fill: "#64748B" }} width={82} />
                    <Tooltip formatter={(val: any) => formatMoney(val, cur)} />
                    <Bar dataKey="amount" fill="#059669" radius={[6, 6, 0, 0]} maxBarSize={44} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          {cashflowChart.length > 0 && (
            <Card className="p-5">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h3 className="text-base font-bold text-[#0B1736]">Cash Flow Projection (7–90 Days)</h3>
                  <p className="text-xs text-slate-500">Inflows vs outflows based on recorded obligations</p>
                </div>
                <Badge variant="sapphire">AI Finance</Badge>
              </div>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={cashflowChart} margin={{ top: 10, right: 24, left: 4, bottom: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" />
                    <XAxis dataKey="horizon" interval={0} tick={{ fontSize: 11, fill: "#64748B" }} />
                    <YAxis tickFormatter={(v) => formatShortMoney(v, cur)} tick={{ fontSize: 11, fill: "#64748B" }} width={82} />
                    <Tooltip formatter={(val: any) => formatMoney(val, cur)} />
                    <Bar dataKey="Inflows" fill="#059669" radius={[4, 4, 0, 0]} maxBarSize={28} />
                    <Bar dataKey="Outflows" fill="#2563EB" radius={[4, 4, 0, 0]} maxBarSize={28} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}
        </div>
      )}

      {/* Event-Driven Sync Feed + Action Queue */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-blue-600" />
              <h3 className="text-base font-bold text-[#0B1736]">Cross-Module Event Sync Stream</h3>
            </div>
            <Badge variant="neutral">Event-Driven</Badge>
          </div>
          <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
            {data.events.slice(0, 8).map((ev) => (
              <div
                key={ev.id}
                className="flex items-start justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/70 p-3"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-[#0B1736]">{ev.event_name}</span>
                    <Badge variant={ev.source_module === "recovery" ? "emerald" : "sapphire"}>
                      {ev.source_module}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    {ev.payload?.invoice_number ? `Invoice ${ev.payload.invoice_number}` : ev.entity_type}
                    {ev.payload?.amount ? ` • ${formatMoney(ev.payload.amount, cur)}` : ""}
                  </p>
                </div>
                <span className="text-[10px] text-slate-400 whitespace-nowrap">
                  {new Date(ev.created_at).toLocaleTimeString()}
                </span>
              </div>
            ))}
            {data.events.length === 0 && (
              <p className="py-6 text-center text-xs text-slate-400">No domain events yet.</p>
            )}
          </div>
        </Card>

        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Landmark className="h-4 w-4 text-emerald-600" />
              <h3 className="text-base font-bold text-[#0B1736]">Human-in-the-Loop Approvals</h3>
            </div>
            <Badge variant={pendingApprovals.length > 0 ? "amber" : "emerald"}>
              {pendingApprovals.length} Pending
            </Badge>
          </div>
          <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
            {data.approvals.slice(0, 6).map((ap) => (
              <div
                key={ap.id}
                className="flex items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/70 p-3"
              >
                <div className="min-w-0">
                  <div className="truncate text-xs font-bold text-[#0B1736]">{ap.title}</div>
                  <div className="truncate text-[11px] text-slate-500">{ap.summary}</div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <Badge variant={ap.status === "pending" ? "amber" : ap.status === "approved" ? "emerald" : "rose"}>
                    {ap.status}
                  </Badge>
                </div>
              </div>
            ))}
            {data.approvals.length === 0 && (
              <div className="py-6 text-center text-xs text-slate-400 flex flex-col items-center gap-1">
                <CheckCircle2 className="h-5 w-5 text-emerald-500" /> All workflow items reviewed.
              </div>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
