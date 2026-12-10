"use client";

import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  FileSpreadsheet,
  FileUp,
  Plus,
  Search,
  Send,
  ShieldAlert,
  UserPlus,
} from "lucide-react";
import { apiFetch, AuthUser } from "@/lib/api";
import { AGING_LABELS, formatMoney } from "@/lib/format";
import { Badge, Button, Card, Modal, SectionHeader } from "./ui/Primitives";

export function InvoicesView({
  user,
  onSyncTrigger,
}: {
  user: AuthUser;
  onSyncTrigger: () => void;
}) {
  const cur = user.currency || "INR";
  const [invoices, setInvoices] = useState<any[]>([]);
  const [customers, setCustomers] = useState<any[]>([]);
  const [suppliers, setSuppliers] = useState<any[]>([]);
  const [filterType, setFilterType] = useState<"all" | "sales" | "purchase">("all");
  const [toast, setToast] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const [createOpen, setCreateOpen] = useState(false);
  const [newInv, setNewInv] = useState({
    invoice_type: "sales",
    invoice_number: "",
    customer_id: "",
    supplier_id: "",
    issue_date: new Date().toISOString().slice(0, 10),
    due_date: new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10),
    subtotal_amount: "100000",
    tax_amount: "18000",
    total_amount: "118000",
  });

  async function loadData() {
    const [invs, custs, sups] = await Promise.all([
      apiFetch<any[]>("/api/invoices"),
      user.permissions.includes("customers:view") ? apiFetch<any[]>("/api/customers") : Promise.resolve([]),
      user.permissions.includes("suppliers:view") ? apiFetch<any[]>("/api/suppliers") : Promise.resolve([]),
    ]);
    setInvoices(invs);
    setCustomers(custs);
    setSuppliers(sups);
    if (custs.length > 0 && !newInv.customer_id) {
      setNewInv((p) => ({ ...p, customer_id: custs[0].id }));
    }
    if (sups.length > 0 && !newInv.supplier_id) {
      setNewInv((p) => ({ ...p, supplier_id: sups[0].id }));
    }
  }

  useEffect(() => {
    loadData();
  }, []);

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res: any = await apiFetch("/api/invoices/upload", { method: "POST", body: fd });
      setToast(
        `Extracted ${res.invoice_number} (${res.extracted?.ocr_engine}) as DRAFT. Please review & validate before financial posting.`
      );
      await loadData();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  }

  async function validateDraft(invId: string) {
    try {
      await apiFetch(`/api/invoices/${invId}/validate`, {
        method: "POST",
        body: JSON.stringify({ approve: true }),
      });
      setToast("Invoice validated! Ledger & AI Recovery / AI Finance synchronized.");
      await loadData();
      onSyncTrigger();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Validation failed");
    }
  }

  async function handleCreateInvoice(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiFetch("/api/invoices", {
        method: "POST",
        body: JSON.stringify({
          ...newInv,
          customer_id: newInv.invoice_type === "sales" ? newInv.customer_id : null,
          supplier_id: newInv.invoice_type === "purchase" ? newInv.supplier_id : null,
          currency: cur,
        }),
      });
      setCreateOpen(false);
      setToast("Invoice created and synced across AI Finance & AI Recovery.");
      await loadData();
      onSyncTrigger();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Create failed");
    }
  }

  const visible = invoices.filter((i) => filterType === "all" || i.invoice_type === filterType);

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Invoices (Sales AR & Purchase AP)"
        subtitle="Shared invoice engine serving both AI Recovery & AI Finance • Extracted documents require human validation"
        badge={<Badge variant="sapphire">Zero Duplicate Records</Badge>}
        actions={
          <>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#DCE3EE] bg-white px-3.5 py-2 text-xs font-semibold text-[#0B1736] hover:bg-slate-50">
              <FileUp className="h-3.5 w-3.5 text-blue-600" />
              {uploading ? "Extracting..." : "Upload PDF / CSV / Excel / Img"}
              <input
                type="file"
                accept=".pdf,.csv,.xlsx,.xls,.json,.txt,.png,.jpg,.jpeg"
                onChange={handleFileUpload}
                className="hidden"
              />
            </label>
            <Button size="sm" onClick={() => setCreateOpen(true)}>
              <Plus className="h-3.5 w-3.5" /> New Invoice
            </Button>
          </>
        }
      />

      {toast && (
        <div className="flex items-center justify-between rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs font-medium text-blue-900">
          <span>{toast}</span>
          <button onClick={() => setToast(null)} className="font-bold">Dismiss</button>
        </div>
      )}

      <div className="flex gap-2">
        {(["all", "sales", "purchase"] as const).map((f) => (
          <button
            key={f}
            onClick={() => setFilterType(f)}
            className={`rounded-xl px-3.5 py-1.5 text-xs font-bold capitalize ${
              filterType === f
                ? "bg-[#0B1736] text-white"
                : "bg-white border border-slate-200 text-slate-600"
            }`}
          >
            {f === "all" ? "All Invoices" : f === "sales" ? "Sales Invoices (AR)" : "Purchase Bills (AP)"}
          </button>
        ))}
      </div>

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Invoice #</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Counterparty</th>
                <th className="px-4 py-3">Due Date</th>
                <th className="px-4 py-3">Total / Paid</th>
                <th className="px-4 py-3">Outstanding</th>
                <th className="px-4 py-3">Validation & Status</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visible.map((inv) => (
                <tr key={inv.id} className="hover:bg-slate-50/60">
                  <td className="px-4 py-3 font-bold text-[#0B1736]">{inv.invoice_number}</td>
                  <td className="px-4 py-3">
                    <Badge variant={inv.invoice_type === "sales" ? "emerald" : "sapphire"}>
                      {inv.invoice_type}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-700">{inv.party_name}</td>
                  <td className="px-4 py-3 text-xs text-slate-500">{inv.due_date}</td>
                  <td className="px-4 py-3 text-xs">
                    <div className="font-semibold text-slate-800">{formatMoney(inv.total_amount, cur)}</div>
                    <div className="text-slate-400">Paid: {formatMoney(inv.paid_amount, cur)}</div>
                  </td>
                  <td className="px-4 py-3 font-bold text-[#0B1736]">
                    {formatMoney(inv.outstanding_amount, cur)}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1.5">
                      {inv.validation_status === "draft_extracted" ? (
                        <Badge variant="amber">Draft — Needs Validation</Badge>
                      ) : (
                        <Badge variant={inv.status === "paid" ? "emerald" : inv.is_disputed ? "rose" : "neutral"}>
                          {inv.status}
                        </Badge>
                      )}
                      {inv.days_overdue > 0 && inv.status !== "paid" && (
                        <Badge variant="rose">{AGING_LABELS[inv.aging_bucket]}</Badge>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right">
                    {inv.validation_status === "draft_extracted" ? (
                      <Button size="sm" variant="emerald" onClick={() => validateDraft(inv.id)}>
                        <CheckCircle2 className="h-3.5 w-3.5" /> Validate & Post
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

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Record New Invoice">
        <form onSubmit={handleCreateInvoice} className="space-y-3.5">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Type</label>
              <select
                value={newInv.invoice_type}
                onChange={(e) => setNewInv({ ...newInv, invoice_type: e.target.value })}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              >
                <option value="sales">Sales Invoice (AR)</option>
                <option value="purchase">Purchase Bill (AP)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Invoice Number</label>
              <input
                required
                placeholder="INV-1025"
                value={newInv.invoice_number}
                onChange={(e) => setNewInv({ ...newInv, invoice_number: e.target.value })}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">
              {newInv.invoice_type === "sales" ? "Customer" : "Supplier"}
            </label>
            {newInv.invoice_type === "sales" ? (
              <select
                value={newInv.customer_id}
                onChange={(e) => setNewInv({ ...newInv, customer_id: e.target.value })}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              >
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>{c.business_name}</option>
                ))}
              </select>
            ) : (
              <select
                value={newInv.supplier_id}
                onChange={(e) => setNewInv({ ...newInv, supplier_id: e.target.value })}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              >
                {suppliers.map((s) => (
                  <option key={s.id} value={s.id}>{s.business_name}</option>
                ))}
              </select>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Issue Date</label>
              <input
                type="date"
                value={newInv.issue_date}
                onChange={(e) => setNewInv({ ...newInv, issue_date: e.target.value })}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Due Date</label>
              <input
                type="date"
                value={newInv.due_date}
                onChange={(e) => setNewInv({ ...newInv, due_date: e.target.value })}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Subtotal</label>
              <input
                type="number"
                value={newInv.subtotal_amount}
                onChange={(e) => {
                  const sub = Number(e.target.value || 0);
                  const tax = Number(newInv.tax_amount || 0);
                  setNewInv({ ...newInv, subtotal_amount: e.target.value, total_amount: String(sub + tax) });
                }}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Tax (GST/VAT)</label>
              <input
                type="number"
                value={newInv.tax_amount}
                onChange={(e) => {
                  const tax = Number(e.target.value || 0);
                  const sub = Number(newInv.subtotal_amount || 0);
                  setNewInv({ ...newInv, tax_amount: e.target.value, total_amount: String(sub + tax) });
                }}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Total</label>
              <input
                type="number"
                value={newInv.total_amount}
                onChange={(e) => setNewInv({ ...newInv, total_amount: e.target.value })}
                className="w-full rounded-xl border border-slate-200 p-2 text-sm font-bold"
              />
            </div>
          </div>

          <Button type="submit" variant="emerald" className="w-full">
            Save & Validate Invoice
          </Button>
        </form>
      </Modal>
    </div>
  );
}

export function CustomersView({ user }: { user: AuthUser }) {
  const cur = user.currency || "INR";
  const [customers, setCustomers] = useState<any[]>([]);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<any>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({
    name: "",
    business_name: "",
    contact_person: "",
    authorized_email: "",
    authorized_phone: "",
    business_reference: "",
    default_credit_days: 30,
  });

  async function load() {
    setCustomers(await apiFetch<any[]>("/api/customers"));
  }
  useEffect(() => {
    load();
  }, []);

  async function viewDetail(id: string) {
    setSelected(await apiFetch(`/api/customers/${id}`));
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch("/api/customers", { method: "POST", body: JSON.stringify(form) });
    setCreateOpen(false);
    setForm({
      name: "",
      business_name: "",
      contact_person: "",
      authorized_email: "",
      authorized_phone: "",
      business_reference: "",
      default_credit_days: 30,
    });
    load();
  }

  const filtered = customers.filter(
    (c) =>
      c.business_name.toLowerCase().includes(query.toLowerCase()) ||
      (c.authorized_email || "").toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Customers & Receivables Statements"
        subtitle="Verified authorized contacts, credit terms & live balances shared across both modules"
        actions={
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <UserPlus className="h-3.5 w-3.5" /> Add Customer
          </Button>
        }
      />

      <div className="relative max-w-sm">
        <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search customer or email..."
          className="w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3.5 py-2 text-sm outline-none focus:border-blue-500"
        />
      </div>

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">Authorized Contact</th>
                <th className="px-4 py-3">Total Invoiced</th>
                <th className="px-4 py-3">Paid</th>
                <th className="px-4 py-3">Outstanding</th>
                <th className="px-4 py-3">Overdue</th>
                <th className="px-4 py-3 text-right">Statement</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((c) => (
                <tr key={c.id} className="hover:bg-slate-50/60">
                  <td className="px-4 py-3.5">
                    <div className="font-bold text-[#0B1736]">{c.business_name}</div>
                    <div className="text-xs text-slate-400">{c.business_reference || "No Tax Ref"}</div>
                  </td>
                  <td className="px-4 py-3.5 text-xs">
                    <div className="font-medium text-slate-700">{c.contact_person || c.name}</div>
                    <div className="text-slate-500">{c.authorized_email}</div>
                  </td>
                  <td className="px-4 py-3.5 font-medium">{formatMoney(c.total_invoiced, cur)}</td>
                  <td className="px-4 py-3.5 text-emerald-700 font-medium">{formatMoney(c.total_paid, cur)}</td>
                  <td className="px-4 py-3.5 font-bold text-[#0B1736]">{formatMoney(c.outstanding_amount, cur)}</td>
                  <td className="px-4 py-3.5">
                    <span className={Number(c.overdue_amount) > 0 ? "font-bold text-rose-600" : "text-slate-400"}>
                      {formatMoney(c.overdue_amount, cur)}
                    </span>
                  </td>
                  <td className="px-4 py-3.5 text-right">
                    <Button size="sm" variant="secondary" onClick={() => viewDetail(c.id)}>
                      View Ledger
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Modal open={Boolean(selected)} onClose={() => setSelected(null)} title={selected?.business_name || "Customer"}>
        {selected && (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded-xl bg-slate-50 p-3">
                <div className="text-[11px] text-slate-500">Invoiced</div>
                <div className="text-sm font-bold">{formatMoney(selected.total_invoiced, cur)}</div>
              </div>
              <div className="rounded-xl bg-emerald-50 p-3">
                <div className="text-[11px] text-emerald-700">Paid</div>
                <div className="text-sm font-bold text-emerald-800">{formatMoney(selected.total_paid, cur)}</div>
              </div>
              <div className="rounded-xl bg-rose-50 p-3">
                <div className="text-[11px] text-rose-700">Outstanding</div>
                <div className="text-sm font-bold text-rose-800">{formatMoney(selected.outstanding_amount, cur)}</div>
              </div>
            </div>
            <div>
              <h4 className="mb-2 text-xs font-bold uppercase text-slate-500">Invoices</h4>
              <div className="space-y-2">
                {selected.invoices.map((i: any) => (
                  <div key={i.id} className="flex items-center justify-between rounded-xl border border-slate-100 p-2.5 text-xs">
                    <div>
                      <span className="font-bold">{i.invoice_number}</span> • Due {i.due_date}
                    </div>
                    <div className="font-bold">{formatMoney(i.outstanding_amount, cur)}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </Modal>

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Add Authorized Customer">
        <form onSubmit={handleCreate} className="space-y-3">
          <input required placeholder="Business Name" value={form.business_name} onChange={(e) => setForm({ ...form, business_name: e.target.value, name: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
          <input placeholder="Contact Person" value={form.contact_person} onChange={(e) => setForm({ ...form, contact_person: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
          <input type="email" placeholder="Authorized Email" value={form.authorized_email} onChange={(e) => setForm({ ...form, authorized_email: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
          <input placeholder="Authorized Phone" value={form.authorized_phone} onChange={(e) => setForm({ ...form, authorized_phone: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
          <input placeholder="GSTIN / VAT Reference" value={form.business_reference} onChange={(e) => setForm({ ...form, business_reference: e.target.value })} className="w-full rounded-xl border border-slate-200 p-2.5 text-sm" />
          <Button type="submit" variant="emerald" className="w-full">Save Customer</Button>
        </form>
      </Modal>
    </div>
  );
}

export function SuppliersView({
  user,
  onSyncTrigger,
}: {
  user: AuthUser;
  onSyncTrigger: () => void;
}) {
  const cur = user.currency || "INR";
  const [suppliers, setSuppliers] = useState<any[]>([]);
  const [payables, setPayables] = useState<any[]>([]);
  const [toast, setToast] = useState<string | null>(null);

  async function load() {
    const [sups, ap] = await Promise.all([
      apiFetch<any[]>("/api/suppliers"),
      apiFetch<any[]>("/api/finance/accounts-payable"),
    ]);
    setSuppliers(sups);
    setPayables(ap);
  }

  useEffect(() => {
    load();
  }, []);

  async function preparePayment(invoiceId: string) {
    try {
      const res: any = await apiFetch("/api/payments/proposals", {
        method: "POST",
        body: JSON.stringify({ invoice_id: invoiceId }),
      });
      setToast(`Payment batch ${res.batch_reference} prepared & sent to Maker-Checker Approvals.`);
      onSyncTrigger();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Failed to prepare payment");
    }
  }

  const canPrepare = user.permissions.includes("payments:prepare");

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Suppliers & Accounts Payable"
        subtitle="Track purchase obligations, upcoming due alerts & prepare maker-checker payment batches"
        badge={<Badge variant="sapphire">Module 2: AI Finance</Badge>}
      />

      {toast && (
        <div className="flex items-center justify-between rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs font-medium text-blue-900">
          <span>{toast}</span>
          <button onClick={() => setToast(null)} className="font-bold">Dismiss</button>
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-3">
        {suppliers.map((s) => (
          <Card key={s.id} className="p-5 space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="font-bold text-[#0B1736]">{s.business_name}</h3>
                <p className="text-xs text-slate-500">{s.beneficiary_bank_name} • {s.beneficiary_account_masked}</p>
              </div>
              <Badge variant={Number(s.outstanding_payable) > 0 ? "amber" : "emerald"}>
                {Number(s.outstanding_payable) > 0 ? "Payable" : "Settled"}
              </Badge>
            </div>
            <div className="pt-2 flex justify-between text-xs border-t border-slate-100">
              <span className="text-slate-500">Outstanding</span>
              <span className="font-bold text-[#0B1736]">{formatMoney(s.outstanding_payable, cur)}</span>
            </div>
          </Card>
        ))}
      </div>

      <Card className="overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-3.5 font-bold text-sm text-[#0B1736]">
          Purchase Bills & Upcoming Supplier Payments
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Bill #</th>
                <th className="px-4 py-3">Supplier</th>
                <th className="px-4 py-3">Due Date</th>
                <th className="px-4 py-3">Total</th>
                <th className="px-4 py-3">Remaining Payable</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {payables.map((b) => (
                <tr key={b.invoice_id} className="hover:bg-slate-50/60">
                  <td className="px-4 py-3 font-bold text-[#0B1736]">{b.invoice_number}</td>
                  <td className="px-4 py-3">{b.supplier_name}</td>
                  <td className="px-4 py-3 text-xs">
                    {b.due_date}{" "}
                    {b.due_soon_alert && <Badge variant="amber">Due Soon</Badge>}
                  </td>
                  <td className="px-4 py-3">{formatMoney(b.total_amount, cur)}</td>
                  <td className="px-4 py-3 font-bold text-[#0B1736]">{formatMoney(b.remaining_payable, cur)}</td>
                  <td className="px-4 py-3 text-right">
                    {Number(b.remaining_payable) > 0 && canPrepare ? (
                      <Button size="sm" variant="secondary" onClick={() => preparePayment(b.invoice_id)}>
                        <Send className="h-3.5 w-3.5" /> Prepare Payment Batch
                      </Button>
                    ) : (
                      <Badge variant="emerald">{b.status}</Badge>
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
