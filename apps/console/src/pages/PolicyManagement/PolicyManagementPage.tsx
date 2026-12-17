import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "@/services/api";
import { Card, DecisionBadge, PageHeader } from "@/components/ui/Primitives";

export function PolicyManagementPage() {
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

  const policies = policiesData?.items || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Policy Management & Simulator"
        subtitle="Inspect deterministic versioned policies and simulate policy outcomes against sample actions."
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {policies.map((p) => (
          <Card key={p.id}>
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">{p.name}</h3>
              <span className="rounded bg-violet-500/15 px-2 py-0.5 text-xs text-violet-300">
                v{p.active_version}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-400">{p.description}</p>
            <div className="mt-3 space-y-1.5 border-t border-slate-800 pt-3">
              {p.rules.map((r) => (
                <div key={r.rule_id} className="flex items-center justify-between text-xs">
                  <span className="truncate pr-2 text-slate-300">
                    [{r.priority}] {r.name}
                  </span>
                  <DecisionBadge decision={r.effect} />
                </div>
              ))}
            </div>
          </Card>
        ))}
      </div>

      <Card>
        <h2 className="mb-3 text-sm font-semibold text-white">Policy Dry-Run Simulator</h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
          <select
            value={selectedPolicyId || policies[0]?.id || ""}
            onChange={(e) => setSelectedPolicyId(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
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
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
          />
          <select
            value={operation}
            onChange={(e) => setOperation(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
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
            className="rounded-lg border border-slate-700 bg-[#080d1a] px-3 py-2 text-sm text-white"
          >
            <option value="INTERNAL">INTERNAL</option>
            <option value="CONFIDENTIAL">CONFIDENTIAL</option>
            <option value="RESTRICTED">RESTRICTED</option>
            <option value="SECRET">SECRET</option>
          </select>
          <button
            onClick={() => testMut.mutate()}
            className="rounded-lg bg-violet-600 px-4 py-2 text-sm font-semibold text-white hover:bg-violet-500"
          >
            Evaluate Action
          </button>
        </div>

        <div className="mt-3 flex gap-6 text-xs text-slate-300">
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
          <div className="mt-4 flex flex-wrap items-center gap-4 rounded-lg border border-slate-800 bg-[#080d1a] p-3 text-xs">
            <DecisionBadge decision={testMut.data.decision} />
            <span className="text-slate-200">{testMut.data.reason}</span>
            <span className="font-mono text-slate-400">
              Matched: {testMut.data.matched_rules.join(", ") || "default_effect"}
            </span>
          </div>
        )}
      </Card>
    </div>
  );
}
