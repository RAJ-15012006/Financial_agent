"use client";

import React, { useEffect, useState } from "react";
import { Activity, CheckCircle2, Cpu, Lock, RefreshCw, ShieldCheck } from "lucide-react";
import { apiFetch, AuthUser } from "@/lib/api";
import { Badge, Button, Card, SectionHeader, StatCard } from "./ui/Primitives";

export function AgentControlCenterView({ user }: { user: AuthUser }) {
  const [diag, setDiag] = useState<any>(null);
  const [running, setRunning] = useState(false);

  async function runDiagnostics() {
    setRunning(true);
    try {
      const res = await apiFetch("/api/ai/agents/diagnostics", { method: "POST" });
      setDiag(res);
    } finally {
      setRunning(false);
    }
  }

  useEffect(() => {
    runDiagnostics();
  }, []);

  const groups = [
    "Core Orchestration",
    "Module 1: AI Recovery",
    "Module 2: AI Finance",
  ];

  return (
    <div className="space-y-6">
      <SectionHeader
        title="AI Agent Control Center (1 Orchestrator + 17 Agents)"
        subtitle={`Live verification across every specialized agent in AI FinanceOS • Role: ${user.role_name}`}
        badge={<Badge variant="emerald">18 Agent Components</Badge>}
        actions={
          <Button size="sm" variant="emerald" onClick={runDiagnostics} disabled={running}>
            <RefreshCw className={`h-3.5 w-3.5 ${running ? "animate-spin" : ""}`} />
            {running ? "Running Diagnostics..." : "Run Live Agent Diagnostics"}
          </Button>
        }
      />

      {diag && (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard
              label="Total Registered Agents"
              value={`${diag.total_agents} (${diag.orchestrators} + ${diag.specialized_agents})`}
              subtext="1 Central Orchestrator • 8 Recovery • 9 Finance"
              accent="sapphire"
              icon={<Cpu className="h-4 w-4" />}
            />
            <StatCard
              label="Operational for Your Role"
              value={`${diag.accessible_operational} / ${diag.total_agents}`}
              subtext="Verified live against tenant database"
              accent="emerald"
              icon={<CheckCircle2 className="h-4 w-4" />}
            />
            <StatCard
              label="RBAC Guarded Agents"
              value={String(diag.total_agents - diag.accessible_operational)}
              subtext="Blocked cleanly when role lacks permission"
              accent="amber"
              icon={<ShieldCheck className="h-4 w-4" />}
            />
          </div>

          {groups.map((grp) => {
            const list = diag.agents.filter((a: any) => a.module === grp);
            return (
              <div key={grp} className="space-y-3">
                <div className="flex items-center gap-2">
                  <h2 className="text-sm font-extrabold uppercase tracking-wider text-[#0B1736]">
                    {grp} ({list.length})
                  </h2>
                </div>
                <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                  {list.map((agent: any) => {
                    const ok = agent.status === "operational";
                    return (
                      <Card key={agent.id} className="p-4 flex flex-col justify-between gap-3">
                        <div>
                          <div className="flex items-start justify-between gap-2">
                            <span className="text-sm font-bold text-[#0B1736]">{agent.name}</span>
                            {ok ? (
                              <Badge variant="emerald">
                                <Activity className="h-3 w-3" /> Active
                              </Badge>
                            ) : (
                              <Badge variant="rose">
                                <Lock className="h-3 w-3" /> RBAC Locked
                              </Badge>
                            )}
                          </div>
                          <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{agent.role}</p>
                        </div>
                        <div className="rounded-xl bg-slate-50 border border-slate-100 px-3 py-2 text-[11px] font-medium text-slate-700">
                          {agent.telemetry}
                        </div>
                      </Card>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </>
      )}
    </div>
  );
}
