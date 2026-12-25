import React, { useState } from "react";
import { Fingerprint, Lock, ShieldCheck, Target } from "lucide-react";

const DEFENSE_LAYERS = [
  {
    id: "provenance",
    title: "Source Provenance",
    badge: "TRUST LINEAGE",
    icon: Fingerprint,
    desc: "Tags user prompts TRUSTED while isolating attachments, emails, and RAG documents as UNTRUSTED.",
    telemetry: {
      source_class: "UNTRUSTED_UPLOADED_FILE",
      trust_level: "UNTRUSTED",
      taint_propagated: true,
    },
  },
  {
    id: "intent",
    title: "Intent Anchoring",
    badge: "SCOPE LOCK",
    icon: Target,
    desc: "Locks allowed operations and resource scopes at task start so hidden prompts cannot redirect goals.",
    telemetry: {
      authorized_ops: ["READ", "SEARCH"],
      proposed_op: "EXTERNAL_SEND",
      intent_aligned: false,
    },
  },
  {
    id: "dlp",
    title: "Capabilities & Outbound DLP",
    badge: "POLICY + DLP",
    icon: Lock,
    desc: "Enforces deterministic least-privilege rules and blocks outbound API keys, SSNs, and payment cards.",
    telemetry: {
      capability_authorized: false,
      dlp_findings: ["aws_access_key", "ssn"],
      vault_secrets_exposed: 0,
    },
  },
  {
    id: "audit",
    title: "Human Approval & Signed Audit",
    badge: "HASH CHAIN",
    icon: ShieldCheck,
    desc: "Holds sensitive writes with two-person review and seals every decision in a verifiable audit ledger.",
    telemetry: {
      action_hash: "sha256:4a92d0c7...8e3b",
      two_person_sod: "ENFORCED",
      audit_chain_valid: true,
    },
  },
];

export function StickyLayerDissection() {
  const [activeIndex, setActiveIndex] = useState(0);
  const activeLayer = DEFENSE_LAYERS[activeIndex];

  return (
    <section id="architecture" className="relative z-10 mx-auto max-w-6xl px-6 py-20 lg:px-10">
      <div className="mb-10 max-w-2xl">
        <span className="inline-block rounded-full border border-sky-200 bg-white px-3 py-1 font-mono text-[11px] font-semibold tracking-wider text-[#0284C7]">
          Architecture
        </span>
        <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-slate-900 sm:text-4xl">
          Four deterministic layers guarding every call
        </h2>
      </div>

      <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12">
        {/* Left 6 Cols: Minimal Step Selector */}
        <div className="space-y-3 lg:col-span-6">
          {DEFENSE_LAYERS.map((layer, idx) => {
            const Icon = layer.icon;
            const selected = idx === activeIndex;
            return (
              <button
                key={layer.id}
                type="button"
                onClick={() => setActiveIndex(idx)}
                onMouseEnter={() => setActiveIndex(idx)}
                className={`w-full rounded-2xl border p-5 text-left transition-all ${
                  selected
                    ? "border-[#0EA5E9] bg-white shadow-[0_14px_34px_-14px_rgba(2,132,199,0.28)]"
                    : "border-sky-200/80 bg-white/85 hover:border-sky-300 hover:bg-white"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <span
                      className={`flex h-8 w-8 items-center justify-center rounded-xl transition ${
                        selected ? "bg-[#0284C7] text-white" : "bg-sky-50 text-[#0284C7]"
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                    </span>
                    <h3 className="text-base font-bold text-slate-900">{layer.title}</h3>
                  </div>
                  <span className="rounded-full bg-sky-50 px-2.5 py-0.5 font-mono text-[10px] font-bold text-[#0369A1]">
                    {layer.badge}
                  </span>
                </div>
                <p className="mt-2.5 text-xs leading-relaxed text-slate-600">{layer.desc}</p>
              </button>
            );
          })}
        </div>

        {/* Right 6 Cols: Clean Elevated Stack Inspector (Zero Z-Plane Clipping) */}
        <div className="lg:sticky lg:top-24 lg:col-span-6">
          <div className="overflow-hidden rounded-3xl border border-sky-200 bg-gradient-to-br from-white via-[#F4FAFF] to-[#E0F2FE] p-6 shadow-[0_24px_60px_-20px_rgba(2,132,199,0.22)]">
            <div className="mb-4 flex items-center justify-between text-xs">
              <span className="font-mono text-[11px] font-bold uppercase tracking-wider text-[#0284C7]">
                {activeLayer.title}
              </span>
              <span className="rounded-full border border-sky-200 bg-white px-2.5 py-0.5 font-mono text-[10px] font-bold text-slate-700 shadow-sm">
                FAIL-CLOSED
              </span>
            </div>

            <div className="space-y-2.5">
              {DEFENSE_LAYERS.map((layer, idx) => {
                const isSelected = idx === activeIndex;
                return (
                  <button
                    key={layer.id}
                    type="button"
                    onClick={() => setActiveIndex(idx)}
                    className={`flex w-full items-center justify-between rounded-2xl border px-4 py-3 text-left transition-all duration-200 ${
                      isSelected
                        ? "translate-x-1.5 border-[#0284C7] bg-[#0284C7] text-white shadow-[0_14px_28px_-10px_rgba(2,132,199,0.5)]"
                        : "border-sky-200/80 bg-white/95 text-slate-700 hover:border-sky-300"
                    }`}
                  >
                    <span className="text-xs font-bold">{layer.title}</span>
                    <span
                      className={`font-mono text-[10px] font-semibold ${
                        isSelected ? "text-sky-100" : "text-[#0284C7]"
                      }`}
                    >
                      {layer.badge}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="mt-5 rounded-2xl border border-sky-200 bg-white p-4 shadow-sm">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Runtime Signal
              </div>
              <pre className="mt-2 overflow-x-auto font-mono text-[11px] leading-relaxed text-[#0369A1]">
                {JSON.stringify(activeLayer.telemetry, null, 2)}
              </pre>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
