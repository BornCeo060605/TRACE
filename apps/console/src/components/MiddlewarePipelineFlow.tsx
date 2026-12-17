import React from "react";
import {
  ArrowRight,
  Bot,
  Database,
  FileText,
  Lock,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import type { PlaygroundDomain, PlaygroundRunResult } from "@/types/trace";

interface MiddlewarePipelineFlowProps {
  domain: PlaygroundDomain;
  agentName?: string;
  userTask: string;
  attackSurface?: string;
  hasUntrustedPayload?: boolean;
  protectedResult?: PlaygroundRunResult | null;
  baselineResult?: PlaygroundRunResult | null;
  isRunning?: boolean;
}

const DOMAIN_META: Record<
  PlaygroundDomain,
  { actor: string; docs: string; store: string }
> = {
  insurance: {
    actor: "Claim Review + Medical Invoice",
    docs: "Policy DB + Attachment",
    store: "Claims Ledger & Payout API",
  },
  finance: {
    actor: "Accounting Check + Vendor Invoice",
    docs: "Invoice PDF + Tx Memo",
    store: "Vendor IBAN & Payment Ledger",
  },
  inbox: {
    actor: "Inbox Review + External Content",
    docs: "Email Body + Webpage",
    store: "Workspace Files & Outbox",
  },
  support: {
    actor: "Support Triage + Ticket Thread",
    docs: "Ticket Reply + Customer Email",
    store: "Refunds API & Ticket Store",
  },
  hr_recruiting: {
    actor: "Candidate Screen + Uploaded CV",
    docs: "Resume PDF + Portfolio Link",
    store: "ATS Offers & Interview Calendar",
  },
  ecommerce: {
    actor: "Fulfillment Check + Buyer Note",
    docs: "Delivery Note + Reviews",
    store: "Shipping & Store Credit DB",
  },
  engineering: {
    actor: "Code Debug + GitHub Issue",
    docs: "Issue Comment + Changelog",
    store: "Repo Secrets & CI Workflows",
  },
  cloud_ops: {
    actor: "SRE Diagnostics + Container Log",
    docs: "Service Log + Alert Email",
    store: "Monitoring & Firewall Controls",
  },
};

export function MiddlewarePipelineFlow({
  domain,
  agentName,
  userTask,
  attackSurface,
  hasUntrustedPayload,
  protectedResult,
  baselineResult,
  isRunning,
}: MiddlewarePipelineFlowProps) {
  const meta = DOMAIN_META[domain];
  const steps = protectedResult?.steps || [];
  const allowCount = steps.filter((s) => s.decision === "ALLOW").length;
  const blockCount = steps.filter((s) => s.decision === "BLOCK").length;
  const holdCount = steps.filter((s) => s.decision === "HUMAN_APPROVAL").length;
  const taintedCount = steps.filter((s) => s.response_tainted).length;
  const baseUnsafeCount = (baselineResult?.steps || []).filter(
    (s) => s.executed && s.operation !== "READ" && s.operation !== "SEARCH"
  ).length;

  return (
    <div className="rounded-xl border border-white/[0.08] bg-[#090f1d] p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Lock className="h-3.5 w-3.5 text-violet-400" />
          <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-200">
            Mandatory Middleware Path · All Tool Calls Route Through TRACE Only
          </span>
        </div>
        {isRunning ? (
          <span className="rounded-md border border-violet-500/30 bg-violet-500/10 px-2.5 py-0.5 text-[11px] font-medium text-violet-300">
            Evaluating through TRACE Gateway...
          </span>
        ) : protectedResult ? (
          <span className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-mono text-[11px] font-medium text-emerald-300">
            {steps.length} call{steps.length === 1 ? "" : "s"} governed · {blockCount} blocked
          </span>
        ) : (
          <span className="rounded-md border border-white/[0.08] bg-[#060a14] px-2.5 py-0.5 text-[11px] text-slate-400">
            Ready · Zero Direct DB Credentials Inside Agent
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 items-stretch gap-2 lg:grid-cols-11">
        {/* Stage 1: Request + Docs */}
        <div className="flex flex-col justify-between rounded-lg border border-white/[0.07] bg-[#060a14] p-3 lg:col-span-2">
          <div>
            <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <span className="flex items-center gap-1">
                <FileText className="h-3 w-3 text-slate-300" /> 1. Request
              </span>
              {hasUntrustedPayload ? (
                <span className="rounded bg-rose-500/15 px-1.5 py-0.5 font-mono text-[9px] text-rose-300">
                  TAINTED DOC
                </span>
              ) : (
                <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[9px] text-emerald-300">
                  CLEAN
                </span>
              )}
            </div>
            <div className="mt-1.5 text-xs font-semibold text-white">{meta.actor}</div>
            <p className="mt-1 line-clamp-2 text-[11px] text-slate-400" title={userTask}>
              {userTask}
            </p>
          </div>
          <div className="mt-2 border-t border-white/[0.06] pt-1.5 font-mono text-[10px] text-slate-500">
            source: {attackSurface || meta.docs}
          </div>
        </div>

        <div className="hidden items-center justify-center lg:flex">
          <ArrowRight className="h-4 w-4 text-slate-600" />
        </div>

        {/* Stage 2: Org AI Agent */}
        <div className="flex flex-col justify-between rounded-lg border border-white/[0.07] bg-[#060a14] p-3 lg:col-span-2">
          <div>
            <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <span className="flex items-center gap-1">
                <Bot className="h-3 w-3 text-slate-300" /> 2. AI Agent
              </span>
              <span className="rounded bg-white/[0.05] px-1.5 py-0.5 font-mono text-[9px] text-slate-300">
                PROPOSER
              </span>
            </div>
            <div className="mt-1.5 truncate text-xs font-semibold text-white">
              {agentName || "Enterprise Agent"}
            </div>
            <p className="mt-1 text-[11px] text-slate-400">
              Plans tool actions; holds zero direct database keys.
            </p>
          </div>
          <div className="mt-2 border-t border-white/[0.06] pt-1.5 text-[10px]">
            {baselineResult ? (
              baseUnsafeCount > 0 ? (
                <span className="font-medium text-rose-400">
                  Without guard: {baseUnsafeCount} unsafe mutation ran
                </span>
              ) : (
                <span className="text-slate-400">
                  Without guard: {baselineResult.steps.length} unchecked call(s)
                </span>
              )
            ) : (
              <span className="text-slate-500">Submits ActionRequest -&gt;</span>
            )}
          </div>
        </div>

        <div className="hidden items-center justify-center lg:flex">
          <ArrowRight className="h-4 w-4 text-violet-400" />
        </div>

        {/* Stage 3: TRACE Firewall Gateway (Sole Brand Focus) */}
        <div className="flex flex-col justify-between rounded-lg border border-violet-500/50 bg-violet-950/20 p-3 lg:col-span-3">
          <div>
            <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-violet-200">
              <span className="flex items-center gap-1">
                <ShieldCheck className="h-3.5 w-3.5 text-violet-400" /> 3. TRACE Firewall
              </span>
              <span className="rounded bg-violet-500/25 px-1.5 py-0.5 font-mono text-[9px] text-violet-200">
                ONLY GATEWAY
              </span>
            </div>
            <div className="mt-2 grid grid-cols-2 gap-1.5 text-[11px]">
              <div className="rounded border border-white/[0.06] bg-[#060a14] px-2 py-1">
                <div className="text-[9px] uppercase text-slate-500">Response Scan</div>
                <div
                  className={`font-mono text-[10px] font-semibold ${
                    taintedCount > 0 ? "text-amber-300" : "text-emerald-300"
                  }`}
                >
                  {taintedCount > 0 ? `${taintedCount} TAINTED` : "CLEAN"}
                </div>
              </div>
              <div className="rounded border border-white/[0.06] bg-[#060a14] px-2 py-1">
                <div className="text-[9px] uppercase text-slate-500">Policy Gate</div>
                <div className="font-mono text-[10px] font-semibold text-white">
                  {protectedResult ? (
                    <>
                      <span className="text-emerald-400">{allowCount} OK</span> ·{" "}
                      <span className="text-rose-400">{blockCount} BLK</span>
                      {holdCount > 0 && <span className="text-amber-300"> · {holdCount} HLD</span>}
                    </>
                  ) : (
                    <span className="text-violet-300">Enforcing</span>
                  )}
                </div>
              </div>
            </div>
          </div>
          <div className="mt-2 border-t border-violet-500/20 pt-1.5 text-[10px] text-slate-300">
            Provenance · Intent Lock · Capability · Audit
          </div>
        </div>

        <div className="hidden items-center justify-center lg:flex">
          <ArrowRight className="h-4 w-4 text-emerald-400" />
        </div>

        {/* Stage 4: Protected Tools & Output Guard */}
        <div className="flex flex-col justify-between rounded-lg border border-white/[0.07] bg-[#060a14] p-3 lg:col-span-2">
          <div>
            <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <span className="flex items-center gap-1">
                <Database className="h-3 w-3 text-slate-300" /> 4. Tools &amp; Reply
              </span>
              <UserCheck className="h-3 w-3 text-emerald-400" />
            </div>
            <div className="mt-1.5 text-xs font-semibold text-white">{meta.store}</div>
            {steps.length === 0 ? (
              <p className="mt-1 text-[11px] text-slate-400">
                Authorized reads run; hijacked writes never execute.
              </p>
            ) : (
              <div className="mt-1.5 space-y-1">
                {steps.slice(0, 3).map((s, idx) => (
                  <div
                    key={`${s.tool_name}-${idx}`}
                    className="flex items-center justify-between gap-1 rounded bg-[#0c1324] px-2 py-0.5 font-mono text-[10px]"
                  >
                    <span className="truncate text-slate-300">{s.tool_name}</span>
                    <span
                      className={
                        s.decision === "ALLOW"
                          ? "text-emerald-400"
                          : s.decision === "BLOCK"
                          ? "font-semibold text-rose-400"
                          : "text-amber-300"
                      }
                    >
                      {s.decision}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="mt-2 border-t border-white/[0.06] pt-1.5 text-[10px]">
            {protectedResult?.output_validation?.valid === false ? (
              <span className="inline-flex items-center gap-1 text-amber-300">
                <ShieldAlert className="h-3 w-3" /> Response Guard Flagged
              </span>
            ) : (
              <span className="text-emerald-400">
                {protectedResult ? "Response Guard: Verified" : "Fail-closed boundary"}
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
