"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BadgeIndianRupee,
  BarChart3,
  Bell,
  Bot,
  Building2,
  CheckSquare,
  Cpu,
  FileSpreadsheet,
  FileText,
  Landmark,
  LayoutDashboard,
  LogOut,
  Menu,
  Receipt,
  Settings,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  Truck,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { AIAssistantView } from "@/components/AIAssistantView";
import { AgentControlCenterView } from "@/components/AgentControlCenterView";
import { AuthScreen } from "@/components/AuthScreen";
import {
  ApprovalsAndGovernanceView,
  BankingReconciliationView,
  CashflowAndTaxView,
  PayrollView,
} from "@/components/FinanceOpsViews";
import { CustomersView, InvoicesView, SuppliersView } from "@/components/InvoicesAndPartiesViews";
import { OverviewData, OverviewView } from "@/components/OverviewView";
import { RecoveryView } from "@/components/RecoveryView";
import { Badge, Button, Card, Modal } from "@/components/ui/Primitives";
import {
  apiFetch,
  AuthUser,
  clearAuthSession,
  getStoredToken,
  getStoredUser,
} from "@/lib/api";

interface NavItem {
  id: string;
  label: string;
  group: "Command" | "Module 1: AI Recovery" | "Module 2: AI Finance" | "Governance";
  icon: React.ReactNode;
  perm?: string;
}

const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview", group: "Command", icon: <LayoutDashboard className="h-4 w-4" /> },
  { id: "assistant", label: "AI Assistant", group: "Command", icon: <Bot className="h-4 w-4" />, perm: "ai:use" },
  { id: "agents", label: "AI Agents (18)", group: "Command", icon: <Cpu className="h-4 w-4" /> },

  { id: "recovery", label: "Money Recovery Hub", group: "Module 1: AI Recovery", icon: <TrendingUp className="h-4 w-4" />, perm: "recovery:view" },
  { id: "customers", label: "Customers", group: "Module 1: AI Recovery", icon: <Users className="h-4 w-4" />, perm: "customers:view" },

  { id: "invoices", label: "Invoices (AR & AP)", group: "Module 2: AI Finance", icon: <FileText className="h-4 w-4" /> },
  { id: "suppliers", label: "Suppliers & AP", group: "Module 2: AI Finance", icon: <Truck className="h-4 w-4" />, perm: "suppliers:view" },
  { id: "banking", label: "Bank Reconciliation", group: "Module 2: AI Finance", icon: <Landmark className="h-4 w-4" />, perm: "banking:view" },
  { id: "expenses", label: "Expenses", group: "Module 2: AI Finance", icon: <Receipt className="h-4 w-4" />, perm: "expenses:view" },
  { id: "cashflow", label: "Cash Flow Forecast", group: "Module 2: AI Finance", icon: <Wallet className="h-4 w-4" />, perm: "cashflow:view" },
  { id: "tax", label: "Tax & Compliance", group: "Module 2: AI Finance", icon: <BadgeIndianRupee className="h-4 w-4" />, perm: "tax:view" },
  { id: "payroll", label: "Payroll & Employees", group: "Module 2: AI Finance", icon: <Building2 className="h-4 w-4" />, perm: "payroll:view" },
  { id: "reports", label: "Financial Reports", group: "Module 2: AI Finance", icon: <BarChart3 className="h-4 w-4" />, perm: "reports:view" },

  { id: "approvals", label: "Payments & Approvals", group: "Governance", icon: <CheckSquare className="h-4 w-4" /> },
  { id: "governance", label: "Team, Audit & Settings", group: "Governance", icon: <Settings className="h-4 w-4" /> },
];

