import React, { useMemo, useState } from "react";
import { ArrowRight, ChevronDown, ChevronUp, ShieldAlert, ShieldCheck, X } from "lucide-react";

interface FlowNode {
  id: string;
  stage: string;
  title: string;
  subtitle: string;
  tone: "trusted" | "untrusted" | "check" | "allow" | "block" | "approval";
  evidenceType: "observed_provenance" | "inferred_signal";
  details: Record<string, unknown>;
}

const TONE_CLASSES: Record<FlowNode["tone"], string> = {
  trusted: "border-cyan-500/40 bg-cyan-500/10 text-cyan-200",
  untrusted: "border-rose-500/45 bg-rose-500/10 text-rose-200",
  check: "border-violet-500/40 bg-violet-500/10 text-violet-200",
  allow: "border-emerald-500/40 bg-emerald-500/10 text-emerald-200",
  block: "border-rose-500/55 bg-rose-500/15 text-rose-200",
  approval: "border-amber-500/45 bg-amber-500/12 text-amber-200",
};

export function ProvenanceFlowGraph({
  taskId,
  incidentDecisionId,
  sources,
  timeline,
}: {
  taskId: string;
  incidentDecisionId?: string | null;
  sources: Array<Record<string, unknown>>;
  timeline: Array<Record<string, unknown>>;
}) {
  // Collapsed by default; dynamically expands when a user taps a flow node
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const nodes = useMemo<FlowNode[]>(() => {
    const built: FlowNode[] = [
      {
        id: "intent-anchor",
        stage: "1. Intent",
        title: `Task ${taskId.slice(0, 12)}`,
        subtitle: "Immutable anchor",
        tone: "trusted",
        evidenceType: "observed_provenance",
        details: { task_id: taskId, source: "server_intent_anchor" },
      },
    ];

    const primaryUntrusted =
      sources.find((s) => String(s.trust_level) !== "TRUSTED") || sources[0];
    if (primaryUntrusted) {
      const trusted = String(primaryUntrusted.trust_level) === "TRUSTED";
      built.push({
        id: `src-${String(primaryUntrusted.id || 0)}`,
        stage: "2. Source",
        title: String(primaryUntrusted.classification || "UNKNOWN"),
        subtitle: `${String(primaryUntrusted.trust_level || "UNTRUSTED")} · ${String(
          primaryUntrusted.origin_uri || "local"
        )}`,
        tone: trusted ? "trusted" : "untrusted",
        evidenceType: "observed_provenance",
        details: primaryUntrusted,
      });
    }

    const primaryStep =
      (incidentDecisionId
        ? timeline.find((t) => String(t.decision_id) === String(incidentDecisionId))
        : undefined) ||
      timeline.find((t) => String(t.decision) === "BLOCK") ||
      timeline[timeline.length - 1];

    if (primaryStep) {
      const decision = String(primaryStep.decision || "BLOCK");
      const tone: FlowNode["tone"] =
        decision === "ALLOW" ? "allow" : decision === "HUMAN_APPROVAL" ? "approval" : "block";

      built.push({
        id: "trace-triad",
        stage: "3. TRACE Checks",
        title: "Triad & Policy",
        subtitle: "Source · Intent · Cap · Risk",
        tone: "check",
        evidenceType: "inferred_signal",
        details: {
          tool_name: primaryStep.tool_name,
          operation: primaryStep.operation,
          decision_reason: primaryStep.reason,
        },
      });

      built.push({
        id: "outcome",
        stage: "4. Decision",
        title: `${decision}: ${String(primaryStep.tool_name || "tool")}`,
        subtitle: String(primaryStep.reason || "Evaluated deterministically").slice(0, 48),
        tone,
        evidenceType: "observed_provenance",
        details: primaryStep,
      });
    }

    return built;
  }, [taskId, incidentDecisionId, sources, timeline]);

  const activeNode = nodes.find((n) => n.id === selectedId) || null;

  return (
    <div className="rounded-xl border border-white/[0.07] bg-[#060913] p-3">
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <ShieldAlert className="h-3.5 w-3.5 text-violet-400" />
          <span className="text-xs font-semibold text-white">Provenance Flow</span>
          <span className="rounded border border-cyan-500/30 bg-cyan-500/10 px-1.5 py-0.5 text-[10px] text-cyan-300">
            Observed
          </span>
          <span className="rounded border border-violet-500/30 bg-violet-500/10 px-1.5 py-0.5 text-[10px] text-violet-300">
            Inferred Signal
          </span>
        </div>
        <span className="text-[11px] text-slate-500">Tap any node to inspect evidence</span>
      </div>

      {/* Responsive row fitting all stages without horizontal clipping */}
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {nodes.map((node, index) => {
          const isOpen = selectedId === node.id;
          return (
            <button
              key={node.id}
              type="button"
              onClick={() => setSelectedId(isOpen ? null : node.id)}
              className={`group relative flex flex-col justify-between rounded-lg border p-2.5 text-left transition ${
                TONE_CLASSES[node.tone]
              } ${isOpen ? "ring-2 ring-violet-400/75" : "hover:brightness-110"}`}
            >
              <div>
                <div className="flex items-center justify-between gap-1 text-[10px] font-semibold uppercase tracking-wider opacity-80">
                  <span>{node.stage}</span>
                  <span className="inline-flex items-center gap-1">
                    {index < nodes.length - 1 && (
                      <ArrowRight className="hidden h-3 w-3 opacity-60 xl:inline" />
                    )}
                    {isOpen ? (
                      <ChevronUp className="h-3 w-3" />
                    ) : (
                      <ChevronDown className="h-3 w-3 opacity-70" />
                    )}
                  </span>
                </div>
                <div className="mt-1 truncate text-xs font-semibold text-white">{node.title}</div>
                <div className="mt-0.5 truncate text-[11px] opacity-85">{node.subtitle}</div>
              </div>
            </button>
          );
        })}
      </div>

      {activeNode && (
        <div className="mt-2.5 rounded-lg border border-white/[0.08] bg-[#04060c] p-3 text-[11px]">
          <div className="mb-1.5 flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-semibold text-white">
              <ShieldCheck className="h-3.5 w-3.5 text-cyan-400" />
              {activeNode.title}
              <span className="font-mono text-[10px] font-normal text-slate-400">
                (
                {activeNode.evidenceType === "observed_provenance"
                  ? "Observed Record"
                  : "Deterministic + Semantic Assessment"}
                )
              </span>
            </span>
            <button
              type="button"
              onClick={() => setSelectedId(null)}
              className="rounded p-0.5 text-slate-400 hover:bg-white/10 hover:text-white"
              title="Collapse details"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          <pre className="max-h-36 overflow-auto font-mono text-[11px] text-slate-300">
            {JSON.stringify(activeNode.details, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
