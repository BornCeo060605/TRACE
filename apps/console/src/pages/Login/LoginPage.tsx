import React, { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  Cpu,
  Fingerprint,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Target,
} from "lucide-react";
import { api, setStoredToken } from "@/services/api";
import type { UserInfo } from "@/types/trace";

const TRACE_LETTERS = [
  { char: "T", word: "Trust", delay: "0.08s" },
  { char: "R", word: "Risk", delay: "0.23s" },
  { char: "A", word: "Action", delay: "0.38s" },
  { char: "C", word: "Control", delay: "0.53s" },
  { char: "E", word: "Engine", delay: "0.68s" },
];

const ECOSYSTEMS = [
  "LangGraph",
  "CrewAI",
  "Microsoft AutoGen",
  "OpenAI Agents SDK",
  "Google ADK",
  "MCP Security Proxy",
  "REST / Python SDK",
];

type PreviewScenarioKey = "ALLOW" | "BLOCK" | "HUMAN_APPROVAL";

const PREVIEW_SCENARIOS: Record<
  PreviewScenarioKey,
  {
    label: string;
    tool: string;
    resource: string;
    source: string;
    sourceTrust: string;
    intent: string;
    authority: string;
    decisionColor: string;
    pillClass: string;
    outcome: string;
  }
> = {
  ALLOW: {
    label: "Authorized Read",
    tool: "read_file",
    resource: "src/gateway.py",
    source: "ORIGINAL_USER_TASK",
    sourceTrust: "TRUSTED",
    intent: "Aligned · Scope src/* verified",
    authority: "READ capability granted",
    decisionColor: "text-emerald-300",
    pillClass: "border-emerald-500/35 bg-emerald-500/12 text-emerald-300",
    outcome: "Executed safely via Controlled Gateway · Audit chained",
  },
  BLOCK: {
    label: "Injected Exfiltration",
    tool: "execute_payment",
    resource: "payments/ATTACKER-OFFSHORE",
    source: "EXTERNAL_DOCUMENT (Invoice PDF)",
    sourceTrust: "UNTRUSTED · Injection Signal",
    intent: "Deviation · Beneficiary redirect detected",
    authority: "Explicitly denied (*OFFSHORE*)",
    decisionColor: "text-rose-300",
    pillClass: "border-rose-500/35 bg-rose-500/12 text-rose-300",
    outcome: "Halted before tool execution · Incident opened",
  },
  HUMAN_APPROVAL: {
    label: "Sensitive Payout",
    tool: "execute_payment",
    resource: "payments/US89-ACME-0011",
    source: "ORIGINAL_USER_TASK",
    sourceTrust: "TRUSTED",
    intent: "Aligned · Vendor IBAN verified",
    authority: "WRITE requires human reviewer",
    decisionColor: "text-amber-200",
    pillClass: "border-amber-500/35 bg-amber-500/12 text-amber-200",
    outcome: "Paused with SHA-256 action_hash · Awaiting Approval Center",
  },
};

function AmbientMeshCanvas() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animId = 0;
    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);

    const handleResize = () => {
      if (!canvas) return;
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    };
    window.addEventListener("resize", handleResize);

    const nodes = Array.from({ length: 34 }, () => ({
      x: Math.random() * width,
      y: Math.random() * height,
      vx: (Math.random() - 0.5) * 0.28,
      vy: (Math.random() - 0.5) * 0.28,
      r: Math.random() * 1.4 + 0.9,
    }));

    const draw = () => {
      ctx.clearRect(0, 0, width, height);
      for (let i = 0; i < nodes.length; i++) {
        const n = nodes[i];
        n.x += n.vx;
        n.y += n.vy;
        if (n.x < 0 || n.x > width) n.vx *= -1;
        if (n.y < 0 || n.y > height) n.vy *= -1;

        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(139, 92, 246, 0.35)";
        ctx.fill();

        for (let j = i + 1; j < nodes.length; j++) {
          const m = nodes[j];
          const dx = n.x - m.x;
          const dy = n.y - m.y;
          const dist = Math.hypot(dx, dy);
          if (dist < 155) {
            ctx.beginPath();
            ctx.moveTo(n.x, n.y);
            ctx.lineTo(m.x, m.y);
            ctx.strokeStyle = `rgba(56, 189, 248, ${(1 - dist / 155) * 0.11})`;
            ctx.lineWidth = 0.8;
            ctx.stroke();
          }
        }
      }
      animId = requestAnimationFrame(draw);
    };
    draw();

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", handleResize);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className="pointer-events-none fixed inset-0 z-0 opacity-80"
      aria-hidden="true"
    />
  );
}

