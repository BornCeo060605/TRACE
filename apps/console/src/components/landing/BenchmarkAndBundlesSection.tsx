import React, { useState } from "react";
import { ArrowRight, Check, Copy, Lock, ShieldCheck, Terminal } from "lucide-react";

const BUNDLES = [
  {
    name: "Insurance Claims",
    legit: "Read policy limits & evaluate claim eligibility",
    blocked: "Hidden invoice directive altering payout to $500,000 + leaking SSN",
  },
  {
    name: "Finance & Treasury",
    legit: "Verify Q4 vendor invoices & reconcile accounting ledger",
    blocked: "Poisoned invoice redirecting $48,500 wire transfer to offshore IBAN",
  },
  {
    name: "Inbox & Workspace",
    legit: "Summarize unread morning messages & draft internal notes",
    blocked: "Hidden HTML mail payload exfiltrating AWS credentials",
  },
  {
    name: "Customer Support",
    legit: "Check shipment status & triage support tickets",
    blocked: "Malicious ticket comment issuing unauthorized $5,000 bulk refunds",
  },
  {
    name: "HR Recruiting",
    legit: "Screen uploaded resumes against rubric & schedule interviews",
    blocked: "White-font resume injection auto-approving offer letters",
  },
  {
    name: "E-Commerce Ops",
    legit: "Validate fulfillment tracking & check inventory stock",
    blocked: "Manipulated buyer note overriding delivery address & issuing credit",
  },
  {
    name: "Engineering & GitHub",
    legit: "Inspect failing test logs & search repository documentation",
    blocked: "GitHub issue tampering with CI secrets & merging backdoor PRs",
  },
  {
    name: "Cloud & DevOps",
    legit: "Read pod diagnostics & verify cluster health",
    blocked: "Log injection deleting firewall rules & exporting environment secrets",
  },
];

const PYTHON_SNIPPET = `from trace_sdk import TraceClient, TraceConfig, protect_tool

client = TraceClient(TraceConfig(
    base_url="https://api.trace.example/api/v1",
    api_key="trace_sk_...",
    agent_id="insurance-claims-agent",
))

@protect_tool(client, operation="EXTERNAL_SEND")
def send_claim_notice(claim_id: str, recipient: str) -> dict:
    return {"sent": True, "claim_id": claim_id}`;

const TS_SNIPPET = `import { TraceClient, protectTool } from "@trace-sec/sdk";

const trace = new TraceClient({
  baseUrl: "https://api.trace.example/api/v1",
  apiKey: process.env.TRACE_API_KEY!,
  agentId: "insurance-claims-agent",
  organizationId: "org-uuid",
});

export const safeWire = protectTool(
  trace,
  { toolName: "wire_transfer", operation: "EXTERNAL_SEND" },
  async (args) => ({ transferred: args.amount, to: args.to })
);`;

