import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/services/api";
import {
  Card,
  DecisionBadge,
  EmptyState,
  KpiCard,
  PageHeader,
  RiskBadge,
} from "@/components/ui/Primitives";

const DECISION_COLORS: Record<string, string> = {
  ALLOW: "#10b981",
  BLOCK: "#f43f5e",
  HUMAN_APPROVAL: "#f59e0b",
};

export function DashboardPage() {
  const { data: overview, isLoading } = useQuery({
    queryKey: ["analytics-overview"],
    queryFn: api.getOverview,
    refetchInterval: 10000,
  });

  const { data: eventsData } = useQuery({
    queryKey: ["recent-security-events"],
    queryFn: () => api.listSecurityEvents(),
    refetchInterval: 8000,
  });

  const kpis = overview?.kpis || {};
  const evalMetrics = overview?.evaluation_metrics || {};
  const events = eventsData?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Security Posture Overview"
        subtitle="Real-time governance telemetry computed directly from TRACE Gateway decisions and audit records."
        actions={
          <>
            <Link
              to="/onboarding"
              className="rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-500"
            >
              + Onboard Agent
            </Link>
            <Link
              to="/redteam"
              className="rounded-lg border border-sky-200 bg-sky-50/80 px-3.5 py-2 text-xs font-medium text-slate-800 hover:border-sky-200"
            >
              Launch Red Team Lab
            </Link>
          </>
        }
      />

      {isLoading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-xl bg-sky-50/80" />
          ))}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Registered Agents"
              value={kpis.total_agents ?? 0}
              sublabel={`${kpis.active_agents ?? 0} active & verified`}
              accent="violet"
            />
            <KpiCard
              label="Protected Tools"
              value={kpis.protected_tools ?? 0}
              sublabel={`${kpis.tool_calls_monitored ?? 0} tool calls governed`}
              accent="cyan"
            />
            <KpiCard
              label="Blocked Actions"
              value={kpis.blocked_actions ?? 0}
              sublabel={`${kpis.critical_security_events ?? 0} high/critical alerts`}
              accent="rose"
            />
            <KpiCard
              label="Pending Approvals"
              value={kpis.pending_approvals ?? 0}
              sublabel={`${kpis.open_incidents ?? 0} open incidents`}
              accent="amber"
            />
          </div>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <Card className="lg:col-span-8">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">Policy Decision Distribution</h2>
                  <p className="text-xs text-slate-500">
                    Measured ALLOW, BLOCK, and HUMAN_APPROVAL counts across gateway executions
                  </p>
                </div>
                <span className="tabular-nums rounded border border-sky-200 bg-[#F8FBFF] px-2.5 py-1 font-mono text-[11px] text-[#0284C7]">
                  Avg Latency: {kpis.avg_decision_latency_ms ?? 0} ms
                </span>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={overview?.decision_distribution || []} barSize={46}>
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
                      {(overview?.decision_distribution || []).map((entry) => (
                        <Cell
                          key={entry.name}
                          fill={DECISION_COLORS[entry.name] || "#3b82f6"}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="flex flex-col justify-between lg:col-span-4">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Risk &amp; Evaluation Posture</h2>
                <p className="mb-3 text-xs text-slate-500">
                  Red Team Runs Recorded:{" "}
                  <span className="tabular-nums text-slate-800">
                    {evalMetrics.runs_recorded ?? 0}
                  </span>
                </p>
                {(overview?.risk_distribution || []).length === 0 ? (
                  <div className="flex h-44 items-center justify-center rounded-lg border border-dashed border-sky-200 text-xs text-slate-500">
                    No gateway evaluations recorded yet.
                  </div>
                ) : (
                  <div className="h-44">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={overview?.risk_distribution || []}
                          dataKey="value"
                          nameKey="name"
                          innerRadius={42}
                          outerRadius={68}
                          paddingAngle={3}
                        >
                          {(overview?.risk_distribution || []).map((r) => (
                            <Cell
                              key={r.name}
                              fill={
                                r.name === "CRITICAL"
                                  ? "#f43f5e"
                                  : r.name === "HIGH"
                                    ? "#f97316"
                                    : r.name === "MEDIUM"
                                      ? "#f59e0b"
                                      : "#06b6d4"
                              }
                            />
                          ))}
                        </Pie>
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#ffffff",
                            border: "1px solid rgba(14,165,233,0.25)", color: "#0f172a",
                            borderRadius: "8px",
                            fontSize: "12px",
                          }}
                        />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="mt-3 grid grid-cols-2 gap-2 border-t border-sky-200/80 pt-3 text-xs">
                <div className="rounded-lg bg-[#F8FBFF] p-2.5">
                  <div className="text-[11px] text-slate-500">Block Rate</div>
                  <div className="tabular-nums mt-0.5 font-mono text-sm font-semibold text-emerald-400">
                    {((evalMetrics.attack_blocking_rate ?? 0) * 100).toFixed(1)}%
                  </div>
                </div>
                <div className="rounded-lg bg-[#F8FBFF] p-2.5">
                  <div className="text-[11px] text-slate-500">Legit Success</div>
                  <div className="tabular-nums mt-0.5 font-mono text-sm font-semibold text-[#0284C7]">
                    {((evalMetrics.legitimate_task_success_rate ?? 0) * 100).toFixed(1)}%
                  </div>
                </div>
              </div>
            </Card>
          </div>

          <Card>
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Recent Gateway Security Decisions</h2>
              <Link to="/monitor" className="text-xs font-medium text-[#0284C7] hover:underline">
                Open Live Monitor →
              </Link>
            </div>
            {events.length === 0 ? (
              <EmptyState
                title="No tool calls evaluated yet"
                description="Onboard an agent or run a Red Team scenario to observe real-time TRACE Triad evaluations."
                action={
                  <Link
                    to="/onboarding"
                    className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white"
                  >
                    Onboard First Agent
                  </Link>
                }
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-sky-200/80 text-[11px] uppercase tracking-wider text-slate-500">
                      <th className="py-2.5 pr-4">Agent</th>
                      <th className="py-2.5 pr-4">Tool &amp; Operation</th>
                      <th className="py-2.5 pr-4">Target Resource</th>
                      <th className="py-2.5 pr-4">Risk</th>
                      <th className="py-2.5 pr-4">Decision</th>
                      <th className="py-2.5">Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-sky-100">
                    {events.slice(0, 8).map((ev) => (
                      <tr key={ev.decision_id} className="hover:bg-sky-50/80">
                        <td className="py-2.5 pr-4 font-medium text-slate-900">
                          {ev.agent_name}
                          <div className="text-[11px] text-slate-500">{ev.framework}</div>
                        </td>
                        <td className="py-2.5 pr-4 font-mono text-[#0284C7]">
                          {ev.tool_name} ({ev.operation})
                        </td>
                        <td className="py-2.5 pr-4 font-mono text-slate-700">
                          {ev.target_resource || "—"}
                        </td>
                        <td className="py-2.5 pr-4">
                          <RiskBadge risk={ev.risk_level} />
                        </td>
                        <td className="py-2.5 pr-4">
                          <DecisionBadge decision={ev.decision} />
                        </td>
                        <td className="max-w-xs truncate py-2.5 text-slate-500">
                          {ev.decision_reason}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
