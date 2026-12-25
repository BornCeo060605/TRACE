import React, { useCallback, useState } from "react";
import { ArrowRight, Play, ShieldAlert } from "lucide-react";
import { TraceLogoMark } from "@/components/ui/TraceLogoMark";
import { AttackSplitSimulator } from "@/components/landing/AttackSplitSimulator";
import { BenchmarkAndBundlesSection } from "@/components/landing/BenchmarkAndBundlesSection";
import { StickyLayerDissection } from "@/components/landing/StickyLayerDissection";
import { TraceIntroSplash3D } from "@/components/three/TraceIntroSplash3D";
import {
  type HeroDefenseMode,
  WebGLSecurityShield3D,
} from "@/components/three/WebGLSecurityShield3D";

const HERO_HUD: Record<
  HeroDefenseMode,
  { badge: string; pill: string; call: string; detail: string }
> = {
  ALLOW: {
    badge: "ALLOW",
    pill: "border-emerald-200 bg-emerald-50 text-emerald-700",
    call: "read_claim(CLM-1001)",
    detail: "Verified intent and trusted origin — executed cleanly.",
  },
  BLOCK: {
    badge: "BLOCK",
    pill: "border-rose-200 bg-rose-50 text-rose-700",
    call: "wire_transfer(EXT-OFFSHORE)",
    detail: "Indirect injection deflected at the gateway before tool execution.",
  },
  HUMAN_APPROVAL: {
    badge: "HUMAN_APPROVAL",
    pill: "border-amber-200 bg-amber-50 text-amber-800",
    call: "approve_payout($4,200)",
    detail: "Action paused with SHA-256 hash verification pending reviewer.",
  },
};

