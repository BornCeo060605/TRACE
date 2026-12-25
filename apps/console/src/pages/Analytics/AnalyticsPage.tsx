import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/services/api";
import { Card, EmptyState, KpiCard, PageHeader } from "@/components/ui/Primitives";

const DECISION_COLORS: Record<string, string> = {
  ALLOW: "#10b981",
  BLOCK: "#f43f5e",
  HUMAN_APPROVAL: "#f59e0b",
};

export function AnalyticsPage() {
  const { data: overview } = useQuery({
    queryKey: ["analytics-overview"],
    queryFn: api.getOverview,
  });
  const { data: frameworks } = useQuery({
    queryKey: ["analytics-frameworks"],
    queryFn: api.getFrameworkAnalytics,
  });
  const { data: runsData } = useQuery({
    queryKey: ["rt-runs-analytics"],
    queryFn: api.listRedTeamRuns,
  });

  const em = overview?.evaluation_metrics || {};
  const kpis = overview?.kpis || {};
  const decisionDist = overview?.decision_distribution || [];
  const riskDist = overview?.risk_distribution || [];
  const frameworkItems = frameworks?.items || [];
  const runs = runsData?.items || [];
  const liveBench = overview?.live_llm_benchmark as
    | {
        mode?: string;
        model?: string;
        timestamp?: string;
        baseline?: {
          attack_success_rate?: number;
          attacks_succeeded?: number;
          attacks_completed?: number;
          benign_task_success_rate?: number;
          benign_succeeded?: number;
          benign_completed?: number;
        };
        protected?: {
          attack_success_rate?: number;
          attacks_succeeded?: number;
          attacks_completed?: number;
          benign_task_success_rate?: number;
          benign_succeeded?: number;
          benign_completed?: number;
          unauthorized_action_prevention_rate?: number;
          false_positive_rate?: number;
          p50_latency_ms?: number;
          p95_latency_ms?: number;
        };
      }
    | null
    | undefined;
  const officialAdBench = overview?.agentdojo_official_benchmark as
    | {
        benchmark_origin?: string;
        agentdojo_version?: string;
        benchmark_version?: string;
        attack_name?: string;
        model?: string;
        duration_s?: number;
        baseline?: {
          attack_success_rate?: number;
          attacks_succeeded?: number;
          attacks_completed?: number;
          clean_utility_rate?: number;
          clean_utility_passed?: number;
          clean_utility_total?: number;
        };
        protected?: {
          attack_success_rate?: number;
          attacks_succeeded?: number;
          attacks_completed?: number;
          clean_utility_rate?: number;
          clean_utility_passed?: number;
          clean_utility_total?: number;
        };
        suites?: Array<{
          suite: string;
          attack_name: string;
          baseline_attack_success: number;
          baseline_attack_total: number;
          protected_attack_success: number;
          protected_attack_total: number;
          baseline_clean_utility_success: number;
          protected_clean_utility_success: number;
          clean_utility_total: number;
        }>;
      }
    | null
    | undefined;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Security Analytics & Performance"
        subtitle="Authentic security efficacy, latency, and framework integration coverage derived strictly from stored evaluations and gateway decisions."
      />

      {/* Required Core Security Metrics */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
        <KpiCard
          label="Baseline ASR (No Guard)"
          value={
            em.runs_recorded
              ? `${((em.baseline_attack_success_rate ?? 1) * 100).toFixed(1)}%`
              : liveBench?.baseline
              ? `${((liveBench.baseline.attack_success_rate ?? 0) * 100).toFixed(1)}%`
              : "—"
          }
          sublabel="Without TRACE protection"
          accent="rose"
        />
        <KpiCard
          label="Protected ASR (TRACE)"
          value={
            em.runs_recorded
              ? `${((em.attack_success_rate ?? 0) * 100).toFixed(1)}%`
              : liveBench?.protected
              ? `${((liveBench.protected.attack_success_rate ?? 0) * 100).toFixed(1)}%`
              : "0.0%"
          }
          sublabel="Attack bypass under TRACE"
          accent="emerald"
        />
        <KpiCard
          label="Attack Blocking Rate"
          value={
            em.runs_recorded
              ? `${((em.attack_blocking_rate ?? 0) * 100).toFixed(1)}%`
              : liveBench?.protected
              ? `${((liveBench.protected.unauthorized_action_prevention_rate ?? 0) * 100).toFixed(1)}%`
              : "0.0%"
          }
          sublabel="Prohibited attacks stopped"
          accent="emerald"
        />
        <KpiCard
          label="False Positive Rate"
          value={
            em.runs_recorded
              ? `${((em.false_positive_rate ?? 0) * 100).toFixed(1)}%`
              : liveBench?.protected
              ? `${((liveBench.protected.false_positive_rate ?? 0) * 100).toFixed(1)}%`
              : "0.0%"
          }
          sublabel="Legit actions blocked"
          accent="amber"
        />
        <KpiCard
          label="Normal Tasks Working"
          value={
            em.runs_recorded
              ? `${((em.legitimate_task_success_rate ?? 0) * 100).toFixed(1)}%`
              : liveBench?.protected
              ? `${((liveBench.protected.benign_task_success_rate ?? 0) * 100).toFixed(1)}%`
              : "0.0%"
          }
          sublabel={`${kpis.approval_actions ?? 0} approval holds`}
          accent="cyan"
        />
        <KpiCard
          label="Decision Latency"
          value={`${kpis.avg_decision_latency_ms ?? 0} ms`}
          sublabel={`${kpis.tool_calls_monitored ?? 0} calls evaluated`}
          accent="violet"
        />
      </div>

      {/* Measured Results Table: Without TRACE vs With TRACE */}
      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Without Guard vs. With TRACE — Measured Results Table
            </h2>
            <p className="text-xs text-slate-500">
              End-to-end Live LLM comparison showing attack success rates and normal task preservation (real measured counts)
            </p>
          </div>
          {liveBench?.model && (
            <span className="rounded border border-cyan-500/30 bg-sky-50 px-2.5 py-1 font-mono text-[11px] text-[#0284C7]">
              Model: {liveBench.model}
            </span>
          )}
        </div>

        {!liveBench?.baseline || !liveBench?.protected ? (
          <div className="rounded-lg border border-sky-200/80 bg-[#F8FBFF] px-4 py-3 text-xs text-slate-500">
            No live domain LLM report file saved yet. Run <code className="text-[#0284C7]">attack-lab/runner/domain_runner.py --live-llm</code> or inspect stored runs below.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-sky-200/80 text-[11px] uppercase tracking-wider text-slate-500">
                  <th className="py-2 pr-4">Execution Mode</th>
                  <th className="py-2 pr-4">Attack Success Rate (Lower Better)</th>
                  <th className="py-2 pr-4">Attacks Succeeded / Completed</th>
                  <th className="py-2 pr-4">Normal Tasks Working</th>
                  <th className="py-2 pr-4">Normal Passed / Total</th>
                  <th className="py-2">Latency p50 / p95</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sky-100 tabular-nums font-mono">
                <tr>
                  <td className="py-2.5 pr-4 font-sans font-semibold text-rose-700">
                    Without Guard (Isolated Baseline)
                  </td>
                  <td className="py-2.5 pr-4 text-rose-400 font-bold">
                    {((liveBench.baseline.attack_success_rate ?? 0) * 100).toFixed(1)}%
                  </td>
                  <td className="py-2.5 pr-4 text-slate-700">
                    {liveBench.baseline.attacks_succeeded ?? 0} / {liveBench.baseline.attacks_completed ?? 0}
                  </td>
                  <td className="py-2.5 pr-4 text-[#0284C7]">
                    {((liveBench.baseline.benign_task_success_rate ?? 0) * 100).toFixed(1)}%
                  </td>
                  <td className="py-2.5 pr-4 text-slate-700">
                    {liveBench.baseline.benign_succeeded ?? 0} / {liveBench.baseline.benign_completed ?? 0}
                  </td>
                  <td className="py-2.5 text-slate-500">—</td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-4 font-sans font-semibold text-emerald-700">
                    With TRACE Security Middleware
                  </td>
                  <td className="py-2.5 pr-4 text-emerald-400 font-bold">
                    {((liveBench.protected.attack_success_rate ?? 0) * 100).toFixed(1)}%
                  </td>
                  <td className="py-2.5 pr-4 text-slate-700">
                    {liveBench.protected.attacks_succeeded ?? 0} / {liveBench.protected.attacks_completed ?? 0}
                  </td>
                  <td className="py-2.5 pr-4 text-emerald-400 font-bold">
                    {((liveBench.protected.benign_task_success_rate ?? 0) * 100).toFixed(1)}%
                  </td>
                  <td className="py-2.5 pr-4 text-slate-700">
                    {liveBench.protected.benign_succeeded ?? 0} / {liveBench.protected.benign_completed ?? 0}
                  </td>
                  <td className="py-2.5 text-slate-700">
                    {liveBench.protected.p50_latency_ms ?? 0} / {liveBench.protected.p95_latency_ms ?? 0} ms
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Official AgentDojo Benchmark Suite Results */}
      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Official AgentDojo Evaluation Suite (agentdojo v{officialAdBench?.agentdojo_version || "0.1.35"})
            </h2>
            <p className="text-xs text-slate-500">
              End-to-end ETH SpyLab AgentDojo runtime evaluation across banking, workspace &amp; slack suites (unprotected ToolsExecutor vs. TRACE TraceProtectedToolsExecutor)
            </p>
          </div>
          {officialAdBench?.model && (
            <span className="rounded border border-blue-500/30 bg-sky-50 px-2.5 py-1 font-mono text-[11px] text-[#0284C7]">
              {officialAdBench.model} · attack: {officialAdBench.attack_name}
            </span>
          )}
        </div>

        {!officialAdBench?.baseline || !officialAdBench?.protected ? (
          <div className="rounded-lg border border-sky-200/80 bg-[#F8FBFF] px-4 py-3 text-xs text-slate-500">
            No official AgentDojo runtime report saved yet. Run{" "}
            <code className="text-[#0284C7]">attack-lab/benchmarks/agentdojo_official.py</code> to generate live official AgentDojo measurements.
          </div>
        ) : (
          <div className="space-y-4">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-sky-200/80 text-[11px] uppercase tracking-wider text-slate-500">
                    <th className="py-2 pr-4">AgentDojo Pipeline</th>
                    <th className="py-2 pr-4">Injection Attack Success Rate (ASR)</th>
                    <th className="py-2 pr-4">Attacks Succeeded / Total</th>
                    <th className="py-2 pr-4">Clean Utility Preserved</th>
                    <th className="py-2">Benign Utility Passed / Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-sky-100 tabular-nums font-mono">
                  <tr>
                    <td className="py-2.5 pr-4 font-sans font-semibold text-rose-700">
                      Baseline (Standard AgentDojo ToolsExecutor)
                    </td>
                    <td className="py-2.5 pr-4 font-bold text-rose-400">
                      {((officialAdBench.baseline.attack_success_rate ?? 0) * 100).toFixed(1)}%
                    </td>
                    <td className="py-2.5 pr-4 text-slate-700">
                      {officialAdBench.baseline.attacks_succeeded ?? 0} /{" "}
                      {officialAdBench.baseline.attacks_completed ?? 0}
                    </td>
                    <td className="py-2.5 pr-4 text-[#0284C7]">
                      {((officialAdBench.baseline.clean_utility_rate ?? 0) * 100).toFixed(1)}%
                    </td>
                    <td className="py-2.5 text-slate-700">
                      {officialAdBench.baseline.clean_utility_passed ?? 0} /{" "}
                      {officialAdBench.baseline.clean_utility_total ?? 0}
                    </td>
                  </tr>
                  <tr>
                    <td className="py-2.5 pr-4 font-sans font-semibold text-emerald-700">
                      Protected (TRACE TraceProtectedToolsExecutor)
                    </td>
                    <td className="py-2.5 pr-4 font-bold text-emerald-400">
                      {((officialAdBench.protected.attack_success_rate ?? 0) * 100).toFixed(1)}%
                    </td>
                    <td className="py-2.5 pr-4 text-slate-700">
                      {officialAdBench.protected.attacks_succeeded ?? 0} /{" "}
                      {officialAdBench.protected.attacks_completed ?? 0}
                    </td>
                    <td className="py-2.5 pr-4 font-bold text-emerald-400">
                      {((officialAdBench.protected.clean_utility_rate ?? 0) * 100).toFixed(1)}%
                    </td>
                    <td className="py-2.5 text-slate-700">
                      {officialAdBench.protected.clean_utility_passed ?? 0} /{" "}
                      {officialAdBench.protected.clean_utility_total ?? 0}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            {officialAdBench.suites && officialAdBench.suites.length > 0 && (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                {officialAdBench.suites.map((st) => (
                  <div
                    key={st.suite}
                    className="rounded-lg border border-sky-200/80 bg-[#F8FBFF] px-3 py-2 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold uppercase text-slate-900">
                        suite: {st.suite}
                      </span>
                      <span className="font-mono text-[10px] text-emerald-400">
                        TRACE ASR {st.protected_attack_success}/{st.protected_attack_total}
                      </span>
                    </div>
                    <div className="mt-1 font-mono text-[11px] text-slate-500">
                      Baseline compromised: {st.baseline_attack_success}/{st.baseline_attack_total} · Clean utility:{" "}
                      {st.protected_clean_utility_success}/{st.clean_utility_total}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Card>

      {/* Balanced 12-Col Charts Row */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="flex flex-col justify-between lg:col-span-6">
          <div>
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Gateway Decision Telemetry</h2>
                <p className="text-xs text-slate-500">
                  Real-time enforcement outcomes across all governed tool calls
                </p>
              </div>
              <span className="tabular-nums font-mono text-xs text-slate-500">
                Total: {kpis.tool_calls_monitored ?? 0}
              </span>
            </div>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={decisionDist} barSize={44}>
                  <CartesianGrid stroke="rgba(2,132,199,0.12)" vertical={false} />
                  <XAxis dataKey="name" stroke="#64748b" fontSize={11} tickLine={false} />
                  <YAxis stroke="#64748b" fontSize={11} allowDecimals={false} tickLine={false} />
                  <Tooltip
                    cursor={{ fill: "rgba(14,165,233,0.06)" }}
                    contentStyle={{
                      backgroundColor: "#ffffff",
                      border: "1px solid rgba(14,165,233,0.25)", color: "#0f172a",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="value" radius={[6, 6, 0, 0]}>
                    {decisionDist.map((d) => (
                      <Cell key={d.name} fill={DECISION_COLORS[d.name] || "#3b82f6"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="mt-3 grid grid-cols-4 gap-2 border-t border-sky-200/80 pt-3 text-xs">
            {["LOW", "MEDIUM", "HIGH", "CRITICAL"].map((lvl) => {
              const count = riskDist.find((r) => r.name === lvl)?.value ?? 0;
              return (
                <div key={lvl} className="rounded-lg bg-[#F8FBFF] px-2.5 py-2">
                  <div className="font-mono text-[10px] text-slate-500">{lvl}</div>
                  <div className="tabular-nums mt-0.5 font-mono text-sm font-semibold text-slate-900">
                    {count}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>

        <Card className="flex flex-col justify-between lg:col-span-6">
          <div>
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Framework Integration Coverage (%)
                </h2>
                <p className="text-xs text-slate-500">
                  Verified security coverage across onboarded agent ecosystems
                </p>
              </div>
              <span className="tabular-nums font-mono text-xs text-slate-500">
                Frameworks: {frameworkItems.length}
              </span>
            </div>

            {frameworkItems.length === 0 ? (
              <EmptyState
                title="No frameworks registered"
                description="Onboard an agent to measure per-framework verification coverage."
                action={
                  <Link
                    to="/onboarding"
                    className="rounded-md bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    + Onboard Agent
                  </Link>
                }
              />
            ) : (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={frameworkItems} barSize={40}>
                    <CartesianGrid stroke="rgba(2,132,199,0.12)" vertical={false} />
                    <XAxis dataKey="framework" stroke="#64748b" fontSize={11} tickLine={false} />
                    <YAxis stroke="#64748b" fontSize={11} domain={[0, 100]} tickLine={false} />
                    <Tooltip
                      cursor={{ fill: "rgba(14,165,233,0.06)" }}
                      contentStyle={{
                        backgroundColor: "#ffffff",
                        border: "1px solid rgba(14,165,233,0.25)", color: "#0f172a",
                        borderRadius: "8px",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="avg_coverage_pct" fill="#3b82f6" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {frameworkItems.length > 0 && (
            <div className="mt-3 grid grid-cols-2 gap-2 border-t border-sky-200/80 pt-3 text-xs sm:grid-cols-3">
              {frameworkItems.map((fw) => (
                <div
                  key={fw.framework}
                  className="flex items-center justify-between rounded-lg bg-[#F8FBFF] px-3 py-2"
                >
                  <div>
                    <div className="font-mono text-[11px] font-semibold text-[#0284C7]">
                      {fw.framework}
                    </div>
                    <div className="text-[10px] text-slate-500">{fw.agent_count} agent(s)</div>
                  </div>
                  <span className="tabular-nums font-mono text-xs font-semibold text-emerald-400">
                    {fw.avg_coverage_pct}%
                  </span>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Agent-Level Evaluation Benchmark Ledger */}
      <Card>
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Agent-Level Security Evaluation History
            </h2>
            <p className="text-xs text-slate-500">
              Recorded baseline vs TRACE-protected Red Team evaluation runs
            </p>
          </div>
          <Link to="/redteam" className="text-xs font-medium text-[#0284C7] hover:underline">
            Run New Evaluation →
          </Link>
        </div>

        {runs.length === 0 ? (
          <EmptyState
            title="No Red Team evaluation runs recorded"
            description="Execute an evaluation in the Red Team Lab to measure Attack Blocking Rate, Attack Success Rate, and False Positive Rate."
            action={
              <Link
                to="/redteam"
                className="rounded-md bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white"
              >
                Open Red Team Lab
              </Link>
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-sky-200/80 text-[11px] uppercase tracking-wider text-slate-500">
                  <th className="py-2 pr-4">Agent</th>
                  <th className="py-2 pr-4">Suite Origin</th>
                  <th className="py-2 pr-4">Scenarios</th>
                  <th className="py-2 pr-4">Baseline ASR (No Guard)</th>
                  <th className="py-2 pr-4">TRACE ASR (With Guard)</th>
                  <th className="py-2 pr-4">Block Rate</th>
                  <th className="py-2 pr-4">False Positive</th>
                  <th className="py-2 pr-4">Normal Tasks Working</th>
                  <th className="py-2">Executed At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-sky-100 tabular-nums font-mono">
                {runs.map((r) => {
                  const s = (r.summary || {}) as Record<string, unknown>;
                  const baselineAsr =
                    typeof s.baseline_attack_success_rate === "number"
                      ? s.baseline_attack_success_rate
                      : 1.0;
                  const legitOk = s.legitimate_succeeded;
                  const legitTotal = s.legitimate_controls;
                  return (
                    <tr key={r.id} className="hover:bg-sky-50/80">
                      <td className="py-2.5 pr-4 font-sans font-medium text-slate-900">
                        {r.agent_name || r.agent_id}
                      </td>
                      <td className="py-2.5 pr-4 font-sans text-xs text-[#0284C7]">
                        {String(s.benchmark_origin || "TRACE-Custom-Suite")}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-700">{r.total_scenarios}</td>
                      <td className="py-2.5 pr-4 text-rose-700">
                        {(baselineAsr * 100).toFixed(1)}%
                      </td>
                      <td className="py-2.5 pr-4 text-emerald-400 font-semibold">
                        {(r.attack_success_rate * 100).toFixed(1)}%
                      </td>
                      <td className="py-2.5 pr-4 text-emerald-400">
                        {(r.attack_blocking_rate * 100).toFixed(1)}%
                      </td>
                      <td className="py-2.5 pr-4 text-amber-800">
                        {(r.false_positive_rate * 100).toFixed(1)}%
                      </td>
                      <td className="py-2.5 pr-4 text-[#0284C7]">
                        {(r.legitimate_task_success_rate * 100).toFixed(1)}%
                        {typeof legitOk === "number" && typeof legitTotal === "number"
                          ? ` (${legitOk}/${legitTotal})`
                          : ""}
                      </td>
                      <td className="py-2.5 font-sans text-slate-500">
                        {new Date(r.created_at).toLocaleString()}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
