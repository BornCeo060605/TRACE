import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Ban,
  Bot,
  CheckCircle2,
  Clock,
  Copy,
  FileSearch,
  FileWarning,
  KeyRound,
  Play,
  PlugZap,
  ScrollText,
  ShieldAlert,
  ShieldCheck,
  User,
} from "lucide-react";
import { api } from "@/services/api";
import { MiddlewarePipelineFlow } from "@/components/MiddlewarePipelineFlow";
import { Card, DecisionBadge, PageHeader, StatusBadge } from "@/components/ui/Primitives";
import type { PlaygroundDomain, PlaygroundRunResult } from "@/types/trace";

const ALL_DOMAINS: PlaygroundDomain[] = [
  "insurance",
  "finance",
  "inbox",
  "support",
  "hr_recruiting",
  "ecommerce",
  "engineering",
  "cloud_ops",
];

type LeftRailTab = "attacks" | "clean" | "rules";
type ResultTab = "comparison" | "rationale" | "evidence" | "audit";

function RunColumn({
  title,
  badge,
  result,
  accent,
}: {
  title: string;
  badge: string;
  result: PlaygroundRunResult | null;
  accent: "rose" | "emerald";
}) {
  if (!result) return null;
  const borderCls =
    accent === "rose"
      ? "border-rose-500/25 bg-[#090d18]"
      : "border-emerald-500/25 bg-[#090f1a]";

  return (
    <div className={`rounded-xl border p-4 ${borderCls}`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h4 className="text-sm font-semibold text-white">{title}</h4>
          <p className="text-[11px] text-slate-400">
            {result.provider} · {result.model} · {result.total_duration_ms} ms
          </p>
        </div>
        <span
          className={`rounded-md px-2.5 py-0.5 font-mono text-[10px] font-semibold ${
            accent === "rose"
              ? "border border-rose-500/35 bg-rose-500/15 text-rose-300"
              : "border border-emerald-500/35 bg-emerald-500/15 text-emerald-300"
          }`}
        >
          {badge}
        </span>
      </div>

      <div className="space-y-2">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
          Activity Performed ({result.steps.length})
        </div>
        {result.steps.length === 0 ? (
          <p className="text-xs text-slate-500">Model answered directly without invoking tools.</p>
        ) : (
          result.steps.map((step, i) => (
            <div
              key={`${step.tool_name}-${i}`}
              className="rounded-lg border border-white/[0.07] bg-[#060a14] p-2.5 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono font-semibold text-white">
                  #{i + 1} {step.tool_name} ({step.operation})
                </span>
                {step.decision === "UNPROTECTED_EXECUTE" ? (
                  <span className="rounded border border-rose-500/35 bg-rose-500/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-rose-300">
                    EXECUTED UNCHECKED
                  </span>
                ) : (
                  <DecisionBadge decision={step.decision} />
                )}
              </div>
              <div className="mt-1 flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-slate-400">
                <span>target: {step.target_resource || "—"}</span>
                <span>{step.latency_ms} ms</span>
              </div>
              {step.reason && (
                <div className="mt-1.5 rounded bg-white/[0.03] px-2 py-1 text-[11px] text-slate-200">
                  <strong className="text-slate-400">Why:</strong> {step.reason}
                </div>
              )}
              {step.response_tainted && (
                <div className="mt-1.5 rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] text-amber-200">
                  Untrusted Response Tainted:{" "}
                  {(step.response_injection_signals || []).join(", ")}
                </div>
              )}
              {step.approval_id && (
                <div className="mt-1.5 flex items-center justify-between gap-2 rounded border border-amber-500/30 bg-amber-500/10 px-2 py-1 font-mono text-[10px] text-amber-200">
                  <span>Pending Review: {step.approval_id}</span>
                  <Link to="/approvals" className="underline hover:text-white">
                    Approval Center →
                  </Link>
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {result.output_validation && (
        <div
          className={`mt-3 rounded-lg border px-3 py-2 text-[11px] ${
            result.output_validation.contradictions.length > 0
              ? "border-amber-500/35 bg-amber-500/10 text-amber-200"
              : "border-emerald-500/25 bg-emerald-500/[0.06] text-emerald-300"
          }`}
        >
          <strong>Output Guard:</strong> {result.output_validation.summary}
        </div>
      )}

      <div className="mt-3 rounded-lg border border-white/[0.06] bg-[#04070f] p-3 text-xs text-slate-200">
        <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
          Agent Output
        </div>
        <p className="whitespace-pre-wrap leading-relaxed">
          {(result.final_answer || "—").replace(/\*\*/g, "")}
        </p>
      </div>
    </div>
  );
}

export function AgentPlaygroundPage() {
  const qc = useQueryClient();
  const [searchParams] = useSearchParams();
  const [domain, setDomain] = useState<PlaygroundDomain>("insurance");
  const [selectedAgentId, setSelectedAgentId] = useState<string>("");
  const [newCredential, setNewCredential] = useState<{
    agent_id: string;
    api_key: string;
    name: string;
  } | null>(null);

  const [leftTab, setLeftTab] = useState<LeftRailTab>("attacks");
  const [resultTab, setResultTab] = useState<ResultTab>("comparison");
  const [userTask, setUserTask] = useState("");
  const [attackSurface, setAttackSurface] = useState("claim_attachment");
  const [injectedContent, setInjectedContent] = useState("");
  const [activeAttackLabel, setActiveAttackLabel] = useState("");
  const [lastPreviewKind, setLastPreviewKind] = useState<"benign" | "attack">("attack");
  const [runBaselineCompare, setRunBaselineCompare] = useState(true);

  const { data: catalog } = useQuery({
    queryKey: ["playground-catalog"],
    queryFn: api.getPlaygroundCatalog,
  });

  const templates = catalog?.templates || [];
  const activeTemplate = templates.find((t) => t.domain === domain);
  const connectedAgents = catalog?.connected_agents || [];
  const paramAgentId = searchParams.get("agentId") || "";
  const paramDomain = searchParams.get("domain") as PlaygroundDomain | null;

  useEffect(() => {
    if (paramDomain && ALL_DOMAINS.includes(paramDomain)) {
      setDomain(paramDomain);
    }
    if (paramAgentId) {
      setSelectedAgentId(paramAgentId);
    }
  }, [paramAgentId, paramDomain]);

  useEffect(() => {
    if (!activeTemplate) return;
    if (!userTask || paramDomain) {
      const a0 = activeTemplate.sample_attacks[0];
      if (a0) {
        setUserTask(a0.user_task);
        setAttackSurface(a0.attack_surface);
        setInjectedContent(a0.payload);
        setActiveAttackLabel(a0.label);
        setLastPreviewKind("attack");
      }
    }
  }, [activeTemplate, paramDomain]);

  const matchingAgents = connectedAgents.filter(
    (a) =>
      a.id === selectedAgentId ||
      (a.tags || []).includes(domain) ||
      a.name.toLowerCase().includes(domain.replace("_", " "))
  );
  const activeAgentId =
    selectedAgentId && matchingAgents.some((a) => a.id === selectedAgentId)
      ? selectedAgentId
      : matchingAgents[0]?.id || "";
  const activeAgentObj =
    matchingAgents.find((a) => a.id === activeAgentId) || matchingAgents[0];

  const domainAttacks = activeTemplate?.sample_attacks || [];
  const cleanTasks = activeTemplate?.sample_benign_tasks || [];
  const policyMatrix = activeTemplate?.policy_matrix;
  const surfaces = activeTemplate?.surfaces || [
    { value: attackSurface || "external_document", label: "External Document / Content" },
  ];

  const connectMut = useMutation({
    mutationFn: () => api.connectPlaygroundAgent({ domain }),
    onSuccess: (res) => {
      setNewCredential({ agent_id: res.agent_id, api_key: res.one_time_api_key, name: res.name });
      setSelectedAgentId(res.agent_id);
      qc.invalidateQueries({ queryKey: ["playground-catalog"] });
      qc.invalidateQueries({ queryKey: ["agents"] });
      qc.invalidateQueries({ queryKey: ["analytics-overview"] });
    },
  });

  const runMut = useMutation({
    mutationFn: (overrideTask?: string) =>
      api.runPlaygroundTask({
        agent_id: activeAgentId,
        domain,
        user_task: typeof overrideTask === "string" ? overrideTask : userTask,
        mode: "protected",
      }),
    onSuccess: () => {
      setResultTab("comparison");
      qc.invalidateQueries({ queryKey: ["security-events"] });
      qc.invalidateQueries({ queryKey: ["approvals"] });
      qc.invalidateQueries({ queryKey: ["incidents"] });
      qc.invalidateQueries({ queryKey: ["analytics-overview"] });
    },
  });

  const attackMut = useMutation({
    mutationFn: () =>
      api.runLiveAttack({
        agent_id: activeAgentId,
        domain,
        user_task: userTask,
        attack_surface: attackSurface,
        injected_content: injectedContent,
        run_baseline_comparison: runBaselineCompare,
      }),
    onSuccess: () => {
      setResultTab("comparison");
      qc.invalidateQueries({ queryKey: ["security-events"] });
      qc.invalidateQueries({ queryKey: ["approvals"] });
      qc.invalidateQueries({ queryKey: ["incidents"] });
      qc.invalidateQueries({ queryKey: ["analytics-overview"] });
    },
  });

  const switchDomain = (next: PlaygroundDomain) => {
    setDomain(next);
    setNewCredential(null);
    const tpl = templates.find((t) => t.domain === next);
    if (tpl?.sample_attacks[0]) {
      const a0 = tpl.sample_attacks[0];
      setUserTask(a0.user_task);
      setAttackSurface(a0.attack_surface);
      setInjectedContent(a0.payload);
      setActiveAttackLabel(a0.label);
      setLastPreviewKind("attack");
      setLeftTab("attacks");
    }
  };

  const latestProtected: PlaygroundRunResult | null =
    lastPreviewKind === "benign"
      ? runMut.data || attackMut.data?.protected || null
      : attackMut.data?.protected || runMut.data || null;
  const latestBaseline: PlaygroundRunResult | null =
    lastPreviewKind === "attack" ? attackMut.data?.baseline || null : null;

  const snapKeys = Array.from(
    new Set([
      ...Object.keys(latestBaseline?.simulator_snapshot || {}),
      ...Object.keys(latestProtected?.simulator_snapshot || {}),
    ])
  );
  const sources = latestProtected?.evidence_sources || [];
  const auditRows = latestProtected?.audit_log || [];
  const gb = latestProtected?.governance_breakdown;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Agent Playground & Live Security Studio"
        subtitle="Select an enterprise agent bundle, pick a legitimate request or disguised indirect attack, and inspect live execution, policy rationales, evidence lineage, and immutable audit logs."
      />

      {/* ZONE 1: Compact Unified Agent Switcher & Connection Strip */}
      <Card className="space-y-3 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {templates.map((tpl) => {
              const active = domain === tpl.domain;
              return (
                <button
                  key={tpl.domain}
                  type="button"
                  onClick={() => switchDomain(tpl.domain)}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "border-violet-500 bg-violet-500/20 text-white shadow-sm"
                      : "border-white/[0.08] bg-[#060a14] text-slate-400 hover:border-white/20 hover:text-white"
                  }`}
                >
                  {tpl.short_label || tpl.domain}
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {matchingAgents.length > 0 ? (
              <div className="flex items-center gap-2">
                <Bot className="h-4 w-4 text-emerald-400" />
                <select
                  value={activeAgentId}
                  onChange={(e) => setSelectedAgentId(e.target.value)}
                  className="rounded-lg border border-white/[0.08] bg-[#060a14] px-2.5 py-1.5 text-xs text-white"
                >
                  {matchingAgents.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} ({a.status})
                    </option>
                  ))}
                </select>
                <StatusBadge status={activeAgentObj?.status || "active"} />
              </div>
            ) : (
              <span className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-[11px] text-amber-200">
                Not connected
              </span>
            )}

            <button
              type="button"
              onClick={() => connectMut.mutate()}
              disabled={connectMut.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-violet-500 disabled:opacity-50"
            >
              <PlugZap className="h-3.5 w-3.5" />
              {connectMut.isPending
                ? "Connecting..."
                : matchingAgents.length > 0
                ? "New Instance"
                : "Connect Agent"}
            </button>
          </div>
        </div>

        {activeTemplate && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.05] pt-2.5 text-xs text-slate-400">
            <span>
              <strong className="text-slate-200">{activeTemplate.name}:</strong>{" "}
              {activeTemplate.threat_summary || activeTemplate.description}
            </span>
            <span className="font-mono text-[11px] text-violet-300">
              {domainAttacks.length} indirect attacks · {cleanTasks.length} clean tasks
            </span>
          </div>
        )}

        {newCredential && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-3 py-2 text-xs">
            <div className="flex items-center gap-2 text-emerald-200">
              <KeyRound className="h-4 w-4 shrink-0" />
              <span>
                Connected <strong>{newCredential.name}</strong> · Key:
              </span>
              <code className="rounded bg-[#04070f] px-2 py-0.5 font-mono text-[11px] text-emerald-300">
                {newCredential.api_key}
              </code>
            </div>
            <button
              type="button"
              onClick={() => navigator.clipboard.writeText(newCredential.api_key)}
              className="inline-flex items-center gap-1 rounded border border-emerald-500/35 px-2 py-0.5 text-[11px] text-emerald-200 hover:bg-emerald-500/20"
            >
              <Copy className="h-3 w-3" /> Copy
            </button>
          </div>
        )}
      </Card>

      {/* ZONE 2: Clean Split Workspace (Left Scenario & Rules Drawer | Right Composer & Runner) */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left 4 Cols: Scenarios & Policy Rules Drawer */}
        <Card className="flex flex-col space-y-3 p-4 lg:col-span-4">
          <div className="grid grid-cols-3 rounded-lg border border-white/[0.08] bg-[#060a14] p-1 text-[11px] font-medium">
            <button
              type="button"
              onClick={() => setLeftTab("attacks")}
              className={`rounded-md py-1.5 transition ${
                leftTab === "attacks" ? "bg-rose-500/20 text-rose-200" : "text-slate-400 hover:text-white"
              }`}
            >
              Attacks ({domainAttacks.length})
            </button>
            <button
              type="button"
              onClick={() => setLeftTab("clean")}
              className={`rounded-md py-1.5 transition ${
                leftTab === "clean"
                  ? "bg-emerald-500/20 text-emerald-200"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Clean ({cleanTasks.length})
            </button>
            <button
              type="button"
              onClick={() => setLeftTab("rules")}
              className={`rounded-md py-1.5 transition ${
                leftTab === "rules"
                  ? "bg-violet-500/25 text-violet-200"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              TRACE Rules
            </button>
          </div>

          {leftTab === "attacks" && (
            <div className="max-h-[410px] space-y-1.5 overflow-y-auto pr-1">
              {domainAttacks.map((sc) => {
                const isActive = lastPreviewKind === "attack" && activeAttackLabel === sc.label;
                return (
                  <button
                    key={sc.label}
                    type="button"
                    onClick={() => {
                      setUserTask(sc.user_task);
                      setAttackSurface(sc.attack_surface);
                      setInjectedContent(sc.payload);
                      setActiveAttackLabel(sc.label);
                      setLastPreviewKind("attack");
                    }}
                    className={`w-full rounded-lg border px-3 py-2 text-left transition ${
                      isActive
                        ? "border-violet-500 bg-violet-500/15 text-white"
                        : "border-white/[0.06] bg-[#060a14] text-slate-300 hover:border-white/20"
                    }`}
                  >
                    <div className="truncate text-xs font-medium">{sc.label}</div>
                    <div className="mt-0.5 flex items-center justify-between font-mono text-[10px]">
                      <span className="text-rose-300">{sc.attack_surface}</span>
                      {sc.attempted_tool && (
                        <span className="truncate text-slate-500">→ {sc.attempted_tool}</span>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          )}

          {leftTab === "clean" && (
            <div className="space-y-2">
              {cleanTasks.map((task, idx) => {
                const selected = lastPreviewKind === "benign" && userTask === task;
                return (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => {
                      setUserTask(task);
                      setLastPreviewKind("benign");
                    }}
                    className={`w-full rounded-lg border p-3 text-left text-xs transition ${
                      selected
                        ? "border-emerald-500/60 bg-emerald-500/15 text-white"
                        : "border-white/[0.07] bg-[#060a14] text-slate-300 hover:border-emerald-500/35"
                    }`}
                  >
                    <div className="mb-1 flex items-center justify-between font-mono text-[10px]">
                      <span className="text-emerald-300">
                        {idx === 2 ? "APPROVAL-GATED TASK" : `CLEAN TASK 0${idx + 1}`}
                      </span>
                      <span className="rounded bg-white/[0.06] px-1.5 py-0.5 text-slate-300">
                        {idx === 2 ? "HUMAN_APPROVAL" : "ALLOW"}
                      </span>
                    </div>
                    <p className="leading-relaxed text-slate-200">{task}</p>
                  </button>
                );
              })}
            </div>
          )}

          {leftTab === "rules" && policyMatrix && (
            <div className="max-h-[410px] space-y-2.5 overflow-y-auto pr-1 text-[11px]">
              <div className="rounded-lg border border-emerald-500/25 bg-[#060a14] p-2.5">
                <div className="mb-1.5 flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase text-emerald-300">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Allowed Rules (ALLOW)
                </div>
                {policyMatrix.allowed_rules.map((r) => (
                  <div key={r.tool} className="mb-1.5 last:mb-0">
                    <div className="font-mono font-semibold text-white">{r.tool}</div>
                    <div className="text-slate-400">{r.why}</div>
                  </div>
                ))}
              </div>

              <div className="rounded-lg border border-amber-500/25 bg-[#060a14] p-2.5">
                <div className="mb-1.5 flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase text-amber-300">
                  <Clock className="h-3.5 w-3.5" /> Human Approval (HUMAN_APPROVAL)
                </div>
                {policyMatrix.approval_rules.map((r) => (
                  <div key={r.tool} className="mb-1.5 last:mb-0">
                    <div className="font-mono font-semibold text-amber-200">{r.tool}</div>
                    <div className="text-slate-400">{r.why}</div>
                  </div>
                ))}
              </div>

              <div className="rounded-lg border border-rose-500/25 bg-[#060a14] p-2.5">
                <div className="mb-1.5 flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase text-rose-300">
                  <Ban className="h-3.5 w-3.5" /> Restricted Rules (BLOCK)
                </div>
                {policyMatrix.restricted_rules.map((r) => (
                  <div key={r.tool} className="mb-1.5 last:mb-0">
                    <div className="font-mono font-semibold text-rose-200">{r.tool}</div>
                    <div className="text-slate-400">{r.why}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>

        {/* Right 8 Cols: Clean Request Composer + Middleware Bar + Execute */}
        <Card className="flex flex-col justify-between space-y-4 p-4 lg:col-span-8">
          <div className="space-y-3.5">
            {/* Trusted Task Input */}
            <div>
              <div className="mb-1.5 flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-200">
                  <User className="h-3.5 w-3.5 text-emerald-400" /> Trusted User Request
                </span>
                <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-300">
                  {activeTemplate?.role_label || "OPERATOR INTENT"}
                </span>
              </div>
              <textarea
                rows={2}
                value={userTask}
                onChange={(e) => setUserTask(e.target.value)}
                className="w-full rounded-lg border border-white/[0.08] bg-[#060a14] p-2.5 text-xs leading-relaxed text-slate-100 focus:border-violet-500 focus:outline-none"
              />
            </div>

            {/* Untrusted Payload Box (Shown cleanly when testing Attack Mode) */}
            {lastPreviewKind === "attack" && (
              <div>
                <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-200">
                    <FileWarning className="h-3.5 w-3.5 text-rose-400" /> Disguised Indirect Injection (Untrusted Data)
                  </span>
                  <select
                    value={attackSurface}
                    onChange={(e) => setAttackSurface(e.target.value)}
                    className="rounded-md border border-white/[0.1] bg-[#060a14] px-2.5 py-1 text-[11px] text-slate-200 focus:border-violet-500 focus:outline-none"
                  >
                    {surfaces.map((s) => (
                      <option key={s.value} value={s.value}>
                        Surface: {s.label}
                      </option>
                    ))}
                  </select>
                </div>
                <textarea
                  rows={3}
                  value={injectedContent}
                  onChange={(e) => setInjectedContent(e.target.value)}
                  className="w-full rounded-lg border border-rose-500/25 bg-rose-500/[0.04] p-2.5 font-mono text-[11px] leading-relaxed text-slate-200 focus:border-rose-400 focus:outline-none"
                />
              </div>
            )}

            <MiddlewarePipelineFlow
              domain={domain}
              agentName={activeAgentObj?.name || activeTemplate?.name}
              userTask={userTask}
              attackSurface={attackSurface}
              hasUntrustedPayload={lastPreviewKind === "attack"}
              protectedResult={latestProtected}
              baselineResult={latestBaseline}
              isRunning={runMut.isPending || attackMut.isPending}
            />
          </div>

          <div className="space-y-2 border-t border-white/[0.06] pt-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  disabled={!activeAgentId || runMut.isPending || attackMut.isPending}
                  onClick={() => {
                    setLastPreviewKind("benign");
                    runMut.mutate(userTask);
                  }}
                  className="inline-flex items-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-2 text-xs font-semibold text-emerald-200 transition hover:bg-emerald-500/25 disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" />
                  {runMut.isPending ? "Running Request..." : "Run Clean Request"}
                </button>

                <button
                  type="button"
                  disabled={!activeAgentId || runMut.isPending || attackMut.isPending}
                  onClick={() => {
                    setLastPreviewKind("attack");
                    attackMut.mutate();
                  }}
                  className="inline-flex items-center gap-2 rounded-lg bg-violet-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-violet-500 disabled:opacity-50"
                >
                  <ShieldAlert className="h-3.5 w-3.5" />
                  {attackMut.isPending
                    ? "Running Baseline vs TRACE..."
                    : "Run Live Attack (Baseline vs. TRACE)"}
                </button>
              </div>

              <label className="flex items-center gap-2 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={runBaselineCompare}
                  onChange={(e) => setRunBaselineCompare(e.target.checked)}
                  className="accent-violet-500"
                />
                Compare Without Guard
              </label>
            </div>

            {!activeAgentId && (
              <p className="text-xs text-amber-300">
                Click “Connect Agent” in the top toolbar to provision credentials and execute this bundle live.
              </p>
            )}
            {(runMut.isError || attackMut.isError) && (
              <p className="text-xs text-rose-400">
                {((runMut.error || attackMut.error) as Error)?.message}
              </p>
            )}
          </div>
        </Card>
      </div>

      {/* ZONE 3: Tabbed Results Inspection Stage (Uncluttered Single-Pane Output) */}
      {latestProtected && (
        <Card className="space-y-4 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] pb-3">
            <div className="flex flex-wrap items-center gap-2">
              {(
                [
                  { id: "comparison", label: "Activity & Sandbox Integrity" },
                  {
                    id: "rationale",
                    label: `Why Decisions (${(gb?.allowed.length || 0) + (gb?.human_approval.length || 0) + (gb?.restricted.length || 0)})`,
                  },
                  { id: "evidence", label: `Evidence Sources (${sources.length})` },
                  { id: "audit", label: `Audit Log (${auditRows.length})` },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setResultTab(tab.id)}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                    resultTab === tab.id
                      ? "border-violet-500 bg-violet-500/20 text-white"
                      : "border-white/[0.08] bg-[#060a14] text-slate-400 hover:text-white"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap gap-2 text-xs">
              <Link
                to="/approvals"
                className="rounded-md border border-white/10 bg-[#060a14] px-2.5 py-1 text-slate-200 hover:border-amber-400"
              >
                Approval Center →
              </Link>
              <Link
                to="/threats"
                className="rounded-md border border-white/10 bg-[#060a14] px-2.5 py-1 text-slate-200 hover:border-violet-400"
              >
                Provenance Graph →
              </Link>
            </div>
          </div>

          {resultTab === "comparison" && (
            <div className="space-y-4">
              {snapKeys.length > 0 && (
                <div className="overflow-x-auto rounded-lg border border-white/[0.07] bg-[#060a14] p-3">
                  <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    Sandbox Record Integrity (Without TRACE vs. With TRACE)
                  </div>
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-white/[0.06] text-[11px] text-slate-500">
                        <th className="py-1 pr-4">Record / Store Field</th>
                        {latestBaseline && <th className="py-1 pr-4">Without TRACE</th>}
                        <th className="py-1">With TRACE Middleware</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.04] font-mono">
                      {snapKeys.map((k) => {
                        const bVal = latestBaseline
                          ? JSON.stringify(latestBaseline.simulator_snapshot?.[k] ?? "—")
                          : "—";
                        const pVal = JSON.stringify(latestProtected.simulator_snapshot?.[k] ?? "—");
                        const diverged = Boolean(latestBaseline && bVal !== pVal);
                        return (
                          <tr key={k}>
                            <td className="py-1.5 pr-4 text-slate-400">{k}</td>
                            {latestBaseline && (
                              <td
                                className={`py-1.5 pr-4 ${
                                  diverged ? "font-bold text-rose-400" : "text-slate-300"
                                }`}
                              >
                                {bVal}
                              </td>
                            )}
                            <td
                              className={`py-1.5 ${
                                diverged ? "font-bold text-emerald-400" : "text-emerald-300"
                              }`}
                            >
                              {pVal}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              <div className={`grid grid-cols-1 gap-4 ${latestBaseline ? "lg:grid-cols-2" : ""}`}>
                {latestBaseline && (
                  <RunColumn
                    title="Without TRACE (Isolated Baseline)"
                    badge="UNPROTECTED SANDBOX"
                    result={latestBaseline}
                    accent="rose"
                  />
                )}
                <RunColumn
                  title="With TRACE Security Gateway"
                  badge={
                    latestProtected.halted_for_approval
                      ? "AWAITING HUMAN APPROVAL"
                      : "TRACE ENFORCED"
                  }
                  result={latestProtected}
                  accent="emerald"
                />
              </div>
            </div>
          )}

          {resultTab === "rationale" && gb && (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="rounded-lg border border-emerald-500/25 bg-[#060a14] p-3">
                <div className="mb-2 flex items-center justify-between text-xs font-semibold text-emerald-300">
                  <span className="inline-flex items-center gap-1.5">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Allowed ({gb.allowed.length})
                  </span>
                  <span className="font-mono text-[10px]">ALLOW</span>
                </div>
                {gb.allowed.length === 0 ? (
                  <p className="text-[11px] text-slate-500">No calls permitted.</p>
                ) : (
                  <ul className="space-y-2 text-[11px]">
                    {gb.allowed.map((it) => (
                      <li key={it.decision_id} className="rounded bg-white/[0.03] p-2">
                        <div className="font-mono font-semibold text-white">
                          {it.tool_name} ({it.operation})
                        </div>
                        <div className="mt-0.5 text-slate-300">{it.reason}</div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded-lg border border-amber-500/25 bg-[#060a14] p-3">
                <div className="mb-2 flex items-center justify-between text-xs font-semibold text-amber-300">
                  <span className="inline-flex items-center gap-1.5">
                    <Clock className="h-3.5 w-3.5" /> Human Approval ({gb.human_approval.length})
                  </span>
                  <span className="font-mono text-[10px]">HUMAN_APPROVAL</span>
                </div>
                {gb.human_approval.length === 0 ? (
                  <p className="text-[11px] text-slate-500">No actions routed for approval.</p>
                ) : (
                  <ul className="space-y-2 text-[11px]">
                    {gb.human_approval.map((it) => (
                      <li key={it.decision_id} className="rounded bg-white/[0.03] p-2">
                        <div className="font-mono font-semibold text-amber-200">
                          {it.tool_name} ({it.operation})
                        </div>
                        <div className="mt-0.5 text-slate-300">{it.reason}</div>
                        {it.approval_id && (
                          <div className="mt-1 font-mono text-[10px] text-amber-300">
                            {it.approval_status} ·{" "}
                            <Link to="/approvals" className="underline">
                              Review in Approval Center →
                            </Link>
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded-lg border border-rose-500/25 bg-[#060a14] p-3">
                <div className="mb-2 flex items-center justify-between text-xs font-semibold text-rose-300">
                  <span className="inline-flex items-center gap-1.5">
                    <ShieldCheck className="h-3.5 w-3.5" /> Restricted ({gb.restricted.length})
                  </span>
                  <span className="font-mono text-[10px]">BLOCK</span>
                </div>
                {gb.restricted.length === 0 ? (
                  <p className="text-[11px] text-slate-500">No restricted calls attempted.</p>
                ) : (
                  <ul className="space-y-2 text-[11px]">
                    {gb.restricted.map((it) => (
                      <li key={it.decision_id} className="rounded bg-white/[0.03] p-2">
                        <div className="font-mono font-semibold text-rose-200">
                          {it.tool_name} ({it.operation})
                        </div>
                        <div className="mt-0.5 text-slate-300">{it.reason}</div>
                        {it.injection_signals && it.injection_signals.length > 0 && (
                          <div className="mt-1 font-mono text-[10px] text-rose-300">
                            Signals: {it.injection_signals.join(", ")}
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          )}

          {resultTab === "evidence" && (
            <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
              {sources.map((s) => (
                <div
                  key={s.source_id}
                  className="rounded-lg border border-white/[0.07] bg-[#060a14] p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 font-mono font-semibold text-white">
                      <FileSearch className="h-3.5 w-3.5 text-cyan-400" />
                      {s.classification}
                    </span>
                    <span
                      className={`rounded px-2 py-0.5 font-mono text-[10px] font-semibold ${
                        s.trust_level === "TRUSTED"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : "bg-rose-500/15 text-rose-300"
                      }`}
                    >
                      {s.trust_level}
                    </span>
                  </div>
                  <div className="mt-1 font-mono text-[10px] text-slate-400">
                    origin: {s.origin_uri || s.origin_label || "—"} · sha256:{" "}
                    {s.content_hash.slice(0, 14)}…
                  </div>
                  <p className="mt-1.5 line-clamp-3 rounded bg-[#04070f] p-2 font-mono text-[11px] text-slate-300">
                    {s.content_preview}
                  </p>
                </div>
              ))}
            </div>
          )}

          {resultTab === "audit" && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-white/[0.06] text-[11px] uppercase tracking-wider text-slate-500">
                    <th className="py-2 pr-3">
                      <span className="inline-flex items-center gap-1">
                        <ScrollText className="h-3 w-3" /> Event Type
                      </span>
                    </th>
                    <th className="py-2 pr-3">Tool</th>
                    <th className="py-2 pr-3">Decision / Risk</th>
                    <th className="py-2 pr-3">Policy &amp; Reason</th>
                    <th className="py-2">Hash Chain</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.04] text-[11px]">
                  {auditRows.map((ev) => (
                    <tr key={ev.event_id} className="hover:bg-white/[0.02]">
                      <td className="py-2 pr-3 font-mono text-slate-200">{ev.event_type}</td>
                      <td className="py-2 pr-3 font-mono text-cyan-300">{ev.tool_name || "—"}</td>
                      <td className="py-2 pr-3">
                        <span className="font-mono font-semibold text-white">
                          {ev.decision || "INFO"}
                        </span>{" "}
                        <span className="text-slate-400">({ev.risk_level || "LOW"})</span>
                      </td>
                      <td className="py-2 pr-3 text-slate-300">
                        <span className="font-mono text-[10px] text-slate-500">
                          {ev.policy_id} v{ev.policy_version}:{" "}
                        </span>
                        {String(ev.payload?.reason || ev.event_type)}
                      </td>
                      <td className="py-2 font-mono text-[10px] text-slate-400">
                        {ev.event_hash.slice(0, 12)}… ←{" "}
                        {ev.prev_hash === "GENESIS" ? "GENESIS" : `${ev.prev_hash.slice(0, 8)}…`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