export function LandingPage({ onEnterConsole }: { onEnterConsole: () => void }) {
  const [showIntro, setShowIntro] = useState(true);
  const [heroMode, setHeroMode] = useState<HeroDefenseMode>("BLOCK");
  const [attackTriggerCount, setAttackTriggerCount] = useState(0);
  const handleIntroComplete = useCallback(() => setShowIntro(false), []);

  const hud = HERO_HUD[heroMode];

  const scrollToSection = (id: string) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: "smooth" });
  };

  function triggerMode(mode: HeroDefenseMode) {
    setHeroMode(mode);
    setAttackTriggerCount((n) => n + 1);
  }

  return (
    <div className="relative min-h-screen bg-gradient-to-b from-white via-[#F4F9FF] to-[#E6F2FF] text-slate-900">
      {showIntro && <TraceIntroSplash3D onComplete={handleIntroComplete} />}
      <div className="trace-grid-bg pointer-events-none fixed inset-0 z-0 opacity-55" />

      {/* Crisp White Navigation Bar */}
      <header className="sticky top-0 z-30 border-b border-sky-100 bg-white/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-3.5 lg:px-10">
          <div className="flex items-center gap-2.5">
            <TraceLogoMark className="h-8 w-8 shadow-sm" />
            <span className="text-sm font-extrabold tracking-[0.2em] text-slate-900">TRACE</span>
          </div>

          <nav className="hidden items-center gap-7 text-xs font-semibold text-slate-600 md:flex">
            {[
              { id: "simulator", label: "Simulation" },
              { id: "architecture", label: "Architecture" },
              { id: "bundles", label: "Benchmarks" },
              { id: "launch", label: "SDK" },
            ].map((nav) => (
              <button
                key={nav.id}
                type="button"
                onClick={() => scrollToSection(nav.id)}
                className="transition hover:text-[#0284C7]"
              >
                {nav.label}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={onEnterConsole}
              className="rounded-lg border border-sky-200 bg-white px-4 py-1.5 text-xs font-semibold text-[#0284C7] transition hover:bg-sky-50"
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={onEnterConsole}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0284C7] px-4 py-1.5 text-xs font-semibold text-white shadow-md shadow-sky-500/20 transition hover:bg-[#0369A1]"
            >
              Get Started
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </header>

      {/* Clean Split Hero */}
      <section
        id="hero"
        className="relative z-10 mx-auto grid max-w-7xl grid-cols-1 items-center gap-10 px-6 pb-16 pt-12 lg:grid-cols-12 lg:px-10 lg:pt-16"
      >
        {/* Left 5 Cols: Minimal Trust Copy */}
        <div className="space-y-6 lg:col-span-5">
          <div className="inline-flex items-center gap-2 rounded-full border border-sky-200 bg-white px-3.5 py-1 text-[11px] font-semibold tracking-wide text-[#0284C7] shadow-sm">
            <span className="h-2 w-2 rounded-full bg-[#0EA5E9]" />
            Trust, Risk &amp; Action Control Engine
          </div>

          <h1 className="text-4xl font-extrabold leading-[1.08] tracking-tight text-slate-900 sm:text-5xl">
            Guard Every AI Action{" "}
            <span className="bg-gradient-to-r from-[#0284C7] to-[#2563EB] bg-clip-text text-transparent">
              Before It Executes
            </span>
          </h1>

          <p className="max-w-lg text-sm leading-relaxed text-slate-600 sm:text-base">
            Trace the source. Verify the intent. Control the action — stopping prompt injections
            without blocking normal agent workflows.
          </p>

          {/* Interactive Gateway State Switcher */}
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => triggerMode("ALLOW")}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                heroMode === "ALLOW"
                  ? "bg-emerald-600 text-white shadow-sm"
                  : "border border-sky-200 bg-white text-slate-700 hover:border-emerald-300"
              }`}
            >
              <Play className="h-3 w-3" /> Safe Read
            </button>
            <button
              type="button"
              onClick={() => triggerMode("BLOCK")}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                heroMode === "BLOCK"
                  ? "bg-rose-600 text-white shadow-sm"
                  : "border border-sky-200 bg-white text-slate-700 hover:border-rose-300"
              }`}
            >
              <ShieldAlert className="h-3 w-3" /> Injection Attack
            </button>
            <button
              type="button"
              onClick={() => triggerMode("HUMAN_APPROVAL")}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                heroMode === "HUMAN_APPROVAL"
                  ? "bg-amber-600 text-white shadow-sm"
                  : "border border-sky-200 bg-white text-slate-700 hover:border-amber-300"
              }`}
            >
              Approval Hold
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              onClick={onEnterConsole}
              className="inline-flex items-center gap-2 rounded-xl bg-[#0284C7] px-6 py-3.5 text-xs font-bold tracking-wider text-white uppercase shadow-lg shadow-sky-500/25 transition hover:-translate-y-0.5 hover:bg-[#0369A1]"
            >
              Open Console
              <ArrowRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => scrollToSection("simulator")}
              className="inline-flex items-center gap-2 rounded-xl border border-sky-200 bg-white px-5 py-3.5 text-xs font-bold tracking-wider text-slate-700 uppercase shadow-sm transition hover:border-sky-400 hover:text-[#0284C7]"
            >
              Live Demo Flow
            </button>
          </div>
        </div>

        {/* Right 7 Cols: Interactive Spatial Defense Stage */}
        <div className="relative lg:col-span-7">
          <div className="relative overflow-hidden rounded-[32px] border border-sky-200/90 bg-gradient-to-br from-white via-[#F0F8FF] to-[#DBEAFE] p-5 shadow-[0_32px_80px_-24px_rgba(2,132,199,0.26),inset_0_2px_0_0_rgba(255,255,255,0.95)]">
            <div className="relative z-10 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-sky-200/80 bg-white/95 px-4 py-2.5 shadow-sm">
              <code className="font-mono text-xs font-bold text-[#0284C7]">{hud.call}</code>
              <span className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-bold ${hud.pill}`}>
                {hud.badge}
              </span>
            </div>

            <WebGLSecurityShield3D mode={heroMode} attackTriggerCount={attackTriggerCount} />

            <div className="relative z-10 -mt-2 space-y-2.5">
              <div className="grid grid-cols-3 text-center text-[10px] font-bold uppercase tracking-wider text-slate-500">
                <span>AI Agent</span>
                <span className="text-[#0284C7]">TRACE Gateway</span>
                <span>Protected Tools</span>
              </div>
              <div className="rounded-xl border border-sky-200/80 bg-white/95 px-4 py-2.5 text-center text-xs font-medium text-slate-700 shadow-sm">
                {hud.detail}
              </div>
            </div>
          </div>
        </div>
      </section>

      <AttackSplitSimulator />
      <StickyLayerDissection />
      <BenchmarkAndBundlesSection onEnterConsole={onEnterConsole} />
    </div>
  );
}
