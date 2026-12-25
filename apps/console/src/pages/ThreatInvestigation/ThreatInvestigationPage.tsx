import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronUp, Download, ShieldAlert, ShieldCheck, X } from "lucide-react";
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
  // Null starts collapsed; tapping any incident card expands its live workbench smoothly
  const [expandedIncidentId, setExpandedIncidentId] = useState<string | null>(null);
  const [selectedAuditEvent, setSelectedAuditEvent] = useState<Record<string, unknown> | null>(
    null
  );
  const [showAuditSection, setShowAuditSection] = useState(false);
  const [exportStatus, setExportStatus] = useState<string | null>(null);

  async function handleExportBundle() {
    try {
      const bundle = await api.exportAuditBundle("json");
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `trace-audit-bundle-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      setExportStatus(
        `Signed bundle (${bundle.event_count} events, ${bundle.bundle_signature.slice(0, 22)}...)`
      );
    } catch (err) {
      setExportStatus(err instanceof Error ? err.message : "Export failed");
    }
  }

  const { data: incidentsData } = useQuery({
    queryKey: ["incidents"],
    queryFn: api.listIncidents,
  });

  const incidents = incidentsData?.items || [];

  const { data: detail, isFetching: loadingDetail } = useQuery({
    queryKey: ["incident-detail", expandedIncidentId],
    queryFn: () => api.investigateIncident(expandedIncidentId!),
    enabled: Boolean(expandedIncidentId),
  });

  const { data: auditVerify, refetch: reverifyAudit } = useQuery({
    queryKey: ["audit-verify"],
    queryFn: api.verifyAuditChain,
  });

  const { data: auditData } = useQuery({
    queryKey: ["audit-events"],
    queryFn: api.listAuditEvents,
  });

  const openCount = incidents.filter((i) => i.status === "open").length;
  const highCritCount = incidents.filter(
    (i) => i.severity === "HIGH" || i.severity === "CRITICAL"
  ).length;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Threat Investigation & Audit Lineage"
        subtitle="Tap any incident to expand its provenance lineage, security decisions, and execution timeline."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-lg border border-sky-200/80 bg-white px-2.5 py-1.5 text-xs text-slate-700">
              Open: <strong className="font-mono text-slate-900">{openCount}</strong> · High/Crit:{" "}
              <strong className="font-mono text-rose-700">{highCritCount}</strong>
            </span>
            <button
              type="button"
              onClick={handleExportBundle}
              className="inline-flex items-center gap-1.5 rounded-lg border border-blue-500/35 bg-sky-50 px-3 py-1.5 text-xs font-semibold text-[#0284C7] transition hover:bg-blue-500/20"
            >
              <Download className="h-3.5 w-3.5" />
              Export Signed Bundle
            </button>
            <button
              type="button"
              onClick={() => reverifyAudit()}
              className="inline-flex items-center gap-2 rounded-lg border border-emerald-500/35 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700 transition hover:bg-emerald-100"
            >
              <ShieldCheck className="h-4 w-4" />
              Audit Chain:{" "}
              {auditVerify
                ? auditVerify.valid
                  ? `VALID (${auditVerify.checked_events} events)`
                  : `BROKEN (${auditVerify.reason})`
                : "Checking..."}
            </button>
          </div>
        }
      />

      {exportStatus && (
        <div className="rounded-lg border border-blue-500/25 bg-sky-50 px-3 py-2 font-mono text-xs text-[#0369A1]">
          {exportStatus}
        </div>
      )}

      {incidents.length === 0 ? (
        <EmptyState
          title="No security incidents opened"
          description="High-risk blocks or untrusted prompt-injection attempts automatically create traceable incidents here."
        />
      ) : (
        <Card className="p-0 overflow-hidden">
          <div className="flex items-center justify-between border-b border-sky-200/80 px-4 py-2.5">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-rose-400" />
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                Security Incidents ({incidents.length})
              </span>
            </div>
            <span className="text-[11px] text-slate-500">Click an incident row to expand</span>
          </div>

          <div className="divide-y divide-sky-100">
            {incidents.map((inc) => {
              const isExpanded = expandedIncidentId === inc.id;
              return (
                <div key={inc.id} className="transition-colors">
                  {/* Compact clickable header row */}
                  <button
                    type="button"
                    onClick={() => setExpandedIncidentId(isExpanded ? null : inc.id)}
                    className={`flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition ${
                      isExpanded ? "bg-sky-50" : "hover:bg-sky-50/80"
                    }`}
                  >
                    <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2.5">
                      <RiskBadge risk={inc.severity} />
                      <StatusBadge status={inc.status} />
                      <span className="truncate text-xs font-semibold text-slate-900">{inc.title}</span>
                      <span className="truncate text-[11px] text-slate-500">
                        · {inc.agent_name} · {inc.category}
                      </span>
                    </div>
                    <div className="flex shrink-0 items-center gap-2 text-slate-500">
                      <span className="hidden font-mono text-[11px] text-slate-500 sm:inline">
                        {inc.task_id.slice(0, 14)}
                      </span>
                      {isExpanded ? (
                        <ChevronUp className="h-4 w-4 text-[#0284C7]" />
                      ) : (
                        <ChevronDown className="h-4 w-4" />
                      )}
                    </div>
                  </button>

                  {/* Dynamically expanded investigation drawer */}
                  {isExpanded && (
                    <div className="border-t border-sky-200/80 bg-white p-4 space-y-3">
                      {loadingDetail || !detail || detail.incident.id !== inc.id ? (
                        <p className="text-xs text-slate-500">
                          Loading provenance lineage and execution timeline...
                        </p>
                      ) : (
                        <>
                          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                            <div>
                              Task ID:{" "}
                              <span className="font-mono text-slate-800">
                                {detail.incident.task_id}
                              </span>
                              {" · "}Attack Source:{" "}
                              <span className="text-rose-700">{detail.incident.attack_source}</span>
                            </div>
                          </div>

                          <ProvenanceFlowGraph
                            taskId={detail.incident.task_id}
                            incidentDecisionId={detail.incident.decision_id}
                            sources={detail.provenance_sources}
                            timeline={detail.execution_timeline}
                          />

                          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                            <div className="rounded-lg border border-sky-200/80 bg-[#F8FBFF] p-3">
                              <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                                Provenance Sources ({detail.provenance_sources.length})
                              </h4>
                              <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1">
                                {detail.provenance_sources.map((s) => (
                                  <div
                                    key={String(s.id)}
                                    className="rounded border border-sky-200/80 bg-[#F8FBFF] p-2 text-xs"
                                  >
                                    <div className="flex items-center justify-between gap-2">
                                      <span className="truncate font-mono text-[11px] text-[#0284C7]">
                                        {String(s.classification)}
                                      </span>
                                      <span
                                        className={`shrink-0 font-mono text-[10px] font-semibold ${
                                          s.trust_level === "TRUSTED"
                                            ? "text-emerald-400"
                                            : "text-rose-400"
                                        }`}
                                      >
                                        {String(s.trust_level)}
                                      </span>
                                    </div>
                                    <p className="mt-1 line-clamp-2 text-[11px] text-slate-700">
                                      {String(s.content_preview)}
                                    </p>
                                  </div>
                                ))}
                              </div>
                            </div>

                            <div className="rounded-lg border border-sky-200/80 bg-[#F8FBFF] p-3">
                              <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                                Execution Timeline ({detail.execution_timeline.length})
                              </h4>
                              <div className="max-h-48 space-y-1.5 overflow-y-auto pr-1">
                                {detail.execution_timeline.map((step) => (
                                  <div
                                    key={String(step.decision_id)}
                                    className="rounded border border-sky-200/80 bg-[#F8FBFF] p-2 text-xs"
                                  >
                                    <div className="flex items-center justify-between gap-2">
                                      <span className="truncate font-mono text-[11px] font-medium text-slate-900">
                                        {String(step.tool_name)} ({String(step.operation)})
                                      </span>
                                      <DecisionBadge decision={String(step.decision)} />
                                    </div>
                                    <div className="mt-1 text-[11px] text-slate-500">
                                      {String(step.reason)}
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </div>
                          </div>
                        </>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </Card>
      )}

      {/* Collapsible Immutable Audit Ledger */}
      <Card className="p-0 overflow-hidden">
        <button
          type="button"
          onClick={() => setShowAuditSection((prev) => !prev)}
          className="flex w-full items-center justify-between px-4 py-3 text-left transition hover:bg-sky-50/80"
        >
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-800">
              Immutable Audit Ledger (Hash-Chained) — {(auditData?.items || []).length} events
            </h2>
            <p className="text-[11px] text-slate-500">
              {showAuditSection
                ? "Click any event row to inspect cryptographic hashes and payload"
                : "Click to expand tamper-evident audit events"}
            </p>
          </div>
          {showAuditSection ? (
            <ChevronUp className="h-4 w-4 text-slate-500" />
          ) : (
            <ChevronDown className="h-4 w-4 text-slate-500" />
          )}
        </button>

        {showAuditSection && (
          <div className="border-t border-sky-200/80 p-4">
            <div className="max-h-64 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-sky-200/80 text-[11px] uppercase tracking-wider text-slate-500">
                    <th className="py-2 pr-3">Event Type</th>
                    <th className="py-2 pr-3">Tool</th>
                    <th className="py-2 pr-3">Decision</th>
                    <th className="py-2 pr-3">Prev Hash</th>
                    <th className="py-2">Event Hash</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-sky-100 font-mono">
                  {(auditData?.items || []).slice(0, 25).map((ev) => {
                    const isSelected = selectedAuditEvent?.id === ev.id;
                    return (
                      <tr
                        key={String(ev.id)}
                        onClick={() => setSelectedAuditEvent(isSelected ? null : ev)}
                        className={`cursor-pointer transition ${
                          isSelected ? "bg-sky-100" : "hover:bg-sky-50/80"
                        }`}
                      >
                        <td className="py-2 pr-3 text-[#0284C7]">{String(ev.event_type)}</td>
                        <td className="py-2 pr-3 text-slate-900">{String(ev.tool_name || "—")}</td>
                        <td className="py-2 pr-3">
                          {ev.decision ? <DecisionBadge decision={String(ev.decision)} /> : "—"}
                        </td>
                        <td className="py-2 pr-3 text-slate-500">
                          {String(ev.prev_hash).slice(0, 12)}...
                        </td>
                        <td className="py-2 text-emerald-400">
                          {String(ev.event_hash).slice(0, 12)}...
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {selectedAuditEvent && (
              <div className="mt-3 rounded-xl border border-sky-200/80 bg-[#F8FBFF] p-3 text-xs">
                <div className="mb-2 flex items-center justify-between">
                  <span className="font-semibold text-slate-900">
                    Audit Event — {String(selectedAuditEvent.event_type)}
                  </span>
                  <button
                    type="button"
                    onClick={() => setSelectedAuditEvent(null)}
                    className="rounded p-0.5 text-slate-500 hover:bg-sky-100 hover:text-slate-900"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <div className="grid grid-cols-1 gap-1 font-mono text-[11px] text-slate-700 md:grid-cols-2">
                  <div>Event ID: {String(selectedAuditEvent.id)}</div>
                  <div>Task ID: {String(selectedAuditEvent.task_id)}</div>
                  <div className="break-all text-slate-500 md:col-span-2">
                    prev_hash: {String(selectedAuditEvent.prev_hash)}
                  </div>
                  <div className="break-all text-emerald-400 md:col-span-2">
                    event_hash: {String(selectedAuditEvent.event_hash)}
                  </div>
                </div>
                <pre className="mt-2 overflow-x-auto rounded border border-sky-200/80 bg-[#F8FBFF] p-2.5 font-mono text-[11px] text-[#0369A1]">
                  {JSON.stringify(selectedAuditEvent.payload || {}, null, 2)}
                </pre>
              </div>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
