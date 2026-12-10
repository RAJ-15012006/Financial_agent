"use client";

import React, { useState } from "react";
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  Lock,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { apiFetch, AuthUser, setAuthSession } from "@/lib/api";
import { Button, Card, Badge } from "./ui/Primitives";

const DEMO_ACCOUNTS = [
  {
    label: "Raj — Super Admin",
    email: "owner@bharatprecision.in",
    tag: "Super Admin • Full Access & Payouts",
    color: "emerald",
  },
  {
    label: "Finance Manager",
    email: "finance@bharatprecision.in",
    tag: "AR + AP + Recon + Reports",
    color: "sapphire",
  },
  {
    label: "AR Executive",
    email: "ar@bharatprecision.in",
    tag: "Money Recovery Only",
    color: "amber",
  },
  {
    label: "AP Executive",
    email: "ap@bharatprecision.in",
    tag: "Prepare Supplier Payouts",
    color: "purple",
  },
  {
    label: "HR (Limited)",
    email: "hr@bharatprecision.in",
    tag: "Payroll Only (No Cash/AR)",
    color: "rose",
  },
  {
    label: "UAE Workspace",
    email: "owner@alnoor.ae",
    tag: "AED + UAE VAT Isolated",
    color: "neutral",
  },
] as const;

export function AuthScreen({ onAuthenticated }: { onAuthenticated: (user: AuthUser) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("owner@bharatprecision.in");
  const [password, setPassword] = useState("DemoUser@2026");

  const [companyName, setCompanyName] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [country, setCountry] = useState("IN");
  const [currency, setCurrency] = useState("INR");
  const [industry, setIndustry] = useState("Manufacturing");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleLogin(targetEmail = email, targetPassword = password) {
    setError(null);
    setLoading(true);
    try {
      const res = await apiFetch<{ access_token: string; user: AuthUser }>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: targetEmail, password: targetPassword }),
      });
      setAuthSession(res.access_token, res.user);
      onAuthenticated(res.user);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const taxRegime = country === "IN" ? "India GST" : country === "AE" ? "UAE VAT (5%)" : "EU VAT";
      const fyStart = country === "IN" ? 4 : 1;
      const res = await apiFetch<{ access_token: string; user: AuthUser }>("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          company_name: companyName,
          owner_name: ownerName,
          owner_email: email,
          password,
          country,
          currency,
          industry,
          tax_regime: taxRegime,
          financial_year_start_month: fyStart,
        }),
      });
      setAuthSession(res.access_token, res.user);
      onAuthenticated(res.user);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Registration failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col justify-center py-10 px-4 sm:px-6 lg:px-8">
      <div className="mx-auto grid w-full max-w-6xl gap-8 lg:grid-cols-12 lg:items-center">
        {/* Left Brand & Value Proposition */}
        <div className="lg:col-span-6 space-y-6">
          <div className="inline-flex items-center gap-2.5 rounded-full border border-blue-200 bg-white/90 px-3.5 py-1.5 shadow-sm">
            <div className="flex h-6 w-6 items-center justify-center rounded-full bg-gradient-to-br from-[#0B1736] to-emerald-600 text-white">
              <Sparkles className="h-3.5 w-3.5" />
            </div>
            <span className="text-xs font-bold tracking-wide text-[#0B1736]">
              AI FinanceOS • Made by Raj
            </span>
          </div>

          <h1 className="text-3xl font-extrabold tracking-tight text-[#0B1736] sm:text-4xl lg:text-[42px] lg:leading-[1.15]">
            Collect overdue payments faster.{" "}
            <span className="bg-gradient-to-r from-emerald-600 to-blue-600 bg-clip-text text-transparent">
              Run your entire finance ops in sync.
            </span>
          </h1>

          <p className="text-base leading-relaxed text-slate-600">
            One unified platform combining <strong>AI Recovery</strong> (overdue tracking, approved
            reminders, negotiation plans & disputes) and <strong>AI Finance</strong> (AR/AP, bank
            reconciliation, cash-flow forecasting, GST/VAT & payroll) over a single verified ledger.
          </p>

          <div className="grid gap-3 sm:grid-cols-2">
            <Card className="p-4 border-emerald-100 bg-emerald-50/40">
              <div className="flex items-center gap-2 text-emerald-700 font-bold text-sm">
                <TrendingUp className="h-4 w-4" /> Module 1: AI Recovery
              </div>
              <p className="mt-1 text-xs text-slate-600">
                Tracks overdue invoices, drafts reminders, prepares schedules, pauses on disputes.
              </p>
            </Card>
            <Card className="p-4 border-blue-100 bg-blue-50/40">
              <div className="flex items-center gap-2 text-blue-700 font-bold text-sm">
                <Building2 className="h-4 w-4" /> Module 2: AI Finance
              </div>
              <p className="mt-1 text-xs text-slate-600">
                Bank reconciliation, 7–90d cash flow forecasts, supplier approvals & GST compliance.
              </p>
            </Card>
          </div>

          <div className="flex flex-wrap items-center gap-4 pt-1 text-xs font-medium text-slate-500">
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-emerald-600" /> Strict Tenant Isolation
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Lock className="h-4 w-4 text-blue-600" /> Maker-Checker Payouts
            </span>
            <span className="inline-flex items-center gap-1.5">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Decimal-Safe Ledger
            </span>
          </div>
        </div>

        {/* Right Auth Card */}
        <div className="lg:col-span-6">
          <Card className="p-6 sm:p-8">
            <div className="mb-6 flex rounded-xl bg-slate-100 p-1">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setError(null);
                }}
                className={`flex-1 rounded-lg py-2 text-sm font-semibold transition-all ${
                  mode === "login" ? "bg-white text-[#0B1736] shadow-sm" : "text-slate-500"
                }`}
              >
                Sign In to Workspace
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("register");
                  setEmail("");
                  setPassword("");
                  setError(null);
                }}
                className={`flex-1 rounded-lg py-2 text-sm font-semibold transition-all ${
                  mode === "register" ? "bg-white text-[#0B1736] shadow-sm" : "text-slate-500"
                }`}
              >
                Register New Company
              </button>
            </div>

            {error && (
              <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-700">
                {error}
              </div>
            )}

            {mode === "login" ? (
              <div className="space-y-4">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    handleLogin();
                  }}
                  className="space-y-3.5"
                >
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-600">Work Email</label>
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-600">Password</label>
                    <input
                      type="password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
                    />
                  </div>
                  <Button type="submit" disabled={loading} className="w-full py-2.5">
                    {loading ? "Signing in..." : "Sign In"} <ArrowRight className="h-4 w-4" />
                  </Button>
                </form>

                {/* Instant Role Demo Switcher */}
                <div className="border-t border-slate-100 pt-4">
                  <div className="mb-2.5 flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                      1-Click Seeded Demo Accounts
                    </span>
                    <Badge variant="sapphire">Sandbox Ready</Badge>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {DEMO_ACCOUNTS.map((acc) => (
                      <button
                        key={acc.email}
                        type="button"
                        disabled={loading}
                        onClick={() => {
                          setEmail(acc.email);
                          setPassword("DemoUser@2026");
                          handleLogin(acc.email, "DemoUser@2026");
                        }}
                        className="flex flex-col items-start rounded-xl border border-slate-200 bg-slate-50/70 p-2.5 text-left transition-all hover:border-blue-300 hover:bg-blue-50/40"
                      >
                        <div className="flex w-full items-center justify-between">
                          <span className="text-xs font-bold text-[#0B1736]">{acc.label}</span>
                          <Badge variant={acc.color}>{acc.email.split("@")[1]}</Badge>
                        </div>
                        <span className="mt-0.5 text-[11px] text-slate-500">{acc.tag}</span>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <form onSubmit={handleRegister} className="space-y-3.5">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Company Legal Name</label>
                  <input
                    required
                    placeholder="e.g. Apex Precision Works Pvt Ltd"
                    value={companyName}
                    onChange={(e) => setCompanyName(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm outline-none focus:border-blue-500"
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-600">Country Market</label>
                    <select
                      value={country}
                      onChange={(e) => {
                        const c = e.target.value;
                        setCountry(c);
                        setCurrency(c === "IN" ? "INR" : c === "AE" ? "AED" : "EUR");
                      }}
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm outline-none focus:border-blue-500"
                    >
                      <option value="IN">India (INR • GST)</option>
                      <option value="AE">UAE (AED • VAT)</option>
                      <option value="EU">Europe (EUR • VAT)</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-600">Industry</label>
                    <input
                      value={industry}
                      onChange={(e) => setIndustry(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm outline-none focus:border-blue-500"
                    />
                  </div>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-600">Owner Full Name</label>
                    <input
                      required
                      placeholder="Rajesh Kumar"
                      value={ownerName}
                      onChange={(e) => setOwnerName(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm outline-none focus:border-blue-500"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-600">Owner Email</label>
                    <input
                      type="email"
                      required
                      placeholder="raj@company.in"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm outline-none focus:border-blue-500"
                    />
                  </div>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-600">Password</label>
                  <input
                    type="password"
                    required
                    minLength={6}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm outline-none focus:border-blue-500"
                  />
                </div>
                <Button type="submit" variant="emerald" disabled={loading} className="w-full py-2.5">
                  {loading ? "Creating Isolated Workspace..." : "Create Company Workspace"}
                </Button>
              </form>
            )}
          </Card>
        </div>
      </div>

      {/* Footer Attribution */}
      <footer className="mx-auto mt-10 flex w-full max-w-6xl flex-wrap items-center justify-between gap-3 border-t border-slate-200/80 pt-5 text-xs text-slate-500">
        <div>
          <strong className="text-[#0B1736]">AI FinanceOS</strong> • Made by{" "}
          <strong className="text-[#0B1736]">Raj</strong> (Super Admin &amp; Creator)
        </div>
        <a
          href="https://github.com/RAJ-15012006/Financial_agent"
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 font-semibold text-blue-600 hover:text-blue-700 hover:underline"
        >
          GitHub: RAJ-15012006/Financial_agent →
        </a>
      </footer>
    </div>
  );
}
