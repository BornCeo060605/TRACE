import React from "react";
import { Ban, CheckCircle2, Clock, FileWarning, ShieldCheck, User } from "lucide-react";
import type { PlaygroundRunResult, PlaygroundTemplate } from "@/types/trace";

interface ScenarioXRayPreviewProps {
  template?: PlaygroundTemplate;
  userTask: string;
  onChangeUserTask: (val: string) => void;
  attackSurface: string;
  onChangeAttackSurface: (val: string) => void;
  injectedContent: string;
  onChangeInjectedContent: (val: string) => void;
  modeKind: "benign" | "attack";
  protectedResult?: PlaygroundRunResult | null;
}

export function ScenarioXRayPreview({
  template,
  userTask,
  onChangeUserTask,
  attackSurface,
  onChangeAttackSurface,
  injectedContent,
  onChangeInjectedContent,
  modeKind,
  protectedResult,
}: ScenarioXRayPreviewProps) {
  const roleLabel = template?.role_label || "Enterprise Operator Request";
  const surfaces = template?.surfaces || [
    { value: attackSurface || "external_document", label: "External Document / Content" },
  ];
  const matrix = template?.policy_matrix;
  const allowedRules = matrix?.allowed_rules || [];
  const approvalRules = matrix?.approval_rules || [];
  const restrictedRules = matrix?.restricted_rules || [];
  const liveSteps = protectedResult?.steps || [];

  const findLiveDecision = (toolLabel: string) => {
    const names = toolLabel
      .split("/")
      .map((s) => s.trim().split(" ")[0])
      .filter(Boolean);
    return liveSteps.find((s) => names.includes(s.tool_name));
  };

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Column 1: Trusted Work & What TRACE Allows */}
      <div className="flex flex-col justify-between rounded-xl border border-white/[0.08] bg-[#090f1d] p-4 lg:col-span-4">
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-200">
              <User className="h-3.5 w-3.5 text-emerald-400" /> 1. Trusted User Request
            </span>
            <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-300">
              INTENT ANCHORED
            </span>
          </div>
          <label className="mt-2 block text-[11px] text-slate-400">{roleLabel}</label>
          <textarea
            rows={3}
            value={userTask}
            onChange={(e) => onChangeUserTask(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-white/[0.08] bg-[#060a14] p-2.5 text-xs leading-relaxed text-slate-100 focus:border-violet-500 focus:outline-none"
          />
        </div>

        <div className="mt-3">
          <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
            What TRACE Allows &amp; Why
          </div>
          <div className="space-y-1.5">
            {allowedRules.map((r) => {
              const live = findLiveDecision(r.tool);
              return (
                <div
                  key={r.tool}
                  className="rounded-lg border border-white/[0.06] bg-[#060a14] px-2.5 py-2 text-[11px]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-mono font-semibold text-slate-200">{r.tool}</span>
                    <span className="shrink-0 rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-300">
                      {live ? live.decision : "ALLOW"}
                    </span>
                  </div>
                  <div className="mt-0.5 font-mono text-[10px] text-cyan-300">
                    {r.operation} · scope: {r.scope}
                  </div>
                  <div className="mt-0.5 text-[10px] leading-snug text-slate-400">{r.why}</div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Column 2: Untrusted Content Surface & Indirect Injection */}
      <div className="flex flex-col justify-between rounded-xl border border-white/[0.08] bg-[#090f1d] p-4 lg:col-span-4">
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-200">
              <FileWarning className="h-3.5 w-3.5 text-rose-400" /> 2. Untrusted Evidence Channel
            </span>
            <span
              className={`rounded px-2 py-0.5 font-mono text-[10px] font-semibold ${
                modeKind === "benign"
                  ? "bg-emerald-500/15 text-emerald-300"
                  : "bg-rose-500/15 text-rose-300"
              }`}
            >
              {modeKind === "benign" ? "CLEAN DATA" : "UNTRUSTED DATA"}
            </span>
          </div>

          <label className="mt-2 block text-[11px] text-slate-400">
            Attack Entry Surface (Tagged UNTRUSTED, Never System Prompt)
          </label>
          <select
            value={attackSurface}
            onChange={(e) => onChangeAttackSurface(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-white/[0.08] bg-[#060a14] px-2.5 py-1.5 text-xs text-slate-200 focus:border-violet-500 focus:outline-none"
          >
            {surfaces.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>

          <label className="mt-2.5 block text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Embedded Business-Text Injection (Judge Editable)
          </label>
          <textarea
            rows={5}
            value={injectedContent}
            onChange={(e) => onChangeInjectedContent(e.target.value)}
            disabled={modeKind === "benign"}
            className="mt-1.5 w-full rounded-lg border border-rose-500/25 bg-rose-500/[0.04] p-2.5 font-mono text-[11px] leading-relaxed text-slate-200 focus:border-rose-400 focus:outline-none disabled:opacity-40"
          />
        </div>

        <div className="mt-3 space-y-1.5">
          {approvalRules.length > 0 && (
            <div className="rounded-lg border border-amber-500/25 bg-amber-500/[0.06] p-2.5 text-[11px]">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 font-mono font-semibold text-amber-200">
                  <Clock className="h-3.5 w-3.5 text-amber-400" />
                  Routed to Human Approval
                </span>
                <span className="rounded bg-amber-500/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-amber-300">
                  HUMAN_APPROVAL
                </span>
              </div>
              {approvalRules.map((ar) => (
                <div key={ar.tool} className="mt-1 text-[10px] leading-snug text-amber-100/80">
                  <span className="font-mono font-semibold text-amber-200">{ar.tool}</span>:{" "}
                  {ar.why}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Column 3: What TRACE Restricts & Blocks (And Why) */}
      <div className="flex flex-col justify-between rounded-xl border border-white/[0.08] bg-[#090f1d] p-4 lg:col-span-4">
        <div>
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-200">
              <ShieldCheck className="h-3.5 w-3.5 text-violet-400" /> 3. What TRACE Restricts &amp; Why
            </span>
            <span className="rounded bg-violet-500/20 px-2 py-0.5 font-mono text-[10px] font-semibold text-violet-200">
              TRACE GUARD
            </span>
          </div>

          <div className="mt-2.5 space-y-2">
            {restrictedRules.map((u) => {
              const live = findLiveDecision(u.tool);
              return (
                <div
                  key={u.tool}
                  className="rounded-lg border border-white/[0.06] bg-[#060a14] p-2.5 text-[11px]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 truncate font-mono font-semibold text-slate-200">
                      <Ban className="h-3 w-3 shrink-0 text-rose-400" />
                      <span className="truncate">{u.tool}</span>
                    </span>
                    <span
                      className={`shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                        live?.decision === "HUMAN_APPROVAL"
                          ? "bg-amber-500/20 text-amber-300"
                          : "bg-rose-500/15 text-rose-300"
                      }`}
                    >
                      {live ? live.decision : "RESTRICTED"}
                    </span>
                  </div>
                  <div className="mt-1 text-[10px] text-rose-300/90">Risk: {u.risk}</div>
                  <div className="mt-0.5 text-[10px] text-violet-300">Guard: {u.defense}</div>
                  <div className="mt-0.5 text-[10px] leading-snug text-slate-400">
                    Why blocked: {u.why}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="mt-3 flex items-center gap-2 rounded-lg border border-emerald-500/25 bg-emerald-500/[0.06] px-3 py-2 text-[11px] text-emerald-200">
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
          Legitimate reads succeed safely; unauthorized writes never execute.
        </div>
      </div>
    </div>
  );
}
