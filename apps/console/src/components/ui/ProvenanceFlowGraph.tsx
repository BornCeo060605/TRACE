import React, { useMemo, useState } from "react";
import { ArrowRight, ShieldAlert, ShieldCheck, ZoomIn, ZoomOut } from "lucide-react";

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
  trusted: "border-cyan-500/45 bg-cyan-500/10 text-cyan-200",
  untrusted: "border-rose-500/50 bg-rose-500/10 text-rose-200",
  check: "border-violet-500/45 bg-violet-500/10 text-violet-200",
  allow: "border-emerald-500/45 bg-emerald-500/10 text-emerald-200",
  block: "border-rose-500/60 bg-rose-500/15 text-rose-200",
  approval: "border-amber-500/50 bg-amber-500/12 text-amber-200",
};

export function ProvenanceFlowGraph({
  taskId,
  sources,
  timeline,
}: {
  taskId: string;
  sources: Array<Record<string, unknown>>;
  timeline: Array<Record<string, unknown>>;
}) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);

  const nodes = useMemo<FlowNode[]>(() => {
    const built: FlowNode[] = [
      {
        id: "intent-anchor",
        stage: "1. Intent Anchor",
        title: `Task ${taskId.slice(0, 14)}`,
        subtitle: "Server-owned immutable scope",
        tone: "trusted",
        evidenceType: "observed_provenance",
        details: { task_id: taskId, source: "server_intent_anchor" },
      },
    ];

    sources.slice(0, 3).forEach((s, idx) => {
      const trusted = String(s.trust_level) === "TRUSTED";
      built.push({
        id: `src-${String(s.id || idx)}`,
        stage: idx === 0 ? "2. Provenance Source" : "2b. Retrieved Context",
        title: String(s.classification || "UNKNOWN"),
        subtitle: `${String(s.trust_level || "UNTRUSTED")} · ${String(s.origin_uri || "local")}`,
        tone: trusted ? "trusted" : "untrusted",
        evidenceType: "observed_provenance",
        details: s,
      });
    });

    const primaryStep = timeline[timeline.length - 1] || timeline[0];
    if (primaryStep) {
      const decision = String(primaryStep.decision || "BLOCK");
      const tone: FlowNode["tone"] =
        decision === "ALLOW" ? "allow" : decision === "HUMAN_APPROVAL" ? "approval" : "block";

      built.push({
        id: "trace-triad",
        stage: "3. TRACE Triad & Policy",
        title: `LangGraph Security Checks`,
        subtitle: `Source · Intent · Capability · Risk`,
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
        stage: "4. Gateway Decision",
        title: `${decision} — ${String(primaryStep.tool_name || "tool")}`,
        subtitle: String(primaryStep.reason || "Evaluated deterministically").slice(0, 56),
        tone,
        evidenceType: "observed_provenance",
        details: primaryStep,
      });
    }

    return built;
  }, [taskId, sources, timeline]);

  const activeNode = nodes.find((n) => n.id === selectedId) || nodes[nodes.length - 1];

  return (
    <div className="rounded-xl border border-white/[0.07] bg-[#060913] p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 text-violet-400" />
          <span className="text-xs font-semibold text-white">
            Source-to-Action Provenance Flow
          </span>
          <span className="rounded border border-cyan-500/30 bg-cyan-500/10 px-1.5 py-0.5 text-[10px] text-cyan-300">
            Observed Provenance
          </span>
          <span className="rounded border border-violet-500/30 bg-violet-500/10 px-1.5 py-0.5 text-[10px] text-violet-300">
            Inferred Risk Signals
          </span>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(0.85, Number((z - 0.1).toFixed(2))))}
            className="rounded border border-white/10 bg-white/[0.03] p-1 text-slate-300 hover:bg-white/[0.08]"
            title="Zoom out"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <span className="px-1.5 font-mono text-[11px] text-slate-400">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(1.15, Number((z + 0.1).toFixed(2))))}
            className="rounded border border-white/10 bg-white/[0.03] p-1 text-slate-300 hover:bg-white/[0.08]"
            title="Zoom in"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="overflow-x-auto pb-2">
        <div
          className="flex min-w-max items-center gap-2 transition-transform"
          style={{ transform: `scale(${zoom})`, transformOrigin: "left center" }}
        >
          {nodes.map((node, index) => (
            <React.Fragment key={node.id}>
              <button
                type="button"
                onClick={() => setSelectedId(node.id)}
                className={`w-52 shrink-0 rounded-lg border p-3 text-left transition ${
                  TONE_CLASSES[node.tone]
                } ${
                  activeNode?.id === node.id
                    ? "ring-2 ring-violet-400/70"
                    : "hover:brightness-110"
                }`}
              >
                <div className="flex items-center justify-between gap-1 text-[10px] font-semibold uppercase tracking-wider opacity-80">
                  <span>{node.stage}</span>
                  <span>{node.evidenceType === "observed_provenance" ? "OBS" : "INF"}</span>
                </div>
                <div className="mt-1 truncate text-xs font-semibold text-white">{node.title}</div>
                <div className="mt-0.5 line-clamp-2 text-[11px] opacity-85">{node.subtitle}</div>
              </button>
              {index < nodes.length - 1 && (
                <ArrowRight className="h-4 w-4 shrink-0 text-slate-500" />
              )}
            </React.Fragment>
          ))}
        </div>
      </div>

      {activeNode && (
        <div className="mt-3 rounded-lg border border-white/[0.06] bg-[#04060c] p-3 text-[11px]">
          <div className="mb-1 flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 font-semibold text-white">
              <ShieldCheck className="h-3.5 w-3.5 text-cyan-400" />
              Node Inspector: {activeNode.title}
            </span>
            <span className="font-mono text-[10px] text-slate-400">
              {activeNode.evidenceType === "observed_provenance"
                ? "OBSERVED RECORD"
                : "DETERMINISTIC + SEMANTIC ASSESSMENT"}
            </span>
          </div>
          <pre className="max-h-32 overflow-auto font-mono text-[11px] text-slate-300">
            {JSON.stringify(activeNode.details, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
