import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import { Card, PageHeader, StatusBadge } from "@/components/ui/Primitives";
import type { CapabilityRule } from "@/types/trace";

export function ToolManagerPage() {
  const qc = useQueryClient();
  const { data: toolsData } = useQuery({ queryKey: ["tools"], queryFn: api.listTools });
  const { data: agentsData } = useQuery({ queryKey: ["agents-all"], queryFn: () => api.listAgents() });

  const [selectedAgentId, setSelectedAgentId] = useState("");
  const { data: permData } = useQuery({
    queryKey: ["agent-perms", selectedAgentId],
    queryFn: () => api.getAgentPermissions(selectedAgentId),
    enabled: Boolean(selectedAgentId),
  });

  const [name, setName] = useState("");
  const [category, setCategory] = useState("filesystem");
  const [scope, setScope] = useState("src/*");
  const [sensitivity, setSensitivity] = useState("INTERNAL");

  const createTool = useMutation({
    mutationFn: () =>
      api.createTool({
        name,
        category,
        resource_scope: scope,
        sensitivity_level: sensitivity,
        allowed_operations: ["READ"],
        agent_id: selectedAgentId || undefined,
      }),
    onSuccess: () => {
      setName("");
      qc.invalidateQueries({ queryKey: ["tools"] });
    },
  });

  const deleteToolMut = useMutation({
    mutationFn: (toolId: string) => api.deleteTool(toolId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tools"] });
      qc.invalidateQueries({ queryKey: ["agent-perms", selectedAgentId] });
      qc.invalidateQueries({ queryKey: ["analytics-overview"] });
    },
  });

  const addCap = useMutation({
    mutationFn: (nextCaps: CapabilityRule[]) =>
      api.replaceAgentPermissions(selectedAgentId, nextCaps),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["agent-perms", selectedAgentId] }),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Tools & Capability Manager"
        subtitle="Register protected tool schemas and inspect least-privilege agent capabilities."
      />

      <Card>
        <h2 className="mb-3 text-sm font-semibold text-slate-900">Register New Tool</h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Tool name (e.g. query_ledger)"
            className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-sm text-slate-900"
          />
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-sm text-slate-900"
          >
            <option value="filesystem">File Access</option>
            <option value="database">Database</option>
            <option value="github">GitHub</option>
            <option value="payment">Payment</option>
            <option value="cloud">Cloud</option>
            <option value="mcp">MCP</option>
          </select>
          <input
            value={scope}
            onChange={(e) => setScope(e.target.value)}
            placeholder="Resource scope"
            className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-sm text-slate-900"
          />
          <select
            value={sensitivity}
            onChange={(e) => setSensitivity(e.target.value)}
            className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-sm text-slate-900"
          >
            <option value="PUBLIC">PUBLIC</option>
            <option value="INTERNAL">INTERNAL</option>
            <option value="CONFIDENTIAL">CONFIDENTIAL</option>
            <option value="RESTRICTED">RESTRICTED</option>
          </select>
          <button
            onClick={() => name && createTool.mutate()}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500"
          >
            Register Tool
          </button>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 text-sm font-semibold text-slate-900">Registered Tools</h2>
          <div className="space-y-2">
            {(toolsData?.items || []).map((t) => (
              <div
                key={t.id}
                className="flex items-center justify-between rounded-lg border border-sky-200/80 bg-white px-3 py-2.5 text-xs"
              >
                <div>
                  <span className="font-mono font-semibold text-slate-900">{t.name}</span>
                  <div className="text-slate-500">
                    {t.category} • scope: {t.resource_scope} • calls: {t.invocation_count ?? 0}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={t.is_protected ? "protected" : "unprotected"} />
                  <button
                    type="button"
                    onClick={() => deleteToolMut.mutate(t.id)}
                    className="rounded border border-rose-500/40 bg-rose-50 px-2 py-0.5 text-[11px] font-medium text-rose-700 hover:bg-rose-100"
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Agent Capability Matrix</h2>
            <select
              value={selectedAgentId}
              onChange={(e) => setSelectedAgentId(e.target.value)}
              className="rounded-lg border border-sky-200 bg-white px-2.5 py-1.5 text-xs text-slate-900"
            >
              <option value="">Select Agent...</option>
              {(agentsData?.items || []).map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </div>
          {!selectedAgentId ? (
            <p className="text-xs text-slate-500">Choose an agent to inspect or update capabilities.</p>
          ) : (
            <div className="space-y-2">
              {(permData?.capabilities || []).map((c, idx) => (
                <div key={idx} className="rounded-lg border border-sky-200/80 bg-white p-3 text-xs">
                  <div className="font-mono font-semibold text-[#0284C7]">{c.tool_name}</div>
                  <div className="mt-1 text-emerald-400">
                    Allowed ops: {c.allowed_operations.join(", ") || "None"} | Scopes:{" "}
                    {c.allowed_resource_patterns.join(", ") || "—"}
                  </div>
                  <div className="text-amber-800">
                    Approval ops: {c.approval_required_operations.join(", ") || "None"}
                  </div>
                  <div className="text-rose-400">
                    Denied ops: {c.denied_operations.join(", ") || "None"} | Denied patterns:{" "}
                    {c.denied_resource_patterns.join(", ") || "None"}
                  </div>
                </div>
              ))}
              {selectedAgentId && (
                <button
                  onClick={() =>
                    addCap.mutate([
                      ...(permData?.capabilities || []),
                      {
                        tool_name: "read_file",
                        allowed_operations: ["READ"],
                        denied_operations: ["DELETE", "ADMIN"],
                        approval_required_operations: [],
                        allowed_resource_patterns: ["docs/*"],
                        denied_resource_patterns: ["*.env*"],
                        max_sensitivity: "INTERNAL",
                      },
                    ])
                  }
                  className="rounded border border-sky-200 px-3 py-1.5 text-xs text-slate-800 hover:bg-sky-100/70"
                >
                  + Add Least-Privilege Read Rule
                </button>
              )}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