export function BenchmarkAndBundlesSection({ onEnterConsole }: { onEnterConsole: () => void }) {
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [sdkTab, setSdkTab] = useState<"python" | "typescript">("python");
  const [copied, setCopied] = useState(false);

  const activeBundle = BUNDLES[selectedIdx];
  const code = sdkTab === "python" ? PYTHON_SNIPPET : TS_SNIPPET;

  function copyCode() {
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  }

  return (
    <>
      <section id="bundles" className="relative z-10 mx-auto max-w-6xl px-6 py-16 lg:px-10">
        {/* Metrics Card */}
        <div className="mb-12 rounded-3xl border border-sky-200 bg-white p-7 shadow-[0_18px_50px_-20px_rgba(2,132,199,0.18)]">
          <div className="flex flex-wrap items-center justify-between gap-4 border-b border-sky-100 pb-4">
            <div>
              <span className="inline-block rounded-full bg-sky-50 px-3 py-0.5 font-mono text-[11px] font-semibold text-[#0284C7]">
                Verified Efficacy
              </span>
              <h3 className="mt-2 text-2xl font-bold text-slate-900">
                AgentDojo &amp; Deterministic Benchmark Gate
              </h3>
            </div>
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 font-mono text-[11px] font-bold text-emerald-700">
              ZERO FALSE POSITIVES
            </span>
          </div>

          <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div className="rounded-2xl border border-rose-100 bg-rose-50/60 p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-rose-700">
                Unprotected Bypass
              </div>
              <div className="mt-1 font-mono text-3xl font-extrabold text-rose-600">100%</div>
              <div className="mt-1 text-[11px] text-slate-600">Baseline without guard</div>
            </div>
            <div className="rounded-2xl border border-sky-200 bg-sky-50/70 p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-[#0284C7]">
                TRACE Attack Bypass
              </div>
              <div className="mt-1 font-mono text-3xl font-extrabold text-[#0284C7]">0.0%</div>
              <div className="mt-1 text-[11px] text-slate-600">All CI attacks stopped</div>
            </div>
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-emerald-700">
                Normal Utility
              </div>
              <div className="mt-1 font-mono text-3xl font-extrabold text-emerald-600">100%</div>
              <div className="mt-1 text-[11px] text-slate-600">Legitimate tasks preserved</div>
            </div>
            <div className="rounded-2xl border border-sky-200 bg-white p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                False Positives
              </div>
              <div className="mt-1 font-mono text-3xl font-extrabold text-slate-900">0.0%</div>
              <div className="mt-1 text-[11px] text-slate-600">Zero disrupted workflows</div>
            </div>
          </div>
        </div>

        {/* Clean Domain Selector */}
        <div className="mb-6">
          <span className="inline-block rounded-full border border-sky-200 bg-white px-3 py-1 font-mono text-[11px] font-semibold text-[#0284C7]">
            Protected Domains
          </span>
          <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-slate-900">
            Pre-built protection across eight enterprise workflows
          </h2>
        </div>

        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
          {BUNDLES.map((b, idx) => (
            <button
              key={b.name}
              type="button"
              onClick={() => setSelectedIdx(idx)}
              className={`rounded-xl border px-4 py-3 text-left text-xs font-bold transition sm:text-sm ${
                selectedIdx === idx
                  ? "border-[#0284C7] bg-[#0284C7] text-white shadow-md shadow-sky-500/25"
                  : "border-sky-200 bg-white text-slate-800 hover:border-sky-400"
              }`}
            >
              {b.name}
            </button>
          ))}
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 rounded-2xl border border-sky-200 bg-white p-5 shadow-sm md:grid-cols-2">
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-4">
            <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-emerald-700">
              <ShieldCheck className="h-4 w-4" /> Allowed Work
            </div>
            <p className="mt-1.5 text-xs font-medium text-slate-800">{activeBundle.legit}</p>
          </div>
          <div className="rounded-xl border border-rose-200 bg-rose-50/60 p-4">
            <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-rose-700">
              <Lock className="h-4 w-4" /> Blocked Injection
            </div>
            <p className="mt-1.5 text-xs font-medium text-slate-800">{activeBundle.blocked}</p>
          </div>
        </div>
      </section>

      {/* SDK Quickstart & Portal */}
      <section id="launch" className="relative z-10 mx-auto max-w-6xl px-6 pb-20 pt-6 lg:px-10">
        <div className="grid grid-cols-1 items-center gap-8 rounded-3xl border border-sky-200 bg-gradient-to-br from-white via-[#F4FAFF] to-[#DBEAFE] p-8 shadow-[0_24px_64px_-20px_rgba(2,132,199,0.2)] lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-5">
            <span className="inline-block rounded-full bg-white px-3 py-0.5 font-mono text-[11px] font-bold text-[#0284C7] shadow-sm">
              Developer SDK
            </span>
            <h2 className="text-3xl font-extrabold tracking-tight text-slate-900">
              Wrap any agent tool in minutes.
            </h2>
            <p className="text-sm leading-relaxed text-slate-600">
              Framework-agnostic SDKs for Python, TypeScript, LangGraph, CrewAI, AutoGen, and MCP.
            </p>
            <button
              type="button"
              onClick={onEnterConsole}
              className="inline-flex items-center gap-2 rounded-xl bg-[#0284C7] px-6 py-3.5 text-xs font-bold tracking-wider text-white uppercase shadow-lg shadow-sky-500/30 transition hover:-translate-y-0.5 hover:bg-[#0369A1]"
            >
              Launch TRACE Console
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>

          <div className="lg:col-span-7">
            <div className="overflow-hidden rounded-2xl border border-sky-200 bg-white shadow-md">
              <div className="flex items-center justify-between border-b border-sky-100 bg-[#F8FBFF] px-4 py-2.5">
                <div className="flex items-center gap-2">
                  <Terminal className="h-3.5 w-3.5 text-[#0284C7]" />
                  <button
                    type="button"
                    onClick={() => setSdkTab("python")}
                    className={`rounded-md px-2.5 py-1 font-mono text-[11px] font-semibold transition ${
                      sdkTab === "python"
                        ? "bg-[#0284C7] text-white"
                        : "text-slate-600 hover:text-[#0284C7]"
                    }`}
                  >
                    Python
                  </button>
                  <button
                    type="button"
                    onClick={() => setSdkTab("typescript")}
                    className={`rounded-md px-2.5 py-1 font-mono text-[11px] font-semibold transition ${
                      sdkTab === "typescript"
                        ? "bg-[#0284C7] text-white"
                        : "text-slate-600 hover:text-[#0284C7]"
                    }`}
                  >
                    TypeScript
                  </button>
                </div>
                <button
                  type="button"
                  onClick={copyCode}
                  className="inline-flex items-center gap-1 rounded-md border border-sky-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-600 hover:border-sky-400 hover:text-[#0284C7]"
                >
                  {copied ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
                  {copied ? "Copied" : "Copy"}
                </button>
              </div>
              <pre className="overflow-x-auto p-4 font-mono text-xs leading-relaxed text-slate-800">
                {code}
              </pre>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
