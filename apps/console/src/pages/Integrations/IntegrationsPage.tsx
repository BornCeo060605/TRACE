import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import { Card, PageHeader, StatusBadge } from "@/components/ui/Primitives";

export function IntegrationsPage() {
  const qc = useQueryClient();
  const { data: coverages } = useQuery({
    queryKey: ["adapter-coverages"],
    queryFn: api.getAdapterCoverages,
  });
  const { data: integrations } = useQuery({
    queryKey: ["integrations"],
    queryFn: api.listIntegrations,
  });

  const testMut = useMutation({
    mutationFn: (id: string) => api.testIntegration(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["integrations"] }),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Integration Center & Coverage Matrix"
        subtitle="Inspect framework adapters, MCP Security Proxy posture, and honest enforcement boundaries."
      />

      <Card>
        <h2 className="mb-3 text-sm font-semibold text-slate-900">Active Agent Integrations</h2>
        {(integrations?.items || []).length === 0 ? (
          <p className="text-xs text-slate-500">
            No integrations configured yet. Register an agent in the Onboarding Wizard.
          </p>
        ) : (
          <div className="space-y-2">
            {(integrations?.items || []).map((item) => (
              <div
                key={String(item.id)}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-sky-200/80 bg-white px-4 py-3 text-xs"
              >
                <div>
                  <span className="font-semibold text-slate-900">{String(item.agent_name)}</span>
                  <span className="ml-2 text-[#0284C7]">
                    {String(item.framework)} / {String(item.integration_method)}
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <StatusBadge status={String(item.status)} />
                  <button
                    onClick={() => testMut.mutate(String(item.id))}
                    className="rounded border border-sky-200 px-2.5 py-1 text-slate-800 hover:bg-sky-100/70"
                  >
                    Verify Connection
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {coverages?.mcp_proxy && (
        <Card>
          <h2 className="text-sm font-semibold text-[#0284C7]">
            {String(coverages.mcp_proxy.proxy_name)}
          </h2>
          <p className="mt-1 text-xs text-slate-700">
            {String(coverages.mcp_proxy.uncovered_operations_note)}
          </p>
          <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-slate-500">
            {((coverages.mcp_proxy.recommended_controls as string[]) || []).map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {(coverages?.adapters || []).map((cov) => (
          <Card key={String(cov.adapter_name)}>
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900">{String(cov.adapter_name)}</h3>
              <span className="rounded bg-sky-100 px-2 py-0.5 text-[11px] font-mono text-[#0284C7]">
                {String(cov.framework)}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Boundary: <span className="text-slate-800">{String(cov.enforcement_boundary)}</span>
            </p>
            <div className="mt-3 text-[11px]">
              <div className="font-semibold text-amber-800">Known Limitations:</div>
              <ul className="mt-1 list-disc space-y-0.5 pl-4 text-slate-500">
                {((cov.limitations as string[]) || []).map((l) => (
                  <li key={l}>{l}</li>
                ))}
              </ul>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
