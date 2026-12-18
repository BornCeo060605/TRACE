import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { KeyRound, RefreshCw, Trash2 } from "lucide-react";
import { api } from "@/services/api";
import { Card, EmptyState, PageHeader, StatusBadge } from "@/components/ui/Primitives";
import type { Agent } from "@/types/trace";

export function AgentRegistryPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [framework, setFramework] = useState("");
  const [environment, setEnvironment] = useState("");
  const [selectedAgentId, setSelectedAgentId] = useState<string | null>(null);
  const [newKeyBanner, setNewKeyBanner] = useState<string | null>(null);

  const { data } = useQuery({
    queryKey: ["agents", search, framework, environment],
    queryFn: () => api.listAgents({ search, framework, environment }),
  });

  const { data: detail } = useQuery({
    queryKey: ["agent-detail", selectedAgentId],
    queryFn: () => api.getAgent(selectedAgentId!),
    enabled: Boolean(selectedAgentId),
  });

  const toggleStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      api.updateAgent(id, { status }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["agents"] });
      qc.invalidateQueries({ queryKey: ["agent-detail", selectedAgentId] });
    },
  });

  const rotateKey = useMutation({
    mutationFn: (id: string) => api.rotateCredential(id, `rotated-${Date.now()}`),
    onSuccess: (res) => {
      setNewKeyBanner(res.api_key);
      qc.invalidateQueries({ queryKey: ["agent-detail", selectedAgentId] });
    },
  });

  const removeAgent = useMutation({
    mutationFn: (id: string) => api.deleteAgent(id),
    onSuccess: () => {
      setSelectedAgentId(null);
      qc.invalidateQueries({ queryKey: ["agents"] });
      qc.invalidateQueries({ queryKey: ["playground-catalog"] });
      qc.invalidateQueries({ queryKey: ["analytics-overview"] });
    },
  });

  const resetAll = useMutation({
    mutationFn: () => api.resetAgentsDemo(),
    onSuccess: () => {
      setSelectedAgentId(null);
      qc.invalidateQueries();
    },
  });

  const agents = data?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Agent Registry"
        subtitle="Inspect registered agents, framework adapters, credentials, and real TRACE security coverage."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {agents.length > 0 && (
              <button
                type="button"
                onClick={() => resetAll.mutate()}
                disabled={resetAll.isPending}
                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/35 bg-rose-500/10 px-3 py-2 text-xs font-semibold text-rose-200 hover:bg-rose-500/20 disabled:opacity-50"
              >
                <Trash2 className="h-3.5 w-3.5" />
                {resetAll.isPending ? "Clearing..." : "Clear Connected Agents"}
              </button>
            )}
            <Link
              to="/onboarding"
              className="rounded-lg bg-violet-600 px-4 py-2 text-sm font-semibold text-white hover:bg-violet-500"
            >
              + Onboard New Agent
            </Link>
          </div>
        }
      />

      <Card>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search agent name..."
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white focus:border-violet-500 focus:outline-none"
          />
          <select
            value={framework}
            onChange={(e) => setFramework(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
          >
            <option value="">All Frameworks</option>
            <option value="langgraph">LangGraph / LangChain</option>
            <option value="crewai">CrewAI</option>
            <option value="autogen">AutoGen</option>
            <option value="openai_agents">OpenAI Agents SDK</option>
            <option value="google_adk">Google ADK</option>
            <option value="mcp">MCP Agent</option>
            <option value="custom_python">Custom Python</option>
            <option value="rest">REST Agent</option>
          </select>
          <select
            value={environment}
            onChange={(e) => setEnvironment(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
          >
            <option value="">All Environments</option>
            <option value="development">Development</option>
            <option value="staging">Staging</option>
            <option value="production">Production</option>
          </select>
        </div>
      </Card>

      {agents.length === 0 ? (
        <EmptyState
          title="No agents registered"
          description="Register an existing LangGraph, CrewAI, AutoGen, OpenAI Agents, Google ADK, MCP, or REST agent to govern its tool calls."
          action={
            <Link
              to="/onboarding"
              className="rounded-lg bg-violet-600 px-4 py-2 text-xs font-semibold text-white"
            >
              Start Onboarding Wizard
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-2">
            {agents.map((ag: Agent) => (
              <div
                key={ag.id}
                onClick={() => setSelectedAgentId(ag.id)}
                className={`cursor-pointer rounded-xl border p-4 transition ${
                  selectedAgentId === ag.id
                    ? "border-violet-500 bg-violet-950/20"
                    : "border-slate-800 bg-[#0d1426] hover:border-slate-700"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold text-white">{ag.name}</h3>
                    <p className="text-xs text-slate-400">
                      {ag.framework} • {ag.integration_method} • Owner: {ag.owner}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                      {ag.environment}
                    </span>
                    <StatusBadge status={ag.status} />
                  </div>
                </div>
                <div className="mt-3 flex items-center justify-between text-xs text-slate-400">
                  <span>Security Coverage: {ag.security_coverage_pct}%</span>
                  <div className="flex items-center gap-3">
                    {ag.status === "onboarding" && (
                      <Link
                        to={`/onboarding?agentId=${ag.id}`}
                        className="font-medium text-violet-400 hover:underline"
                        onClick={(e) => e.stopPropagation()}
                      >
                        Resume Onboarding (Step {ag.onboarding_step}/8) →
                      </Link>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>

          <Card>
            {!detail ? (
              <p className="text-sm text-slate-400">Select an agent to inspect details, credentials, and connected tools.</p>
            ) : (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-semibold text-white">
                    {(detail.agent as Agent).name}
                  </h3>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => {
                        const ag = detail.agent as Agent;
                        toggleStatus.mutate({
                          id: ag.id,
                          status: ag.status === "active" ? "suspended" : "active",
                        });
                      }}
                      className="rounded border border-slate-700 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
                    >
                      {(detail.agent as Agent).status === "active" ? "Suspend" : "Activate"}
                    </button>
                    <button
                      onClick={() => removeAgent.mutate((detail.agent as Agent).id)}
                      disabled={removeAgent.isPending}
                      className="inline-flex items-center gap-1 rounded border border-rose-500/35 bg-rose-500/10 px-2.5 py-1 text-xs text-rose-200 hover:bg-rose-500/20 disabled:opacity-50"
                    >
                      <Trash2 className="h-3 w-3" />
                      Remove
                    </button>
                  </div>
                </div>
                <div className="text-xs text-slate-400">
                  Policy:{" "}
                  <span className="text-cyan-300">
                    {(detail.policy as { name: string } | null)?.name || "Unassigned"}
                  </span>
                  <br />
                  Capabilities: <span className="text-white">{String(detail.capability_count)}</span>
                </div>
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase text-slate-400">
                      Integration Credentials
                    </span>
                    <button
                      onClick={() => rotateKey.mutate((detail.agent as Agent).id)}
                      className="inline-flex items-center gap-1 text-xs text-violet-400 hover:underline"
                    >
                      <RefreshCw className="h-3 w-3" /> Rotate Key
                    </button>
                  </div>
                  {newKeyBanner && (
                    <div className="mb-2 rounded border border-amber-500/40 bg-amber-500/10 p-2 text-[11px] text-amber-200">
                      <KeyRound className="mb-1 inline h-3 w-3" /> Save once:{" "}
                      <code className="break-all font-mono">{newKeyBanner}</code>
                    </div>
                  )}
                  <div className="space-y-1.5">
                    {((detail.credentials as Array<Record<string, unknown>>) || []).map((c) => (
                      <div
                        key={String(c.id)}
                        className="flex items-center justify-between rounded border border-slate-800 bg-[#080d1a] px-2.5 py-1.5 text-xs"
                      >
                        <span className="font-mono text-slate-300">{String(c.key_prefix)}...</span>
                        <span className={c.revoked_at ? "text-rose-400" : "text-emerald-400"}>
                          {c.revoked_at ? "revoked" : "active"}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
                <div>
                  <span className="text-xs font-semibold uppercase text-slate-400">
                    Connected Tools
                  </span>
                  <div className="mt-1.5 space-y-1">
                    {((detail.tools as Array<Record<string, unknown>>) || []).map((t) => (
                      <div
                        key={String(t.id)}
                        className="flex items-center justify-between rounded border border-slate-800 bg-[#080d1a] px-2.5 py-1.5 text-xs"
                      >
                        <span className="font-mono text-white">{String(t.name)}</span>
                        <StatusBadge status={String(t.protection_status)} />
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
