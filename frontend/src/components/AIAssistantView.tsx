"use client";

import React, { useState } from "react";
import { Bot, Send, ShieldCheck, Sparkles, User, Wrench } from "lucide-react";
import { apiFetch, AuthUser } from "@/lib/api";
import { Badge, Button, Card, SectionHeader } from "./ui/Primitives";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  tool_calls?: any[];
  proposed_action?: any;
}

const SUGGESTED_PROMPTS = [
  { label: "Show all overdue invoices", category: "Recovery" },
  { label: "Which customer owes us the most?", category: "Recovery" },
  { label: "Which invoices have been overdue for more than 30 days?", category: "Recovery" },
  { label: "How much money does my company currently have?", category: "Finance" },
  { label: "How much do we owe suppliers?", category: "Finance" },
  { label: "Show our top five expenses.", category: "Finance" },
  { label: "How much tax liability is currently recorded?", category: "Finance" },
  { label: "Will we have enough cash for salaries next month?", category: "Finance" },
  { label: "Prepare reminders for overdue customers.", category: "Action" },
  { label: "Prepare supplier payment proposals.", category: "Action" },
];

function renderFormattedText(text: string) {
  return text.split("\n").map((line, idx) => {
    const parts = line.split(/(\*\*[^*]+\*\*|_[^_]+_)/g).map((part, pIdx) => {
      if (part.startsWith("**") && part.endsWith("**")) {
        return (
          <strong key={pIdx} className="font-bold text-[#0B1736]">
            {part.slice(2, -2)}
          </strong>
        );
      }
      if (part.startsWith("_") && part.endsWith("_")) {
        return (
          <em key={pIdx} className="text-xs text-slate-500">
            {part.slice(1, -1)}
          </em>
        );
      }
      return <React.Fragment key={pIdx}>{part}</React.Fragment>;
    });
    return (
      <div key={idx} className={line.trim() === "" ? "h-2" : "leading-relaxed"}>
        {parts}
      </div>
    );
  });
}

export function AIAssistantView({
  user,
  onNavigate,
}: {
  user: AuthUser;
  onNavigate: (tab: string) => void;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      content: `Hello ${user.full_name.split(" ")[0]}! I am your unified **AI FinanceOS Assistant**.\n\nI operate strictly within your role permissions (**${user.role_name}**) and query live, verified database records across **AI Recovery** and **AI Finance**. Ask me anything or choose a quick query below.`,
    },
  ]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function sendPrompt(text: string) {
    if (!text.trim() || loading) return;
    const userMsg: ChatMessage = { role: "user", content: text };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);
    try {
      const res: any = await apiFetch("/api/ai/chat", {
        method: "POST",
        body: JSON.stringify({
          message: text,
          conversation_id: conversationId,
          context_module: "unified",
        }),
      });
      setConversationId(res.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.reply,
          tool_calls: res.tool_calls,
          proposed_action: res.proposed_action,
        },
      ]);
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `Error: ${e instanceof Error ? e.message : "Unable to process query."}`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Unified AI Finance Assistant"
        subtitle="Grounded in live database records • Tool-assisted • RBAC-enforced • Never executes unauthorized transfers"
        badge={<Badge variant="sapphire">Central AI Orchestrator</Badge>}
      />

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Chat Thread */}
        <Card className="lg:col-span-8 flex flex-col h-[640px] overflow-hidden">
          <div className="border-b border-slate-100 bg-slate-50/70 px-5 py-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#0B1736] text-white">
                <Sparkles className="h-4 w-4" />
              </div>
              <span className="text-xs font-bold text-[#0B1736]">AI FinanceOS Copilot</span>
            </div>
            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700">
              <ShieldCheck className="h-3.5 w-3.5" /> Scoped to {user.role_code}
            </span>
          </div>

          <div className="flex-1 overflow-y-auto p-5 space-y-4">
            {messages.map((m, i) => (
              <div
                key={i}
                className={`flex gap-3 ${m.role === "user" ? "justify-end" : "justify-start"}`}
              >
                {m.role === "assistant" && (
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-blue-700 border border-blue-100">
                    <Bot className="h-4 w-4" />
                  </div>
                )}
                <div
                  className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                    m.role === "user"
                      ? "bg-[#0B1736] text-white"
                      : "bg-slate-50 text-slate-800 border border-slate-200/80"
                  }`}
                >
                  <div className="space-y-1">{renderFormattedText(m.content)}</div>

                  {m.tool_calls && m.tool_calls.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-slate-200/70 pt-2">
                      {m.tool_calls.map((tc, idx) => (
                        <span
                          key={idx}
                          className="inline-flex items-center gap-1 rounded-md bg-white px-2 py-0.5 font-mono text-[10px] text-slate-600 border border-slate-200"
                        >
                          <Wrench className="h-2.5 w-2.5 text-blue-600" /> {tc.tool}
                        </span>
                      ))}
                    </div>
                  )}

                  {m.proposed_action && (
                    <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                      <div className="font-bold">Authorization Required</div>
                      <p className="mt-0.5">{m.proposed_action.description}</p>
                      <div className="mt-2">
                        <Button
                          size="sm"
                          variant="emerald"
                          onClick={() =>
                            onNavigate(
                              m.proposed_action.action_type === "prepare_reminders"
                                ? "recovery"
                                : "approvals"
                            )
                          }
                        >
                          Open Approval Workflow
                        </Button>
                      </div>
                    </div>
                  )}
                </div>
                {m.role === "user" && (
                  <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-slate-200 text-[#0B1736]">
                    <User className="h-4 w-4" />
                  </div>
                )}
              </div>
            ))}
            {loading && (
              <div className="text-xs text-slate-400 animate-pulse">
                Querying verified financial ledger...
              </div>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendPrompt(input);
            }}
            className="border-t border-slate-100 bg-white p-3.5 flex gap-2"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about overdue invoices, cash runway, top expenses, or tax..."
              className="flex-1 rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm outline-none focus:border-blue-500"
            />
            <Button type="submit" disabled={loading || !input.trim()}>
              <Send className="h-4 w-4" /> Send
            </Button>
          </form>
        </Card>

        {/* Suggested Prompts Sidebar */}
        <Card className="lg:col-span-4 p-5 h-fit space-y-4">
          <div>
            <h3 className="text-sm font-bold text-[#0B1736]">Quick Prompts</h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Click any prompt to query live financial data.
            </p>
          </div>
          <div className="space-y-2">
            {SUGGESTED_PROMPTS.map((p) => (
              <button
                key={p.label}
                onClick={() => sendPrompt(p.label)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50/70 p-2.5 text-left transition-all hover:border-blue-300 hover:bg-blue-50/40"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[#0B1736]">{p.label}</span>
                  <Badge
                    variant={
                      p.category === "Recovery"
                        ? "emerald"
                        : p.category === "Finance"
                        ? "sapphire"
                        : "amber"
                    }
                  >
                    {p.category}
                  </Badge>
                </div>
              </button>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
