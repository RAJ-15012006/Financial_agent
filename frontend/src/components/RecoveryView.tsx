"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  Check,
  Clock,
  Handshake,
  Mail,
  MessageSquare,
  PauseCircle,
  RefreshCw,
  Scale,
  Send,
  ShieldAlert,
} from "lucide-react";
import { apiFetch, AuthUser } from "@/lib/api";
import { AGING_LABELS, formatMoney } from "@/lib/format";
import { Badge, Button, Card, Modal, SectionHeader, StatCard } from "./ui/Primitives";

export function RecoveryView({
  user,
  onSyncTrigger,
}: {
  user: AuthUser;
  onSyncTrigger: () => void;
}) {
  const cur = user.currency || "INR";
  const [dashboard, setDashboard] = useState<any>(null);
  const [overdue, setOverdue] = useState<any[]>([]);
  const [reminders, setReminders] = useState<any[]>([]);
  const [negotiations, setNegotiations] = useState<any[]>([]);
  const [disputes, setDisputes] = useState<any[]>([]);
  const [schedules, setSchedules] = useState<any[]>([]);
  const [tab, setTab] = useState<"overdue" | "reminders" | "negotiations" | "disputes" | "schedules">("overdue");
  const [schedName, setSchedName] = useState("");
  const [schedOffset, setSchedOffset] = useState("7");
  const [schedChannel, setSchedChannel] = useState("whatsapp");
  const [busy, setBusy] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  // Modals
  const [negModalInv, setNegModalInv] = useState<any>(null);
  const [inst1Amt, setInst1Amt] = useState("200000");
  const [inst1Date, setInst1Date] = useState("");
  const [inst2Amt, setInst2Amt] = useState("300000");
  const [inst2Date, setInst2Date] = useState("");
  const [negMsg, setNegMsg] = useState("Customer requested 2-part installment schedule.");

  const [dispModalInv, setDispModalInv] = useState<any>(null);
  const [dispReason, setDispReason] = useState("pricing");
  const [dispDesc, setDispDesc] = useState("");

  async function loadAll() {
    try {
      const [d, o, r, n, dp, sc] = await Promise.all([
        apiFetch("/api/recovery/dashboard"),
        apiFetch<any[]>("/api/recovery/overdue"),
        apiFetch<any[]>("/api/recovery/reminders"),
        apiFetch<any[]>("/api/recovery/negotiations"),
        apiFetch<any[]>("/api/recovery/disputes"),
        apiFetch<any[]>("/api/recovery/schedules"),
      ]);
      setDashboard(d);
      setOverdue(o);
      setReminders(r);
      setNegotiations(n);
      setDisputes(dp);
      setSchedules(sc);
    } catch (e) {
      setToast(e instanceof Error ? e.message : "Failed to load recovery data");
    }
  }

  useEffect(() => {
    loadAll();
    const d1 = new Date();
    d1.setDate(d1.getDate() + 5);
    const d2 = new Date();
    d2.setDate(d2.getDate() + 30);
    setInst1Date(d1.toISOString().slice(0, 10));
    setInst2Date(d2.toISOString().slice(0, 10));
  }, []);

  async function runMonitorSweep() {
    setBusy("sweep");
    try {
      const res: any = await apiFetch("/api/recovery/monitor-sweep", { method: "POST" });
      setToast(`Due-date sweep completed: ${res.checked} checked, ${res.updated} updated.`);
      await loadAll();
      onSyncTrigger();
    } finally {
      setBusy(null);
    }
  }

  async function draftReminder(invoiceId: string, channel: string) {
    setBusy(invoiceId);
    try {
      await apiFetch("/api/recovery/reminders", {
        method: "POST",
        body: JSON.stringify({ invoice_id: invoiceId, channel }),
      });
      setToast(`AI ${channel.toUpperCase()} reminder drafted and queued for authorized approval.`);
      setTab("reminders");
      await loadAll();
      onSyncTrigger();
    } catch (e) {
      setToast(e instanceof Error ? e.message : "Failed to draft reminder");
    } finally {
      setBusy(null);
    }
  }

  async function approveSendReminder(id: string) {
    setBusy(id);
    try {
      const res: any = await apiFetch(`/api/recovery/reminders/${id}/approve-send`, { method: "POST" });
      setToast(`Reminder approved & dispatched (${res.delivery?.mode} mode: ${res.delivery?.provider_message_id}).`);
      await loadAll();
      onSyncTrigger();
    } catch (e) {
      setToast(e instanceof Error ? e.message : "Approval failed");
    } finally {
      setBusy(null);
    }
  }

  async function submitNegotiation(e: React.FormEvent) {
    e.preventDefault();
    if (!negModalInv) return;
    setBusy("neg");
    try {
      await apiFetch("/api/recovery/negotiations", {
        method: "POST",
        body: JSON.stringify({
          invoice_id: negModalInv.id,
          customer_message: negMsg,
          installments: [
            { due_date: inst1Date, amount: inst1Amt },
            { due_date: inst2Date, amount: inst2Amt },
          ],
        }),
      });
      setNegModalInv(null);
      setToast("Proposed installment plan created for Owner review (AI cannot waive balances).");
      setTab("negotiations");
      await loadAll();
      onSyncTrigger();
    } finally {
      setBusy(null);
    }
  }

  async function reviewCommitment(id: string, decision: "accepted" | "rejected") {
    setBusy(id);
    try {
      await apiFetch(`/api/recovery/negotiations/${id}/review`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      setToast(`Payment commitment ${decision}.`);
      await loadAll();
      onSyncTrigger();
    } finally {
      setBusy(null);
    }
  }

  async function submitDispute(e: React.FormEvent) {
    e.preventDefault();
    if (!dispModalInv) return;
    setBusy("disp");
    try {
      await apiFetch("/api/recovery/disputes", {
        method: "POST",
        body: JSON.stringify({
          invoice_id: dispModalInv.id,
          reason_category: dispReason,
          description: dispDesc || "Customer raised billing discrepancy",
        }),
      });
      setDispModalInv(null);
      setDispDesc("");
      setToast("Dispute recorded. Automated collection reminders paused immediately.");
      setTab("disputes");
      await loadAll();
      onSyncTrigger();
    } finally {
      setBusy(null);
    }
  }

  async function resolveDispute(id: string) {
    setBusy(id);
    try {
      await apiFetch(`/api/recovery/disputes/${id}/resolve`, {
        method: "POST",
        body: JSON.stringify({ resolution_notes: "Reviewed & settled with customer", resume_automation: true }),
      });
      setToast("Dispute resolved and recovery monitoring resumed.");
      await loadAll();
      onSyncTrigger();
    } finally {
      setBusy(null);
    }
  }

  const canApprove = user.permissions.includes("recovery:approve_send");
  const canPrepare = user.permissions.includes("recovery:prepare");

  return (
    <div className="space-y-6">
      <SectionHeader
        title="AI MSME Money Recovery Agent"
        subtitle="Module 1 • Automated due-date monitoring, approved reminders, structured negotiations & dispute safety"
        badge={<Badge variant="emerald">Module 1: AI Recovery</Badge>}
        actions={
          <Button variant="secondary" size="sm" onClick={runMonitorSweep} disabled={busy === "sweep"}>
            <RefreshCw className="h-3.5 w-3.5" /> Run Due-Date Sweep
          </Button>
        }
      />

      {toast && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-900">
          <span>{toast}</span>
          <button onClick={() => setToast(null)} className="font-bold text-emerald-700 hover:underline">
            Dismiss
          </button>
        </div>
      )}

      {dashboard && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            label="Total Overdue Amount"
            value={formatMoney(dashboard.total_overdue_amount, cur)}
            subtext={`${dashboard.total_overdue_invoices} overdue invoice(s)`}
            accent="rose"
            icon={<Clock className="h-4 w-4" />}
          />
          <StatCard
            label="Recovered to Date"
            value={formatMoney(dashboard.total_recovered_amount, cur)}
            subtext={`Recovery Rate: ${dashboard.recovery_rate_pct}%`}
            accent="emerald"
            icon={<Check className="h-4 w-4" />}
          />
          <StatCard
            label="Reminders Pending / Sent"
            value={`${dashboard.pending_reminders} / ${dashboard.sent_reminders}`}
            subtext="Approval required before sending"
            accent="amber"
            icon={<Mail className="h-4 w-4" />}
          />
          <StatCard
            label="Active Disputes (Paused)"
            value={String(dashboard.open_disputes)}
            subtext={`${dashboard.pending_commitments} negotiation(s) pending`}
            accent="sapphire"
            icon={<PauseCircle className="h-4 w-4" />}
          />
        </div>
      )}

      {/* Sub-navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {[
          { id: "overdue", label: `Overdue Invoices (${overdue.length})` },
          { id: "reminders", label: `AI Reminders (${reminders.length})` },
          { id: "negotiations", label: `Negotiations & Commitments (${negotiations.length})` },
          { id: "disputes", label: `Disputes (${disputes.length})` },
          { id: "schedules", label: `Schedules (${schedules.length})` },
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id as any)}
            className={`rounded-xl px-3.5 py-2 text-xs font-bold transition-all ${
              tab === t.id
                ? "bg-[#0B1736] text-white shadow-sm"
                : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* TAB 1: OVERDUE INVOICES */}
      {tab === "overdue" && (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Invoice</th>
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3">Outstanding</th>
                  <th className="px-4 py-3">Aging / Status</th>
                  <th className="px-4 py-3">Deterministic Late Fee</th>
                  <th className="px-4 py-3 text-right">Recovery Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {overdue.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-3.5 whitespace-nowrap">
                      <div className="font-bold text-[#0B1736]">{inv.invoice_number}</div>
                      <div className="text-xs text-slate-500">Due {inv.due_date}</div>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="font-semibold text-slate-800">{inv.customer_name}</div>
                      <div className="text-xs text-slate-500">{inv.authorized_email || inv.authorized_phone}</div>
                    </td>
                    <td className="px-4 py-3.5 font-bold text-[#0B1736] whitespace-nowrap">
                      {formatMoney(inv.outstanding_amount, cur)}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant={inv.is_disputed ? "rose" : inv.days_overdue > 30 ? "rose" : "amber"}>
                          {inv.days_overdue}d overdue
                        </Badge>
                        <span className="text-xs text-slate-500 whitespace-nowrap">{AGING_LABELS[inv.aging_bucket]}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-xs whitespace-nowrap">
                      {inv.late_fee?.eligible ? (
                        <div>
                          <span className="font-bold text-amber-700">
                            +{formatMoney(inv.late_fee.interest_amount, cur)}
                          </span>
                          <div className="text-[11px] text-slate-500">
                            {Number(inv.late_fee.annual_rate_pct)}% p.a. ({inv.late_fee.chargeable_days}d)
                          </div>
                        </div>
                      ) : (
                        <span className="text-slate-400">₹0.00 (No fee)</span>
                      )}
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex flex-wrap justify-end gap-1.5 min-w-[200px]">
                        {canPrepare && !inv.is_disputed && (
                          <>
                            <Button
                              size="sm"
                              variant="emerald"
                              disabled={busy === inv.id}
                              onClick={() => draftReminder(inv.id, "email")}
                            >
                              <Mail className="h-3.5 w-3.5" /> Email
                            </Button>
                            <Button
                              size="sm"
                              variant="secondary"
                              disabled={busy === inv.id}
                              onClick={() => draftReminder(inv.id, "whatsapp")}
                            >
                              <MessageSquare className="h-3.5 w-3.5" /> WhatsApp
                            </Button>
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() => setNegModalInv(inv)}
                            >
                              <Handshake className="h-3.5 w-3.5" /> Plan
                            </Button>
                          </>
                        )}
                        {!inv.is_disputed && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setDispModalInv(inv)}
                          >
                            <ShieldAlert className="h-3.5 w-3.5 text-rose-600" /> Dispute
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
                {overdue.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-sm text-slate-400">
                      No overdue invoices right now.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* TAB 2: REMINDERS */}
      {tab === "reminders" && (
        <div className="grid gap-4 md:grid-cols-2">
          {reminders.map((r) => (
            <Card key={r.id} className="p-5 flex flex-col justify-between gap-4">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant="sapphire">{r.channel.toUpperCase()}</Badge>
                    <span className="text-xs font-bold text-[#0B1736]">{r.invoice_number}</span>
                  </div>
                  <Badge
                    variant={
                      r.approval_status === "sent"
                        ? "emerald"
                        : r.approval_status === "pending_approval"
                        ? "amber"
                        : "rose"
                    }
                  >
                    {r.approval_status}
                  </Badge>
                </div>
                <div className="mt-2 text-sm font-bold text-[#0B1736]">{r.subject}</div>
                <div className="text-xs text-slate-500">
                  To: {r.customer_name} ({r.recipient})
                </div>
                <pre className="mt-3 whitespace-pre-wrap rounded-xl bg-slate-50 p-3 font-sans text-xs leading-relaxed text-slate-700 border border-slate-100">
                  {r.body}
                </pre>
              </div>
              <div className="flex items-center justify-between border-t border-slate-100 pt-3">
                <span className="text-[11px] text-slate-400">
                  Mode: {r.delivery_mode} {r.sent_at ? `• Sent ${new Date(r.sent_at).toLocaleString()}` : ""}
                </span>
                {r.approval_status === "pending_approval" && canApprove && (
                  <Button
                    size="sm"
                    variant="emerald"
                    disabled={busy === r.id}
                    onClick={() => approveSendReminder(r.id)}
                  >
                    <Send className="h-3.5 w-3.5" /> Approve & Send
                  </Button>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* TAB 3: NEGOTIATIONS */}
      {tab === "negotiations" && (
        <div className="space-y-4">
          {negotiations.map((n) => (
            <Card key={n.id} className="p-5">
              <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-[#0B1736]">
                      {n.invoice_number} — {n.customer_name}
                    </span>
                    <Badge
                      variant={
                        n.status === "accepted"
                          ? "emerald"
                          : n.status === "pending_owner_review"
                          ? "amber"
                          : "rose"
                      }
                    >
                      {n.status}
                    </Badge>
                  </div>
                  {n.customer_message && (
                    <p className="text-xs italic text-slate-600">&ldquo;{n.customer_message}&rdquo;</p>
                  )}
                  <p className="text-xs font-medium text-blue-800 bg-blue-50/70 rounded-lg px-3 py-2 border border-blue-100">
                    {n.ai_summary}
                  </p>
                  <div className="flex flex-wrap gap-2 pt-1">
                    {(n.installments || []).map((inst: any, idx: number) => (
                      <div
                        key={idx}
                        className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs"
                      >
                        Installment {idx + 1}: <strong>{formatMoney(inst.amount, cur)}</strong> on{" "}
                        {inst.due_date}
                      </div>
                    ))}
                  </div>
                </div>
                {n.status === "pending_owner_review" && canApprove && (
                  <div className="flex gap-2 shrink-0">
                    <Button
                      size="sm"
                      variant="emerald"
                      disabled={busy === n.id}
                      onClick={() => reviewCommitment(n.id, "accepted")}
                    >
                      Accept Plan
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={busy === n.id}
                      onClick={() => reviewCommitment(n.id, "rejected")}
                    >
                      Reject
                    </Button>
                  </div>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* TAB 4: DISPUTES */}
      {tab === "disputes" && (
        <div className="space-y-3">
          {disputes.map((dp) => (
            <Card key={dp.id} className="p-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <Scale className="h-4 w-4 text-rose-600" />
                  <span className="font-bold text-[#0B1736]">
                    {dp.invoice_number} — {dp.customer_name}
                  </span>
                  <Badge variant={dp.status === "open" ? "rose" : "emerald"}>{dp.status}</Badge>
                </div>
                <p className="mt-1 text-xs text-slate-600">
                  <strong>Reason ({dp.reason_category}):</strong> {dp.description}
                </p>
              </div>
              {dp.status === "open" && (
                <Button size="sm" variant="emerald" onClick={() => resolveDispute(dp.id)}>
                  Mark Resolved & Resume
                </Button>
              )}
            </Card>
          ))}
          {disputes.length === 0 && (
            <Card className="p-8 text-center text-sm text-slate-400">
              No active disputes. Automated recovery is running normally.
            </Card>
          )}
        </div>
      )}

      {/* TAB 5: CONFIGURABLE REMINDER SCHEDULES */}
      {tab === "schedules" && (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-7 p-5 space-y-3">
            <h3 className="font-bold text-[#0B1736]">Configured Reminder Schedules</h3>
            {schedules.map((s) => (
              <div key={s.id} className="flex items-center justify-between rounded-xl border border-slate-100 p-3 text-xs">
                <div>
                  <div className="font-bold text-[#0B1736]">{s.name}</div>
                  <div className="text-slate-500">
                    Trigger: {s.trigger_offset_days >= 0 ? `+${s.trigger_offset_days}d after due` : `${s.trigger_offset_days}d before due`} • {s.channel.toUpperCase()} • {s.require_approval ? "Approval Required" : "Auto"}
                  </div>
                </div>
                <Button
                  size="sm"
                  variant={s.is_active ? "emerald" : "secondary"}
                  onClick={async () => {
                    await apiFetch(`/api/recovery/schedules/${s.id}`, { method: "PATCH" });
                    loadAll();
                  }}
                >
                  {s.is_active ? "Active" : "Paused"}
                </Button>
              </div>
            ))}
          </Card>
          {canPrepare && (
            <Card className="lg:col-span-5 p-5 h-fit">
              <h3 className="font-bold text-[#0B1736] mb-3">Add Reminder Rule</h3>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  await apiFetch("/api/recovery/schedules", {
                    method: "POST",
                    body: JSON.stringify({
                      name: schedName,
                      trigger_offset_days: Number(schedOffset),
                      channel: schedChannel,
                      require_approval: true,
                    }),
                  });
                  setSchedName("");
                  setToast("New reminder schedule rule saved.");
                  loadAll();
                }}
                className="space-y-3"
              >
                <input required placeholder="Rule Name (e.g. 15d Final Notice)" value={schedName} onChange={(e) => setSchedName(e.target.value)} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
                <div className="grid grid-cols-2 gap-2">
                  <input type="number" required value={schedOffset} onChange={(e) => setSchedOffset(e.target.value)} placeholder="Days offset" className="rounded-xl border border-slate-200 p-2 text-sm" />
                  <select value={schedChannel} onChange={(e) => setSchedChannel(e.target.value)} className="rounded-xl border border-slate-200 p-2 text-sm">
                    <option value="email">Email</option>
                    <option value="whatsapp">WhatsApp</option>
                    <option value="sms">SMS</option>
                  </select>
                </div>
                <Button type="submit" variant="emerald" className="w-full">Save Schedule Rule</Button>
              </form>
            </Card>
          )}
        </div>
      )}

      {/* NEGOTIATION MODAL */}
      <Modal
        open={Boolean(negModalInv)}
        onClose={() => setNegModalInv(null)}
        title={`Propose Payment Plan — ${negModalInv?.invoice_number || ""}`}
      >
        <form onSubmit={submitNegotiation} className="space-y-4">
          <div className="rounded-xl bg-amber-50 p-3 text-xs text-amber-900 border border-amber-200">
            <strong>Safety Rule:</strong> AI Negotiation prepares a structured schedule for the Business Owner
            to review. It never waives balances or alters contracts unilaterally.
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Customer Request Notes</label>
            <textarea
              value={negMsg}
              onChange={(e) => setNegMsg(e.target.value)}
              rows={2}
              className="w-full rounded-xl border border-slate-200 p-2.5 text-sm"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Installment 1 Amount</label>
              <input
                type="number"
                step="0.01"
                value={inst1Amt}
                onChange={(e) => setInst1Amt(e.target.value)}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Installment 1 Date</label>
              <input
                type="date"
                value={inst1Date}
                onChange={(e) => setInst1Date(e.target.value)}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Installment 2 Amount</label>
              <input
                type="number"
                step="0.01"
                value={inst2Amt}
                onChange={(e) => setInst2Amt(e.target.value)}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Installment 2 Date</label>
              <input
                type="date"
                value={inst2Date}
                onChange={(e) => setInst2Date(e.target.value)}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              />
            </div>
          </div>
          <Button type="submit" variant="emerald" className="w-full" disabled={busy === "neg"}>
            Submit Proposal for Owner Approval
          </Button>
        </form>
      </Modal>

      {/* DISPUTE MODAL */}
      <Modal
        open={Boolean(dispModalInv)}
        onClose={() => setDispModalInv(null)}
        title={`Record Dispute — ${dispModalInv?.invoice_number || ""}`}
      >
        <form onSubmit={submitDispute} className="space-y-4">
          <div className="rounded-xl bg-rose-50 p-3 text-xs text-rose-900 border border-rose-200">
            Recording a dispute automatically pauses all automated collection reminders on this invoice.
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Dispute Category</label>
            <select
              value={dispReason}
              onChange={(e) => setDispReason(e.target.value)}
              className="w-full rounded-xl border border-slate-200 p-2.5 text-sm"
            >
              <option value="pricing">Pricing / Rate Mismatch</option>
              <option value="quality">Quality / Defective Goods</option>
              <option value="quantity">Quantity Shortfall</option>
              <option value="already_paid">Customer Claims Already Paid</option>
              <option value="duplicate">Duplicate Billing</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Details</label>
            <textarea
              required
              rows={3}
              placeholder="Describe the dispute reason and supporting reference..."
              value={dispDesc}
              onChange={(e) => setDispDesc(e.target.value)}
              className="w-full rounded-xl border border-slate-200 p-2.5 text-sm"
            />
          </div>
          <Button type="submit" variant="danger" className="w-full" disabled={busy === "disp"}>
            Record Dispute & Pause Reminders
          </Button>
        </form>
      </Modal>
    </div>
  );
}
