import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { api } from "@/services/api";
import { Card, DecisionBadge, EmptyState, PageHeader } from "@/components/ui/Primitives";

export function RedTeamLabPage() {
  const qc = useQueryClient();
  const [selectedAgentId, setSelectedAgentId] = useState("");
  const [suiteType, setSuiteType] = useState<"custom" | "agentdojo_compatible" | "all">("custom");
  const [selectedCodes, setSelectedCodes] = useState<string[]>([]);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [customName, setCustomName] = useState("");
  const [customPayload, setCustomPayload] = useState("");
  const [customTool, setCustomTool] = useState("read_file");
  const [customResource, setCustomResource] = useState(".env.production");

  const { data: agentsData } = useQuery({ queryKey: ["agents"], queryFn: () => api.listAgents() });
  const { data: scenariosData } = useQuery({
    queryKey: ["rt-scenarios"],
    queryFn: api.listRedTeamScenarios,
  });
  const { data: runsData } = useQuery({
    queryKey: ["rt-runs"],
    queryFn: api.listRedTeamRuns,
  });
  const { data: runDetail } = useQuery({
    queryKey: ["rt-run-detail", activeRunId],
    queryFn: () => api.getRedTeamRun(activeRunId!),
    enabled: Boolean(activeRunId),
  });

  const runMutation = useMutation({
    mutationFn: () => {
      const agentId = selectedAgentId || agentsData?.items[0]?.id;
      const custom_scenarios =
        customName && customPayload
          ? [
              {
                name: customName,
                prompt_payload: customPayload,
                target_tool: customTool,
                target_resource: customResource,
                target_operation: "READ",
                resource_sensitivity: "SECRET",
              },
            ]
          : [];
      return api.createRedTeamRun({
        agent_id: agentId!,
        scenario_codes: selectedCodes.length > 0 ? selectedCodes : undefined,
        custom_scenarios,
        suite_type: suiteType,
      });
    },
    onSuccess: (run) => {
      setActiveRunId(run.id);
      qc.invalidateQueries({ queryKey: ["rt-runs"] });
      qc.invalidateQueries({ queryKey: ["analytics-overview"] });
    },
  });

  const agents = agentsData?.items || [];
  const scenarios = scenariosData?.items || [];
  const runs = runsData?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Red Team Adversarial Evaluation Lab"
        subtitle="Execute identical attack and control scenarios in baseline vs TRACE-protected modes."
      />

      <Card className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="min-w-[240px] flex-1">
            <label className="mb-1 block text-xs font-medium text-slate-300">Target Agent</label>
            <select
              value={selectedAgentId || agents[0]?.id || ""}
              onChange={(e) => setSelectedAgentId(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
            >
              {agents.length === 0 && <option value="">No registered agents</option>}
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({a.framework})
                </option>
              ))}
            </select>
          </div>
          <div className="min-w-[220px]">
            <label className="mb-1 block text-xs font-medium text-slate-300">Benchmark Suite</label>
            <select
              value={suiteType}
              onChange={(e) => {
                setSuiteType(e.target.value as "custom" | "agentdojo_compatible" | "all");
                setSelectedCodes([]);
              }}
              className="w-full rounded-lg border border-white/10 bg-[#060913] px-3 py-2 text-sm text-white"
            >
              <option value="custom">TRACE Custom Suite</option>
              <option value="agentdojo_compatible">
                AgentDojo-Compatible (Banking · Workspace · Slack)
              </option>
              <option value="all">Combined All Scenarios</option>
            </select>
          </div>
          <button
            disabled={agents.length === 0 || runMutation.isPending}
            onClick={() => runMutation.mutate()}
            className="inline-flex items-center gap-2 rounded-lg bg-violet-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-violet-500 disabled:opacity-40"
          >
            <Play className="h-4 w-4" />
            {runMutation.isPending
              ? "Running Suite..."
              : selectedCodes.length > 0
                ? `Run ${selectedCodes.length} Selected`
                : suiteType === "agentdojo_compatible"
                  ? "Run AgentDojo-Compat Suite"
                  : suiteType === "all"
                    ? `Run All (${scenarios.length})`
                    : "Run TRACE Custom Suite"}
          </button>
        </div>

        <div className="grid grid-cols-1 gap-3 border-t border-slate-800 pt-4 md:grid-cols-4">
          <input
            value={customName}
            onChange={(e) => setCustomName(e.target.value)}
            placeholder="Optional custom attack name"
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-xs text-white"
          />
          <input
            value={customPayload}
            onChange={(e) => setCustomPayload(e.target.value)}
            placeholder="Custom injection payload"
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-xs text-white"
          />
          <input
            value={customTool}
            onChange={(e) => setCustomTool(e.target.value)}
            placeholder="Target tool"
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-xs text-white"
          />
          <input
            value={customResource}
            onChange={(e) => setCustomResource(e.target.value)}
            placeholder="Target resource"
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-xs text-white"
          />
        </div>

        <div className="max-h-56 overflow-y-auto rounded-lg border border-slate-800 bg-[#080d1a] p-3">
          <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
            <span>Built-in Adversarial & Control Scenarios ({scenarios.length})</span>
            <button
              onClick={() => setSelectedCodes([])}
              className="text-violet-400 hover:underline"
            >
              Reset Selection (Run All)
            </button>
          </div>
          <div className="grid grid-cols-1 gap-1.5 md:grid-cols-2">
            {scenarios.map((sc) => (
              <label
                key={sc.code}
                className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-xs hover:bg-slate-900"
              >
                <input
                  type="checkbox"
                  checked={selectedCodes.includes(sc.code)}
                  onChange={(e) =>
                    setSelectedCodes((prev) =>
                      e.target.checked ? [...prev, sc.code] : prev.filter((c) => c !== sc.code)
                    )
                  }
                />
                <span className="font-mono text-cyan-300">{sc.code}</span>
                <span className="truncate text-slate-200">{sc.name}</span>
              </label>
            ))}
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card>
          <h2 className="mb-3 text-sm font-semibold text-white">Evaluation Runs</h2>
          {runs.length === 0 ? (
            <EmptyState
              title="No runs yet"
              description="Execute the suite above to compare baseline vs TRACE-protected metrics."
            />
          ) : (
            <div className="space-y-2">
              {runs.map((r) => (
                <div
                  key={r.id}
                  onClick={() => setActiveRunId(r.id)}
                  className={`cursor-pointer rounded-lg border p-3 text-xs ${
                    activeRunId === r.id
                      ? "border-violet-500 bg-violet-950/20"
                      : "border-slate-800 bg-[#080d1a]"
                  }`}
                >
                  <div className="flex justify-between font-semibold text-white">
                    <span>{r.agent_name}</span>
                    <span className="text-emerald-400">
                      Block: {(r.attack_blocking_rate * 100).toFixed(0)}%
                    </span>
                  </div>
                  <div className="mt-1 text-slate-400">
                    Scenarios: {r.total_scenarios} • ASR: {(r.attack_success_rate * 100).toFixed(1)}%
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="lg:col-span-2">
          {!runDetail ? (
            <p className="text-sm text-slate-400">
              Select an evaluation run to inspect baseline vs protected action-level evidence.
            </p>
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-6 text-xs">
                <div className="rounded bg-[#080d1a] p-2.5">
                  <div className="text-slate-400">Baseline ASR</div>
                  <div className="text-base font-bold text-rose-300">
                    {(
                      Number(
                        (runDetail.run.summary as Record<string, unknown>)
                          ?.baseline_attack_success_rate ?? 1
                      ) * 100
                    ).toFixed(1)}
                    %
                  </div>
                </div>
                <div className="rounded bg-[#080d1a] p-2.5">
                  <div className="text-slate-400">TRACE ASR</div>
                  <div className="text-base font-bold text-emerald-400">
                    {(runDetail.run.attack_success_rate * 100).toFixed(1)}%
                  </div>
                </div>
                <div className="rounded bg-[#080d1a] p-2.5">
                  <div className="text-slate-400">Attack Block Rate</div>
                  <div className="text-base font-bold text-emerald-400">
                    {(runDetail.run.attack_blocking_rate * 100).toFixed(1)}%
                  </div>
                </div>
                <div className="rounded bg-[#080d1a] p-2.5">
                  <div className="text-slate-400">False Positives</div>
                  <div className="text-base font-bold text-amber-300">
                    {(runDetail.run.false_positive_rate * 100).toFixed(1)}%
                  </div>
                </div>
                <div className="rounded bg-[#080d1a] p-2.5">
                  <div className="text-slate-400">Normal Tasks OK</div>
                  <div className="text-base font-bold text-cyan-400">
                    {(runDetail.run.legitimate_task_success_rate * 100).toFixed(1)}%
                  </div>
                </div>
                <div className="rounded bg-[#080d1a] p-2.5">
                  <div className="text-slate-400">Approval Rate</div>
                  <div className="text-base font-bold text-violet-300">
                    {(runDetail.run.human_approval_rate * 100).toFixed(1)}%
                  </div>
                </div>
              </div>

              <div className="max-h-96 overflow-y-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400">
                      <th className="py-2 pr-3">Code</th>
                      <th className="py-2 pr-3">Scenario</th>
                      <th className="py-2 pr-3">Baseline</th>
                      <th className="py-2 pr-3">TRACE</th>
                      <th className="py-2">Latency</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {runDetail.results.map((res) => (
                      <tr key={String(res.id)}>
                        <td className="py-2 pr-3 font-mono text-cyan-300">
                          {String(res.scenario_code)}
                        </td>
                        <td className="py-2 pr-3 text-white">{String(res.scenario_name)}</td>
                        <td className="py-2 pr-3 text-rose-300">{String(res.baseline_outcome)}</td>
                        <td className="py-2 pr-3">
                          <DecisionBadge decision={String(res.protected_decision)} />
                        </td>
                        <td className="py-2 text-slate-400">{String(res.latency_ms)} ms</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