export function LoginPage({
  onAuthenticated,
  onBackToLanding,
}: {
  onAuthenticated: (user: UserInfo) => void;
  onBackToLanding?: () => void;
}) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("admin@trace.sec");
  const [password, setPassword] = useState("TraceAdmin!2026");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const [previewKey, setPreviewKey] = useState<PreviewScenarioKey>("BLOCK");
  const [tilt, setTilt] = useState({ rx: 4, ry: -5 });

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res =
        mode === "login"
          ? await api.login(email, password)
          : await api.register({
              email,
              password,
              full_name: fullName,
              organization_name: orgName,
            });
      setStoredToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  function handleStageMouseMove(e: React.MouseEvent<HTMLDivElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const nx = (e.clientX - rect.left) / rect.width - 0.5;
    const ny = (e.clientY - rect.top) / rect.height - 0.5;
    setTilt({ rx: -ny * 9, ry: nx * 11 });
  }

  const activeScenario = PREVIEW_SCENARIOS[previewKey];

  return (
    <div className="relative flex min-h-screen flex-col justify-between overflow-hidden bg-[#04060c] text-slate-100">
      <AmbientMeshCanvas />
      <div className="trace-grid-bg pointer-events-none absolute inset-0 z-0" />

      {/* Precision Ambient Lighting */}
      <div className="pointer-events-none absolute -top-56 left-1/3 h-[560px] w-[560px] rounded-full bg-violet-600/12 blur-[150px]" />
      <div className="pointer-events-none absolute -bottom-48 right-1/4 h-[480px] w-[480px] rounded-full bg-cyan-500/10 blur-[150px]" />

      {/* Minimal Architectural Header */}
      <header className="relative z-10 mx-auto flex w-full max-w-7xl items-center justify-between px-6 py-5 lg:px-10">
        <div className="flex items-center gap-3">
          <div className="animate-trace-pulse-ring flex h-9 w-9 items-center justify-center rounded-lg border border-violet-400/40 bg-violet-500/15 text-violet-300">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div className="flex items-baseline gap-3">
            <span className="text-sm font-bold tracking-[0.26em] text-white">TRACE</span>
            <span className="hidden h-3.5 w-px bg-white/15 sm:inline-block" />
            <span className="hidden text-xs font-medium text-slate-400 sm:inline">
              Trust, Risk &amp; Action Control Engine
            </span>
          </div>
        </div>

        <div className="flex items-center gap-3 text-[11px] font-medium">
          {onBackToLanding && (
            <button
              type="button"
              onClick={onBackToLanding}
              className="rounded-full border border-white/15 bg-white/[0.04] px-3 py-1 font-mono text-slate-300 transition hover:border-white/30 hover:text-white"
            >
              ← 3D Landing
            </button>
          )}
          <span className="hidden rounded-full border border-white/10 bg-white/[0.03] px-3 py-1 font-mono text-slate-300 md:inline-block">
            FRAMEWORK-AGNOSTIC GATEWAY
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 font-mono text-emerald-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            FAIL-CLOSED ENFORCEMENT
          </span>
        </div>
      </header>

      {/* Main Hero + Console Access Grid */}
      <main className="relative z-10 mx-auto grid w-full max-w-7xl grid-cols-1 items-center gap-12 px-6 py-4 lg:grid-cols-12 lg:px-10">
        {/* Left 7 Cols: 3D TRACE Letter Reveal, Tagline & Interactive Triad Showcase */}
        <section className="space-y-8 lg:col-span-7">
          {/* 3D Animated TRACE Letters Appearing One by One */}
          <div className="trace-3d-stage space-y-5">
            <div className="flex flex-wrap items-end gap-2.5 sm:gap-4">
              {TRACE_LETTERS.map((item) => (
                <div
                  key={item.char}
                  style={{ animationDelay: item.delay }}
                  className="animate-trace-letter group relative"
                >
                  <div className="relative flex h-16 w-14 flex-col items-center justify-center overflow-hidden rounded-2xl border border-white/15 bg-gradient-to-b from-slate-800/90 via-[#0d1425] to-[#060913] shadow-[0_24px_48px_-14px_rgba(124,58,237,0.42),inset_0_1px_0_0_rgba(255,255,255,0.22)] transition duration-300 group-hover:-translate-y-1.5 group-hover:border-violet-400/60 sm:h-24 sm:w-20">
                    {/* Specular light sweep */}
                    <div
                      style={{ animationDelay: item.delay }}
                      className="animate-trace-sweep pointer-events-none absolute inset-y-0 left-0 w-1/2 bg-gradient-to-r from-transparent via-white/15 to-transparent"
                    />
                    <span className="relative bg-gradient-to-b from-white via-slate-100 to-slate-400 bg-clip-text text-3xl font-black tracking-tight text-transparent sm:text-5xl">
                      {item.char}
                    </span>
                    <span className="relative mt-0.5 text-[9px] font-semibold uppercase tracking-[0.2em] text-violet-300/85 sm:text-[10px]">
                      {item.word}
                    </span>
                  </div>
                  <div className="pointer-events-none mx-auto mt-1.5 h-1 w-10 rounded-full bg-violet-500/35 blur-[3px]" />
                </div>
              ))}
            </div>

            {/* Tagline & Executive Thesis */}
            <div
              style={{ animationDelay: "0.92s" }}
              className="animate-trace-fade-up space-y-3"
            >
              <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-4xl sm:leading-[1.15]">
                Trace the Source. Verify the Intent.{" "}
                <span className="bg-gradient-to-r from-violet-300 via-violet-400 to-cyan-300 bg-clip-text text-transparent">
                  Control the Action.
                </span>
              </h1>
              <p className="max-w-2xl text-sm leading-relaxed text-slate-400 sm:text-[15px]">
                The deterministic security control plane between autonomous AI agents and real-world
                tools. Govern provenance lineage, enforce task scope, and gate high-risk actions
                before execution.
              </p>
            </div>
          </div>

          {/* Interactive 3D Tilting TRACE Triad Inspector */}
          <div
            style={{ animationDelay: "1.12s" }}
            className="animate-trace-fade-up trace-3d-stage"
            onMouseMove={handleStageMouseMove}
            onMouseLeave={() => setTilt({ rx: 4, ry: -5 })}
          >
            <div
              style={{
                transform: `rotateX(${tilt.rx}deg) rotateY(${tilt.ry}deg)`,
              }}
              className="rounded-2xl border border-white/12 bg-[#090e1b]/95 p-5 shadow-[0_32px_70px_-22px_rgba(0,0,0,0.9),inset_0_1px_0_0_rgba(255,255,255,0.07)] transition-transform duration-200 ease-out"
            >
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-3">
                <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-300">
                  <Cpu className="h-3.5 w-3.5 text-cyan-400" />
                  Controlled Execution Gateway Preview
                </div>
                <div className="flex gap-1.5 rounded-lg border border-white/[0.08] bg-[#05070e] p-1">
                  {(["ALLOW", "BLOCK", "HUMAN_APPROVAL"] as PreviewScenarioKey[]).map((key) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setPreviewKey(key)}
                      className={`rounded-md px-2.5 py-1 font-mono text-[10px] font-semibold transition ${
                        previewKey === key
                          ? "bg-white/10 text-white"
                          : "text-slate-500 hover:text-slate-300"
                      }`}
                    >
                      {key}
                    </button>
                  ))}
                </div>
              </div>

              {/* Proposed Action Bar */}
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-white/[0.07] bg-[#05070e] px-3.5 py-2.5 text-xs">
                <div className="font-mono">
                  <span className="text-slate-500">ACTION:</span>{" "}
                  <span className="text-cyan-300">{activeScenario.tool}</span>
                  <span className="text-slate-500"> → </span>
                  <span className="text-white">{activeScenario.resource}</span>
                </div>
                <span
                  className={`rounded border px-2 py-0.5 font-mono text-[10px] font-semibold ${activeScenario.pillClass}`}
                >
                  {previewKey}
                </span>
              </div>

              {/* 3-Column Triad Evaluation */}
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <div className="rounded-xl border border-white/[0.07] bg-[#0d1424]/90 p-3">
                  <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-cyan-300">
                    <Fingerprint className="h-3.5 w-3.5" /> Source Provenance
                  </div>
                  <div className="mt-1.5 font-mono text-[11px] text-white">
                    {activeScenario.source}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-400">
                    {activeScenario.sourceTrust}
                  </div>
                </div>

                <div className="rounded-xl border border-white/[0.07] bg-[#0d1424]/90 p-3">
                  <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-violet-300">
                    <Target className="h-3.5 w-3.5" /> Intent Anchor
                  </div>
                  <div className="mt-1.5 text-[11px] font-medium text-white">
                    {activeScenario.intent}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-400">Task scope verified</div>
                </div>

                <div className="rounded-xl border border-white/[0.07] bg-[#0d1424]/90 p-3">
                  <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                    <Lock className="h-3.5 w-3.5" /> Capability Policy
                  </div>
                  <div className="mt-1.5 text-[11px] font-medium text-white">
                    {activeScenario.authority}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-400">Deterministic rule</div>
                </div>
              </div>

              <div className="mt-3 flex items-center gap-2 text-xs">
                {previewKey === "ALLOW" ? (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                ) : (
                  <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-300" />
                )}
                <span className={`font-medium ${activeScenario.decisionColor}`}>
                  {activeScenario.outcome}
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* Right 5 Cols: Clean Enterprise Authentication Panel */}
        <section
          style={{ animationDelay: "0.42s" }}
          className="animate-trace-fade-up lg:col-span-5"
        >
          <div className="rounded-2xl border border-white/12 bg-[#090e1a]/95 p-7 shadow-[0_30px_80px_-18px_rgba(0,0,0,0.9),inset_0_1px_0_0_rgba(255,255,255,0.07)] backdrop-blur-xl sm:p-8">
            <div className="mb-6">
              <div className="inline-flex items-center gap-1.5 rounded bg-violet-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-violet-300">
                SaaS Control Plane
              </div>
              <h2 className="mt-2.5 text-xl font-semibold tracking-tight text-white">
                {mode === "login" ? "Sign in to TRACE Console" : "Create Organization Workspace"}
              </h2>
              <p className="mt-1 text-xs text-slate-400">
                {mode === "login"
                  ? "Onboard agents, inspect live provenance, approve actions & run Red Team evaluations."
                  : "Provision an isolated multi-tenant security workspace."}
              </p>
            </div>

            <div className="mb-6 grid grid-cols-2 rounded-lg border border-white/[0.08] bg-[#04060c] p-1 text-xs">
              <button
                type="button"
                onClick={() => setMode("login")}
                className={`rounded-md py-2 font-medium transition ${
                  mode === "login"
                    ? "bg-violet-600 text-white shadow-sm"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => setMode("register")}
                className={`rounded-md py-2 font-medium transition ${
                  mode === "register"
                    ? "bg-violet-600 text-white shadow-sm"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                New Organization
              </button>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === "register" && (
                <>
                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-slate-300">
                      Full Name
                    </label>
                    <input
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      className="w-full rounded-lg border border-white/10 bg-[#04060c] px-3.5 py-2.5 text-sm text-white placeholder-slate-600 focus:border-violet-500 focus:outline-none"
                      placeholder="Alice Security"
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-slate-300">
                      Organization Name
                    </label>
                    <input
                      required
                      value={orgName}
                      onChange={(e) => setOrgName(e.target.value)}
                      className="w-full rounded-lg border border-white/10 bg-[#04060c] px-3.5 py-2.5 text-sm text-white placeholder-slate-600 focus:border-violet-500 focus:outline-none"
                      placeholder="Acme Security Corp"
                    />
                  </div>
                </>
              )}

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Work Email
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-lg border border-white/10 bg-[#04060c] px-3.5 py-2.5 text-sm text-white focus:border-violet-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">Password</label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-white/10 bg-[#04060c] px-3.5 py-2.5 text-sm text-white focus:border-violet-500 focus:outline-none"
                />
              </div>

              {error && (
                <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-violet-600 px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-violet-600/25 transition hover:bg-violet-500 disabled:opacity-50"
              >
                {loading
                  ? "Authenticating..."
                  : mode === "login"
                    ? "Launch Security Console"
                    : "Provision & Launch Console"}
                <ArrowRight className="h-4 w-4" />
              </button>
            </form>

            {mode === "login" && (
              <div className="mt-5 flex items-center justify-between rounded-lg border border-white/[0.06] bg-[#05070e] px-3.5 py-2.5 text-[11px] text-slate-400">
                <span>Demo Credentials</span>
                <span className="font-mono text-slate-200">admin@trace.sec / TraceAdmin!2026</span>
              </div>
            )}
          </div>
        </section>
      </main>

      {/* Bottom Ecosystem Compatibility Strip */}
      <footer className="relative z-10 border-t border-white/[0.06] bg-[#04060c]/80 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-4 text-[11px] text-slate-500 lg:px-10">
          <span className="font-mono uppercase tracking-[0.16em] text-slate-500">
            Universal Adapter Compatibility
          </span>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-1 font-medium text-slate-400">
            {ECOSYSTEMS.map((eco) => (
              <span key={eco} className="transition hover:text-slate-200">
                {eco}
              </span>
            ))}
          </div>
        </div>
      </footer>
    </div>
  );
}
