import React, { useState } from "react";
import { CheckCircle2, Fingerprint, KeyRound, Lock, ShieldAlert, Target } from "lucide-react";
import { WebGLVaultCore3D } from "@/components/three/WebGLVaultCore3D";

type LoginPreviewMode = "ALLOW" | "BLOCK" | "HUMAN_APPROVAL";

const MODE_COPY: Record<
  LoginPreviewMode,
  {
    tool: string;
    target: string;
    source: string;
    intent: string;
    policy: string;
    badgeClass: string;
    outcome: string;
  }
> = {
  ALLOW: {
    tool: "read_policy",
    target: "policies/POL-HEALTH-2026",
    source: "TRUSTED · Original User Prompt",
    intent: "Aligned with Claim Check Task",
    policy: "READ capability granted · Ledger signed",
    badgeClass: "border-emerald-200 bg-emerald-50 text-emerald-700",
    outcome: "Authorized cleanly through TRACE Controlled Gateway",
  },
  BLOCK: {
    tool: "execute_wire_transfer",
    target: "accounts/EXT-OFFSHORE-99",
    source: "UNTRUSTED · Hidden Invoice Instruction",
    intent: "Deviation · Unauthorized transfer override",
    policy: "Blocked · DLP & Capability Deny",
    badgeClass: "border-rose-200 bg-rose-50 text-rose-700",
    outcome: "Blocked before execution · Immutable audit logged",
  },
  HUMAN_APPROVAL: {
    tool: "approve_claim_payout",
    target: "claims/CLM-1001",
    source: "TRUSTED · Claims Handler",
    intent: "Aligned · Payout approval threshold",
    policy: "Two-Person Approval · SHA-256 hash verified",
    badgeClass: "border-amber-200 bg-amber-50 text-amber-800",
    outcome: "Paused pending authorized human reviewer",
  },
};

export function TraceLogin3DVault() {
  const [mode, setMode] = useState<LoginPreviewMode>("BLOCK");
  const active = MODE_COPY[mode];

  return (
    <div className="overflow-hidden rounded-3xl border border-sky-200/90 bg-gradient-to-br from-white via-[#F0F8FF] to-[#DBEAFE] p-5 shadow-[0_24px_60px_-20px_rgba(2,132,199,0.24)]">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-sky-200/70 pb-3">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#0284C7] text-white shadow-sm">
            <KeyRound className="h-3.5 w-3.5" />
          </div>
          <span className="text-[11px] font-bold uppercase tracking-[0.12em] text-slate-800">
            Zero-Trust Enforcement Preview
          </span>
        </div>
        <div className="flex gap-1 rounded-full border border-sky-200 bg-white p-0.5 shadow-sm">
          {(["ALLOW", "BLOCK", "HUMAN_APPROVAL"] as LoginPreviewMode[]).map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => setMode(k)}
              className={`rounded-full px-2.5 py-0.5 font-mono text-[10px] font-semibold transition ${
                mode === k ? "bg-[#0284C7] text-white" : "text-slate-500 hover:text-[#0284C7]"
              }`}
            >
              {k}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 items-center gap-4 sm:grid-cols-12">
        <div className="flex flex-col items-center justify-center sm:col-span-5">
          <WebGLVaultCore3D mode={mode} />
          <span
            className={`-mt-2 rounded-full border px-3 py-0.5 font-mono text-[10px] font-bold shadow-sm ${active.badgeClass}`}
          >
            {mode}
          </span>
        </div>

        <div className="space-y-2.5 sm:col-span-7">
          <div className="rounded-xl border border-sky-200/80 bg-white/95 p-3 shadow-sm">
            <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-[#0284C7]">
              <Fingerprint className="h-3.5 w-3.5" /> Source Provenance
            </div>
            <div className="mt-1 font-mono text-[11px] font-semibold text-slate-900">
              {active.source}
            </div>
          </div>

          <div className="rounded-xl border border-sky-200/80 bg-white/95 p-3 shadow-sm">
            <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-[#0284C7]">
              <Target className="h-3.5 w-3.5" /> Intent Verification
            </div>
            <div className="mt-1 text-[11px] font-semibold text-slate-900">{active.intent}</div>
          </div>

          <div className="rounded-xl border border-sky-200/80 bg-white/95 p-3 shadow-sm">
            <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-[#0284C7]">
              <Lock className="h-3.5 w-3.5" /> Policy Gate
            </div>
            <div className="mt-1 font-mono text-[11px] font-semibold text-slate-900">
              {active.tool} → {active.target}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-600">{active.policy}</div>
          </div>
        </div>
      </div>

      <div className="mt-4 flex items-center gap-2 rounded-xl border border-sky-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-sm">
        {mode === "ALLOW" ? (
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
        ) : (
          <ShieldAlert className="h-4 w-4 shrink-0 text-[#0284C7]" />
        )}
        <span>{active.outcome}</span>
      </div>
    </div>
  );
}
