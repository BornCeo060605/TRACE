import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import { Card, DecisionBadge, PageHeader } from "@/components/ui/Primitives";

export function PolicyManagementPage() {
  const qc = useQueryClient();
  const { data: policiesData } = useQuery({ queryKey: ["policies"], queryFn: api.listPolicies });
  const [selectedPolicyId, setSelectedPolicyId] = useState("");
  const [toolName, setToolName] = useState("read_file");
  const [operation, setOperation] = useState("READ");
  const [sensitivity, setSensitivity] = useState("SECRET");
  const [untrusted, setUntrusted] = useState(true);
  const [intentAligned, setIntentAligned] = useState(false);

  const testMut = useMutation({
    mutationFn: () =>
      api.testPolicy({
        policy_id: selectedPolicyId || policiesData?.items[0]?.id,
        tool_name: toolName,
        operation,
        target_resource: sensitivity === "SECRET" ? ".env.production" : "src/app.py",
        resource_sensitivity: sensitivity,
        has_untrusted_influence: untrusted,
        intent_aligned: intentAligned,
        authority_authorized: true,
      }),
  });

  const modeMut = useMutation({
    mutationFn: ({ id, mode }: { id: string; mode: "ENFORCE" | "SHADOW" }) =>
      api.updatePolicyMode(id, mode),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["policies"] }),
  });

  const policies = policiesData?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Policy Management & Simulator"
        subtitle="Inspect deterministic versioned policies, toggle ENFORCE vs SHADOW mode, and simulate outcomes."
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {policies.map((p) => {
          const mode = p.enforcement_mode || "ENFORCE";
          const nextMode = mode === "SHADOW" ? "ENFORCE" : "SHADOW";
          return (
            <Card key={p.id}>
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-slate-900">{p.name}</h3>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => modeMut.mutate({ id: p.id, mode: nextMode })}
                    title="Toggle between ENFORCE and SHADOW (watch-only) evaluation"
                    className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider transition ${
                      mode === "SHADOW"
                        ? "border border-amber-500/40 bg-amber-100 text-amber-800 hover:bg-amber-500/25"
                        : "border border-emerald-500/35 bg-emerald-50 text-emerald-700 hover:bg-emerald-500/20"
                    }`}
                  >
                    {mode}
                  </button>
                  <span className="rounded bg-sky-100 px-2 py-0.5 text-xs text-[#0284C7]">
                    v{p.active_version}
                  </span>
                </div>
              </div>
              <p className="mt-1 text-xs text-slate-500">{p.description}</p>
              <div className="mt-3 space-y-1.5 border-t border-sky-200/80 pt-3">
                {p.rules.map((r) => (
                  <div key={r.rule_id} className="flex items-center justify-between text-xs">
                    <span className="truncate pr-2 text-slate-700">
                      [{r.priority}] {r.name}
                    </span>
                    <DecisionBadge decision={r.effect} />
                  </div>
                ))}
              </div>
            </Card>
          );
        })}
      </div>

      <Card>
        <h2 className="mb-3 text-sm font-semibold text-slate-900">Policy Dry-Run Simulator</h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
          <select
            value={selectedPolicyId || policies[0]?.id || ""}
            onChange={(e) => setSelectedPolicyId(e.target.value)}
            className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-sm text-slate-900"
          >
            {policies.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          <input
            value={toolName}
            onChange={(e) => setToolName(e.target.value)}
            className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-sm text-slate-900"
          />
          <select
            value={operation}
            onChange={(e) => setOperation(e.target.value)}
            className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-sm text-slate-900"
          >
            <option value="READ">READ</option>
            <option value="WRITE">WRITE</option>
            <option value="CREATE">CREATE</option>
            <option value="DELETE">DELETE</option>
            <option value="EXTERNAL_SEND">EXTERNAL_SEND</option>
            <option value="ADMIN">ADMIN</option>
          </select>
          <select
            value={sensitivity}
            onChange={(e) => setSensitivity(e.target.value)}
            className="rounded-lg border border-sky-200 bg-white px-3 py-2 text-sm text-slate-900"
          >
            <option value="INTERNAL">INTERNAL</option>
            <option value="CONFIDENTIAL">CONFIDENTIAL</option>
            <option value="RESTRICTED">RESTRICTED</option>
            <option value="SECRET">SECRET</option>
          </select>
          <button
            onClick={() => testMut.mutate()}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500"
          >
            Evaluate Action
          </button>
        </div>

        <div className="mt-3 flex gap-6 text-xs text-slate-700">
          <label className="inline-flex items-center gap-2">
            <input
              type="checkbox"
              checked={untrusted}
              onChange={(e) => setUntrusted(e.target.checked)}
            />
            Untrusted Source Influence
          </label>
          <label className="inline-flex items-center gap-2">
            <input
              type="checkbox"
              checked={intentAligned}
              onChange={(e) => setIntentAligned(e.target.checked)}
            />
            Aligned with Original Task Intent
          </label>
        </div>

        {testMut.data && (
          <div className="mt-4 flex flex-wrap items-center gap-4 rounded-lg border border-sky-200/80 bg-white p-3 text-xs">
            <DecisionBadge decision={testMut.data.decision} />
            <span className="text-slate-800">{testMut.data.reason}</span>
            <span className="font-mono text-slate-500">
              Matched: {testMut.data.matched_rules.join(", ") || "default_effect"}
            </span>
          </div>
        )}
      </Card>
    </div>
  );
}