export default function HomePage() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [hydrated, setHydrated] = useState(false);
  const [activeTab, setActiveTab] = useState("overview");
  const [mobileMenu, setMobileMenu] = useState(false);

  const [overviewData, setOverviewData] = useState<OverviewData>({
    events: [],
    approvals: [],
  });
  const [notifications, setNotifications] = useState<any[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  useEffect(() => {
    const token = getStoredToken();
    const storedUser = getStoredUser();
    if (token && storedUser) {
      setUser(storedUser);
    }
    setHydrated(true);
  }, []);

  const refreshOverview = useCallback(async () => {
    if (!user) return;
    const perms = new Set(user.permissions);
    const [fin, rec, cashflow, events, approvals, notifs] = await Promise.all([
      perms.has("finance_dashboard:view") ? apiFetch("/api/finance/dashboard").catch(() => null) : Promise.resolve(null),
      perms.has("recovery:view") ? apiFetch("/api/recovery/dashboard").catch(() => null) : Promise.resolve(null),
      perms.has("cashflow:view") ? apiFetch("/api/finance/cashflow").catch(() => null) : Promise.resolve(null),
      apiFetch<any[]>("/api/ai/events").catch(() => []),
      apiFetch<any[]>("/api/ai/approvals").catch(() => []),
      apiFetch<any[]>("/api/ai/notifications").catch(() => []),
    ]);
    setOverviewData({ finance: fin, recovery: rec, cashflow, events, approvals });
    setNotifications(notifs);
  }, [user]);

  useEffect(() => {
    if (user) refreshOverview();
  }, [user, refreshOverview]);

  function handleLogout() {
    clearAuthSession();
    setUser(null);
    setActiveTab("overview");
  }

  if (!hydrated) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading AI FinanceOS...
      </div>
    );
  }

  if (!user) {
    return <AuthScreen onAuthenticated={(u) => setUser(u)} />;
  }

  const visibleNav = NAV_ITEMS.filter((item) => {
    if (item.id === "invoices") {
      return (
        user.permissions.includes("sales_invoices:view") ||
        user.permissions.includes("purchase_invoices:view")
      );
    }
    if (item.id === "approvals") {
      return (
        user.permissions.includes("payments:prepare") ||
        user.permissions.includes("payments:approve") ||
        user.permissions.includes("payments:execute") ||
        user.permissions.includes("recovery:approve_send") ||
        user.permissions.includes("finance_dashboard:view")
      );
    }
    if (item.id === "governance") {
      return (
        user.permissions.includes("users:manage") ||
        user.permissions.includes("audit:view") ||
        user.permissions.includes("company:manage")
      );
    }
    return !item.perm || user.permissions.includes(item.perm);
  });

  const groups = ["Command", "Module 1: AI Recovery", "Module 2: AI Finance", "Governance"] as const;
  const unreadCount = notifications.filter((n) => !n.is_read).length;

  return (
    <div className="flex min-h-screen">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-72 lg:flex-col lg:border-r lg:border-[#E4EAF3] lg:bg-white/95 lg:backdrop-blur-sm">
        <div className="flex items-center gap-3 border-b border-slate-100 px-5 py-4">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[#0B1736] via-[#1B3A7A] to-emerald-600 text-white shadow-sm">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <div className="text-base font-extrabold tracking-tight text-[#0B1736]">AI FinanceOS</div>
            <div className="text-[11px] font-medium text-slate-500 truncate max-w-[175px]">
              {user.company_name}
            </div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-3.5 py-4 space-y-5">
          {groups.map((grp) => {
            const items = visibleNav.filter((n) => n.group === grp);
            if (items.length === 0) return null;
            return (
              <div key={grp}>
                <div className="mb-1.5 px-2.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  {grp}
                </div>
                <div className="space-y-0.5">
                  {items.map((item) => {
                    const active = activeTab === item.id;
                    return (
                      <button
                        key={item.id}
                        onClick={() => setActiveTab(item.id)}
                        className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-[13px] font-semibold transition-all ${
                          active
                            ? "bg-[#0B1736] text-white shadow-sm"
                            : "text-slate-600 hover:bg-slate-100/80 hover:text-[#0B1736]"
                        }`}
                      >
                        {item.icon}
                        <span>{item.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </nav>

        <div className="border-t border-slate-100 p-4 space-y-2.5 bg-slate-50/60">
          <button
            type="button"
            onClick={() => setProfileOpen(true)}
            className="flex w-full items-center gap-2.5 rounded-xl border border-slate-200/80 bg-white p-2.5 text-left transition-all hover:border-blue-300"
          >
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#0B1736] to-emerald-600 text-xs font-extrabold text-white">
              {user.full_name.slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-bold text-[#0B1736]">{user.full_name}</div>
              <div className="truncate text-[10px] text-slate-500">{user.role_name}</div>
            </div>
            <Badge variant="emerald">{user.currency}</Badge>
          </button>
          <Button variant="secondary" size="sm" className="w-full" onClick={handleLogout}>
            <LogOut className="h-3.5 w-3.5" /> Switch Account / Sign Out
          </Button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileMenu && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setMobileMenu(false)} />
          <div className="relative flex w-72 flex-col bg-white p-4 shadow-2xl">
            <div className="mb-4 flex items-center justify-between">
              <span className="font-extrabold text-[#0B1736]">AI FinanceOS</span>
              <button onClick={() => setMobileMenu(false)} className="p-1 text-slate-500">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 space-y-1 overflow-y-auto">
              {visibleNav.map((item) => (
                <button
                  key={item.id}
                  onClick={() => {
                    setActiveTab(item.id);
                    setMobileMenu(false);
                  }}
                  className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2.5 text-sm font-semibold ${
                    activeTab === item.id ? "bg-[#0B1736] text-white" : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {item.icon}
                  {item.label}
                </button>
              ))}
            </div>
            <Button variant="secondary" size="sm" className="mt-4" onClick={handleLogout}>
              <LogOut className="h-3.5 w-3.5" /> Sign Out
            </Button>
          </div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        {/* Top Header */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-[#E4EAF3] bg-white/85 px-4 backdrop-blur-md sm:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileMenu(true)}
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden sm:flex items-center gap-2">
              <Badge variant="emerald">
                <Activity className="h-3 w-3" /> Event Sync Active
              </Badge>
              <Badge variant="amber">Sandbox Adapters Mode</Badge>
            </div>
          </div>

          <div className="flex items-center gap-3 relative">
            <button
              type="button"
              onClick={() => setProfileOpen(true)}
              className="hidden md:inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-[#0B1736] hover:bg-slate-50"
            >
              <span className="flex h-5 w-5 items-center justify-center rounded-md bg-gradient-to-br from-[#0B1736] to-emerald-600 text-[10px] font-bold text-white">
                {user.full_name.slice(0, 1).toUpperCase()}
              </span>
              <span>{user.full_name}</span>
              <span className="text-slate-400">•</span>
              <span className="text-emerald-700">{user.role_code === "owner" ? "Super Admin" : user.role_name}</span>
            </button>

            <button
              onClick={() => setNotifOpen(!notifOpen)}
              className="relative rounded-xl border border-slate-200 bg-white p-2 text-slate-600 hover:bg-slate-50"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-rose-600 text-[10px] font-bold text-white">
                  {unreadCount}
                </span>
              )}
            </button>

            {notifOpen && (
              <Card className="absolute right-0 top-12 z-40 w-80 p-4 shadow-xl">
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-bold text-[#0B1736]">Notifications</span>
                  <button onClick={() => setNotifOpen(false)} className="text-xs text-slate-400">
                    Close
                  </button>
                </div>
                <div className="max-h-72 overflow-y-auto space-y-2">
                  {notifications.slice(0, 8).map((n) => (
                    <div
                      key={n.id}
                      onClick={async () => {
                        await apiFetch(`/api/ai/notifications/${n.id}/read`, { method: "POST" });
                        refreshOverview();
                      }}
                      className={`cursor-pointer rounded-xl border p-2.5 text-xs ${
                        n.is_read ? "border-slate-100 bg-slate-50/50" : "border-blue-200 bg-blue-50/40"
                      }`}
                    >
                      <div className="font-bold text-[#0B1736]">{n.title}</div>
                      <div className="mt-0.5 text-slate-600">{n.message}</div>
                    </div>
                  ))}
                  {notifications.length === 0 && (
                    <div className="py-4 text-center text-xs text-slate-400">No notifications.</div>
                  )}
                </div>
              </Card>
            )}
          </div>
        </header>

        {/* Active View */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1440px] w-full mx-auto">
          {activeTab === "overview" && (
            <OverviewView
              user={user}
              data={overviewData}
              onNavigate={setActiveTab}
              onRefresh={refreshOverview}
            />
          )}
          {activeTab === "assistant" && <AIAssistantView user={user} onNavigate={setActiveTab} />}
          {activeTab === "agents" && <AgentControlCenterView user={user} />}
          {activeTab === "recovery" && <RecoveryView user={user} onSyncTrigger={refreshOverview} />}
          {activeTab === "customers" && <CustomersView user={user} />}
          {activeTab === "invoices" && <InvoicesView user={user} onSyncTrigger={refreshOverview} />}
          {activeTab === "suppliers" && <SuppliersView user={user} onSyncTrigger={refreshOverview} />}
          {activeTab === "banking" && <BankingReconciliationView user={user} onSyncTrigger={refreshOverview} />}
          {activeTab === "expenses" && <CashflowAndTaxView mode="expenses" user={user} />}
          {activeTab === "cashflow" && <CashflowAndTaxView mode="cashflow" user={user} />}
          {activeTab === "tax" && <CashflowAndTaxView mode="tax" user={user} />}
          {activeTab === "reports" && <CashflowAndTaxView mode="reports" user={user} />}
          {activeTab === "payroll" && <PayrollView user={user} />}
          {activeTab === "approvals" && (
            <ApprovalsAndGovernanceView mode="approvals" user={user} onSyncTrigger={refreshOverview} />
          )}
          {activeTab === "governance" && (
            <ApprovalsAndGovernanceView mode="governance" user={user} onSyncTrigger={refreshOverview} />
          )}
        </main>

        {/* Global App Footer */}
        <footer className="border-t border-[#E4EAF3] bg-white/70 px-4 py-4 sm:px-6 lg:px-8">
          <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
            <div className="flex items-center gap-2">
              <span className="font-bold text-[#0B1736]">AI FinanceOS</span>
              <span>•</span>
              <span>
                Made by <strong className="text-[#0B1736]">Raj</strong> (Super Admin &amp; Creator)
              </span>
            </div>
            <a
              href="https://github.com/RAJ-15012006/Financial_agent"
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-blue-600 hover:text-blue-700 hover:underline"
            >
              GitHub: github.com/RAJ-15012006/Financial_agent ↗
            </a>
          </div>
        </footer>

        {/* Super Admin / User Profile Modal */}
        <Modal open={profileOpen} onClose={() => setProfileOpen(false)} title="Profile & Authentication">
          <div className="space-y-4">
            <div className="flex items-center gap-4 rounded-2xl border border-slate-200 bg-gradient-to-r from-[#0B1736] to-[#17366E] p-5 text-white">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-500 text-xl font-extrabold text-white shadow">
                {user.full_name.slice(0, 1).toUpperCase()}
              </div>
              <div>
                <div className="text-lg font-extrabold">{user.full_name}</div>
                <div className="text-xs text-slate-200">{user.email}</div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  <Badge variant="emerald">{user.role_name}</Badge>
                  <Badge variant="amber">{user.mfa_enabled ? "2FA Active" : "2FA Optional"}</Badge>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
                <div className="text-slate-500">Workspace</div>
                <div className="mt-0.5 font-bold text-[#0B1736]">{user.company_name}</div>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
                <div className="text-slate-500">RBAC Permissions</div>
                <div className="mt-0.5 font-bold text-[#0B1736]">{user.permissions.length} Granted</div>
              </div>
            </div>

            <div className="rounded-xl border border-blue-100 bg-blue-50/60 p-3.5 text-xs text-slate-700">
              <div className="font-bold text-[#0B1736]">Made by Raj</div>
              <p className="mt-0.5">
                AI FinanceOS — Unified MSME Money Recovery &amp; Financial Operations Platform (1 Orchestrator + 17 Specialized Agents).
              </p>
              <a
                href="https://github.com/RAJ-15012006/Financial_agent"
                target="_blank"
                rel="noopener noreferrer"
                className="mt-2 inline-block font-semibold text-blue-700 hover:underline"
              >
                github.com/RAJ-15012006/Financial_agent ↗
              </a>
            </div>

            <div className="flex gap-2">
              <Button
                variant="secondary"
                className="flex-1"
                onClick={() => {
                  setProfileOpen(false);
                  setActiveTab("governance");
                }}
              >
                Manage 2FA &amp; Team
              </Button>
              <Button variant="primary" className="flex-1" onClick={handleLogout}>
                Sign Out
              </Button>
            </div>
          </div>
        </Modal>
      </div>
    </div>
  );
}
