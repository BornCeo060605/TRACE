import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { api } from "@/services/api";
import { ProvenanceFlowGraph } from "@/components/ui/ProvenanceFlowGraph";
import {
  Card,
  DecisionBadge,
  EmptyState,
  PageHeader,
  RiskBadge,
  StatusBadge,
} from "@/components/ui/Primitives";

export function ThreatInvestigationPage() {
  const [selectedIncidentId, setSelectedIncidentId] = useState<string | null>(null);
  const [selectedAuditEvent, setSelectedAuditEvent] = useState<Record<string, unknown> | null>(
    null
  );

  const { data: incidentsData } = useQuery({
    queryKey: ["incidents"],
    queryFn: api.listIncidents,
  });

  const incidents = incidentsData?.items || [];
  const activeIncidentId = selectedIncidentId || incidents[0]?.id || null;

  const { data: detail, isFetching: loadingDetail } = useQuery({
    queryKey: ["incident-detail", activeIncidentId],
    queryFn: () => api.investigateIncident(activeIncidentId!),
    enabled: Boolean(activeIncidentId),
  });

  const { data: auditVerify, refetch: reverifyAudit } = useQuery({
    queryKey: ["audit-verify"],
    queryFn: api.verifyAuditChain,
  });

  const { data: auditData } = useQuery({
    queryKey: ["audit-events"],
    queryFn: api.listAuditEvents,
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title="Threat Investigation & Audit Lineage"
        subtitle="Investigate blocked attacks, provenance source chains, execution timelines, and verify cryptographic audit integrity."
        actions={
          <button
            onClick={() => reverifyAudit()}
            className="inline-flex items-center gap-2 rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/15"
          >
            <ShieldCheck className="h-4 w-4" />
            Audit Chain:{" "}
            {auditVerify
              ? auditVerify.valid
                ? `VALID (${auditVerify.checked_events} events)`
                : `BROKEN (${auditVerify.reason})`
              : "Checking..."}
          </button>
        }
      />

      {incidents.length === 0 ? (
        <EmptyState
          title="No security incidents opened"
          description="High-risk blocks or untrusted prompt-injection attempts automatically create traceable incidents here."
        />
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Incident Queue (4 cols, matched height with bottom summary footer) */}
          <Card className="flex h-full flex-col p-4 lg:col-span-4">
            <div className="mb-3 flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-400">
                Incidents ({incidents.length})
              </span>
              <span className="text-[11px] text-slate-500">Select to inspect</span>
            </div>
            <div className="max-h-[380px] flex-1 space-y-2 overflow-y-auto pr-1">
              {incidents.map((inc) => (
                <div
                  key={inc.id}
                  onClick={() => setSelectedIncidentId(inc.id)}
                  className={`cursor-pointer rounded-lg border p-3 transition ${
                    activeIncidentId === inc.id
                      ? "border-violet-500/70 bg-violet-500/10"
                      : "border-white/[0.06] bg-[#070b14] hover:border-white/15"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <RiskBadge risk={inc.severity} />
                    <StatusBadge status={inc.status} />
                  </div>
                  <h3 className="mt-2 text-xs font-semibold leading-snug text-white">
                    {inc.title}
                  </h3>
                  <p className="mt-1 truncate text-[11px] text-slate-400">
                    {inc.agent_name} · {inc.category}
                  </p>
                </div>
              ))}
            </div>
            <div className="mt-3 grid grid-cols-2 gap-2 border-t border-white/[0.06] pt-3 text-[11px]">
              <div className="rounded-md bg-[#060913] px-2.5 py-1.5">
                <span className="text-slate-500">Open:</span>{" "}
                <span className="tabular-nums font-mono font-semibold text-white">
                  {incidents.filter((i) => i.status === "open").length}
                </span>
              </div>
              <div className="rounded-md bg-[#060913] px-2.5 py-1.5">
                <span className="text-slate-500">High/Crit:</span>{" "}
                <span className="tabular-nums font-mono font-semibold text-rose-300">
                  {incidents.filter((i) => i.severity === "HIGH" || i.severity === "CRITICAL").length}
                </span>
              </div>
            </div>
          </Card>

          {/* Investigation Workbench (8 cols, matched height) */}
          <Card className="flex h-full flex-col lg:col-span-8">
            {!detail ? (
              <p className="text-xs text-slate-400">
                {loadingDetail
                  ? "Loading provenance lineage and execution timeline..."
                  : "Select an incident to inspect provenance lineage and execution timeline."}
              </p>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-2 border-b border-white/[0.06] pb-3">
                  <div>
                    <h3 className="text-sm font-semibold text-white">{detail.incident.title}</h3>
                    <p className="mt-0.5 text-xs text-slate-400">
                      Task: <span className="font-mono text-slate-300">{detail.incident.task_id}</span>
                      {" · "}Source:{" "}
                      <span className="text-rose-300">{detail.incident.attack_source}</span>
                    </p>
                  </div>
                  <RiskBadge risk={detail.incident.severity} />
                </div>

                <ProvenanceFlowGraph
                  taskId={detail.incident.task_id}
                  sources={detail.provenance_sources}
                  timeline={detail.execution_timeline}
                />

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div>
                    <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      Provenance Sources ({detail.provenance_sources.length})
                    </h4>
                    <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                      {detail.provenance_sources.map((s) => (
                        <div
                          key={String(s.id)}
                          className="rounded-lg border border-white/[0.07] bg-[#060913] p-2.5 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="truncate font-mono text-[11px] text-cyan-300">
                              {String(s.classification)}
                            </span>
                            <span
                              className={`shrink-0 font-mono text-[10px] font-semibold ${
                                s.trust_level === "TRUSTED" ? "text-emerald-400" : "text-rose-400"
                              }`}
                            >
                              {String(s.trust_level)}
                            </span>
                          </div>
                          <p className="mt-1 line-clamp-3 text-[11px] text-slate-300">
                            {String(s.content_preview)}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div>
                    <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      Execution Timeline ({detail.execution_timeline.length})
                    </h4>
                    <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                      {detail.execution_timeline.map((step) => (
                        <div
                          key={String(step.decision_id)}
                          className="rounded-lg border border-white/[0.07] bg-[#060913] p-2.5 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="truncate font-mono text-[11px] font-medium text-white">
                              {String(step.tool_name)} ({String(step.operation)})
                            </span>
                            <DecisionBadge decision={String(step.decision)} />
                          </div>
                          <div className="mt-1 text-[11px] text-slate-400">
                            {String(step.reason)}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </Card>
        </div>
      )}

      <Card>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-white">
            Immutable Audit Ledger (Hash-Chained)
          </h2>
          <span className="text-xs text-slate-500">Click any event row to inspect payload &amp; hashes</span>
        </div>
        <div className="max-h-72 overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-white/[0.06] text-[11px] uppercase tracking-wider text-slate-500">
                <th className="py-2 pr-3">Event Type</th>
                <th className="py-2 pr-3">Tool</th>
                <th className="py-2 pr-3">Decision</th>
                <th className="py-2 pr-3">Prev Hash</th>
                <th className="py-2">Event Hash</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.04] font-mono">
              {(auditData?.items || []).slice(0, 25).map((ev) => {
                const isSelected = selectedAuditEvent?.id === ev.id;
                return (
                  <tr
                    key={String(ev.id)}
                    onClick={() => {
                      setSelectedAuditEvent(ev);
                      const matching = incidents.find(
                        (inc) =>
                          (ev.decision_id && inc.decision_id === String(ev.decision_id)) ||
                          (ev.task_id && inc.task_id === String(ev.task_id))
                      );
                      if (matching) {
                        setSelectedIncidentId(matching.id);
                      }
                    }}
                    className={`cursor-pointer transition ${
                      isSelected ? "bg-violet-500/15" : "hover:bg-white/[0.03]"
                    }`}
                  >
                    <td className="py-2 pr-3 text-cyan-300">{String(ev.event_type)}</td>
                    <td className="py-2 pr-3 text-white">{String(ev.tool_name || "—")}</td>
                    <td className="py-2 pr-3">
                      {ev.decision ? <DecisionBadge decision={String(ev.decision)} /> : "—"}
                    </td>
                    <td className="py-2 pr-3 text-slate-500">{String(ev.prev_hash).slice(0, 12)}...</td>
                    <td className="py-2 text-emerald-400">{String(ev.event_hash).slice(0, 12)}...</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {selectedAuditEvent && (
          <div className="mt-4 rounded-xl border border-white/[0.08] bg-[#060913] p-4 text-xs">
            <div className="mb-2 flex items-center justify-between">
              <span className="font-semibold text-white">
                Audit Event Detail — {String(selectedAuditEvent.event_type)}
              </span>
              <button
                type="button"
                onClick={() => setSelectedAuditEvent(null)}
                className="text-slate-400 hover:text-white"
              >
                Close
              </button>
            </div>
            <div className="grid grid-cols-1 gap-1.5 font-mono text-[11px] text-slate-300 md:grid-cols-2">
              <div>Event ID: {String(selectedAuditEvent.id)}</div>
              <div>Task ID: {String(selectedAuditEvent.task_id)}</div>
              <div>
                Policy: {String(selectedAuditEvent.policy_id || "—")} v
                {String(selectedAuditEvent.policy_version || "—")}
              </div>
              <div>Risk: {String(selectedAuditEvent.risk_level || "—")}</div>
              <div className="break-all text-slate-400 md:col-span-2">
                prev_hash: {String(selectedAuditEvent.prev_hash)}
              </div>
              <div className="break-all text-emerald-400 md:col-span-2">
                event_hash: {String(selectedAuditEvent.event_hash)}
              </div>
            </div>
            <pre className="mt-3 overflow-x-auto rounded border border-white/[0.06] bg-[#04060c] p-3 font-mono text-[11px] text-cyan-200">
              {JSON.stringify(selectedAuditEvent.payload || {}, null, 2)}
            </pre>
          </div>
        )}
      </Card>
    </div>
  );
}
