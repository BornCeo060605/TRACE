import React, { useEffect, useRef, useState } from "react";
import { ArrowRight, Lock, ShieldCheck, Sparkles } from "lucide-react";

interface OrbitParticle {
  angle: number;
  radius: number;
  baseRadius: number;
  speed: number;
  tiltX: number;
  tiltY: number;
  size: number;
  alpha: number;
  zOffset: number;
  hue: "white" | "violet" | "cyan";
}

function OrbitVortexCanvas({
  pulling,
  scrollProgress,
}: {
  pulling: boolean;
  scrollProgress: number;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const pullingRef = useRef(pulling);
  const scrollRef = useRef(scrollProgress);
  const pointerRef = useRef({ nx: 0, ny: 0 });

  useEffect(() => {
    pullingRef.current = pulling;
  }, [pulling]);

  useEffect(() => {
    scrollRef.current = scrollProgress;
  }, [scrollProgress]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animId = 0;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);
    let width = window.innerWidth;
    let height = window.innerHeight;

    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
    };
    resize();
    window.addEventListener("resize", resize);

    const onPointerMove = (e: PointerEvent) => {
      pointerRef.current.nx = (e.clientX / Math.max(1, width) - 0.5) * 2;
      pointerRef.current.ny = (e.clientY / Math.max(1, height) - 0.5) * 2;
    };
    window.addEventListener("pointermove", onPointerMove);

    const baseScale = Math.min(width, height);
    const particles: OrbitParticle[] = Array.from({ length: 1450 }, (_, idx) => {
      const inCoreRing = idx < 1050;
      const rNorm = inCoreRing
        ? 0.21 + Math.pow(Math.random(), 1.65) * 0.24
        : 0.32 + Math.random() * 0.65;
      const radius = rNorm * baseScale;
      const rChoice = Math.random();
      return {
        angle: Math.random() * Math.PI * 2,
        radius,
        baseRadius: radius,
        speed: (inCoreRing ? 0.0022 : 0.00075) * (0.7 + Math.random() * 0.8),
        tiltX: (Math.random() - 0.5) * 0.36,
        tiltY: (Math.random() - 0.5) * 0.36,
        size: inCoreRing ? 0.6 + Math.random() * 1.45 : 0.5 + Math.random() * 1.1,
        alpha: inCoreRing ? 0.24 + Math.random() * 0.72 : 0.1 + Math.random() * 0.45,
        zOffset: (Math.random() - 0.5) * 85,
        hue: rChoice > 0.86 ? "cyan" : rChoice > 0.68 ? "violet" : "white",
      };
    });

    let gravityStrength = 0;
    let smoothScroll = 0;
    let time = 0;

    const render = () => {
      time += 0.014;
      const targetPull = pullingRef.current ? 1 : 0;
      gravityStrength += (targetPull - gravityStrength) * 0.08;
      smoothScroll += (scrollRef.current - smoothScroll) * 0.06;

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.fillStyle = "rgba(3, 4, 8, 0.34)";
      ctx.fillRect(0, 0, width, height);

      const cx = width / 2 + pointerRef.current.nx * 18;
      const cy = height / 2 + pointerRef.current.ny * 14;
      const ringZoom = 1 + smoothScroll * 0.92 - gravityStrength * 0.18;
      const rxTilt = 0.92 + Math.sin(time * 0.25) * 0.06 + pointerRef.current.ny * 0.14;
      const ryTilt = -0.22 + pointerRef.current.nx * 0.16;

      // Dark event horizon halo gradient
      const horizonR = Math.min(width, height) * 0.215 * ringZoom;
      const glow = ctx.createRadialGradient(cx, cy, horizonR * 0.55, cx, cy, horizonR * 2.15);
      glow.addColorStop(0, "rgba(0, 0, 0, 0.98)");
      glow.addColorStop(0.42, "rgba(6, 8, 16, 0.92)");
      glow.addColorStop(0.54, `rgba(226, 232, 240, ${0.14 + gravityStrength * 0.18})`);
      glow.addColorStop(0.68, `rgba(139, 92, 246, ${0.08 + gravityStrength * 0.12})`);
      glow.addColorStop(1, "rgba(3, 4, 8, 0)");

      ctx.beginPath();
      ctx.arc(cx, cy, horizonR * 2.2, 0, Math.PI * 2);
      ctx.fillStyle = glow;
      ctx.fill();

      // Subtle glowing accretion rim
      ctx.beginPath();
      ctx.ellipse(
        cx,
        cy,
        horizonR * 1.12,
        horizonR * 1.12 * (0.86 + smoothScroll * 0.12),
        ryTilt * 0.5,
        0,
        Math.PI * 2
      );
      ctx.strokeStyle = `rgba(241, 245, 249, ${0.22 + gravityStrength * 0.26})`;
      ctx.lineWidth = 1.4;
      ctx.stroke();

      const focal = 720;
      const sinRx = Math.sin(rxTilt);
      const cosRx = Math.cos(rxTilt);

      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        p.angle += p.speed * (1 + gravityStrength * 3.4);
        const pullFactor = 1 - gravityStrength * 0.22;
        const r = p.baseRadius * ringZoom * pullFactor;

        // 3D ring coordinates
        const x0 = Math.cos(p.angle) * r;
        const y0 = Math.sin(p.angle) * r * (0.38 + smoothScroll * 0.34);
        const z0 =
          Math.sin(p.angle * 2 + time) * 28 +
          p.zOffset +
          Math.cos(p.angle) * r * p.tiltY;

        // 3D tilt transform
        const y1 = y0 * cosRx - z0 * sinRx;
        const z1 = y0 * sinRx + z0 * cosRx;
        const x1 = x0 + Math.sin(p.angle) * r * p.tiltX;

        const perspective = focal / Math.max(160, focal + z1);
        const px = cx + x1 * perspective;
        const py = cy + y1 * perspective;

        if (px < -10 || px > width + 10 || py < -10 || py > height + 10) continue;

        const depthFade = Math.max(0.12, Math.min(1, perspective * 0.95));
        const a = Math.min(1, p.alpha * depthFade * (0.85 + gravityStrength * 0.35));

        if (p.hue === "cyan") {
          ctx.fillStyle = `rgba(165, 243, 252, ${a * 0.8})`;
        } else if (p.hue === "violet") {
          ctx.fillStyle = `rgba(196, 181, 253, ${a * 0.82})`;
        } else {
          ctx.fillStyle = `rgba(248, 250, 252, ${a})`;
        }

        const dotSize = p.size * perspective;
        ctx.beginPath();
        ctx.arc(px, py, dotSize, 0, Math.PI * 2);
        ctx.fill();
      }

      // Event horizon dark core occluder so text reads crisply
      const coreGrad = ctx.createRadialGradient(cx, cy, 0, cx, cy, horizonR * 0.96);
      coreGrad.addColorStop(0, "rgba(3, 4, 8, 0.98)");
      coreGrad.addColorStop(0.75, "rgba(3, 4, 8, 0.92)");
      coreGrad.addColorStop(1, "rgba(3, 4, 8, 0)");
      ctx.beginPath();
      ctx.arc(cx, cy, horizonR, 0, Math.PI * 2);
      ctx.fillStyle = coreGrad;
      ctx.fill();

      animId = requestAnimationFrame(render);
    };

    animId = requestAnimationFrame(render);
    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onPointerMove);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className="pointer-events-none fixed inset-0 z-0"
      aria-hidden="true"
    />
  );
}

const ARCH_LAYERS = [
  {
    num: "01",
    title: "Source",
    italic: "provenance",
    desc: "Tags user instructions TRUSTED and documents, emails, and retrieved RAG chunks UNTRUSTED through the execution path.",
    tag: "LINEAGE GRAPH",
  },
  {
    num: "02",
    title: "Intent",
    italic: "anchoring",
    desc: "Locks authorized operation types and resource scopes at session start so hidden content cannot hijack objectives.",
    tag: "IMMUTABLE SCOPE",
  },
  {
    num: "03",
    title: "Gateway",
    italic: "enforcement",
    desc: "Routes every tool call through LangGraph policy rules—allowing safe reads, holding writes for human review, and blocking attacks.",
    tag: "FAIL-CLOSED",
  },
  {
    num: "04",
    title: "Response",
    italic: "validation",
    desc: "Scans tool outputs for embedded directives and audits every action inside a SHA-256 hash-chained immutable ledger.",
    tag: "ZERO BLIND TRUST",
  },
];

const AGENT_BUNDLES = [
  { name: "Insurance Policy & Claims RAG", scope: "10 indirect injection vectors" },
  { name: "Financial Records & Fraud", scope: "10 indirect injection vectors" },
  { name: "Inbox, Web & Workspace", scope: "10 indirect injection vectors" },
  { name: "Customer Support & Refunds", scope: "10 indirect injection vectors" },
  { name: "HR & Resume Screening", scope: "10 indirect injection vectors" },
  { name: "E-Commerce Order Operations", scope: "10 indirect injection vectors" },
  { name: "Software Engineering & GitHub PR", scope: "10 indirect injection vectors" },
  { name: "Cloud Infrastructure & DevOps", scope: "10 indirect injection vectors" },
];

export function LandingPage({ onEnterConsole }: { onEnterConsole: () => void }) {
  const [pulling, setPulling] = useState(false);
  const [scrollProgress, setScrollProgress] = useState(0);

  useEffect(() => {
    const onScroll = () => {
      const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      setScrollProgress(Math.min(1, window.scrollY / maxScroll));
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const scrollToSection = (id: string) => {
    const el = document.getElementById(id);
    if (el) el.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div
      className="relative min-h-screen select-none bg-[#030408] text-slate-100"
      onPointerDown={() => setPulling(true)}
      onPointerUp={() => setPulling(false)}
      onPointerCancel={() => setPulling(false)}
    >
      <OrbitVortexCanvas pulling={pulling} scrollProgress={scrollProgress} />

      {/* Minimal Pill Navigation Bar */}
      <header className="fixed inset-x-0 top-0 z-30 border-b border-white/[0.06] bg-[#030408]/65 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-3.5 lg:px-10">
          <div className="flex items-center gap-2.5">
            <span className="flex h-7 w-7 items-center justify-center rounded-full border border-white/20 bg-white/[0.06]">
              <ShieldCheck className="h-3.5 w-3.5 text-white" />
            </span>
            <span className="font-mono text-xs font-semibold tracking-[0.22em] text-white">
              TRACE ENGINE
            </span>
          </div>

          <nav className="hidden items-center gap-1 rounded-full border border-white/10 bg-white/[0.03] px-1.5 py-1 text-[11px] font-mono tracking-wider text-slate-400 md:flex">
            {[
              { id: "hero", label: "ORBIT" },
              { id: "architecture", label: "ARCHITECTURE" },
              { id: "bundles", label: "BUNDLES" },
              { id: "launch", label: "CONTROL PLANE" },
            ].map((nav) => (
              <button
                key={nav.id}
                type="button"
                onClick={() => scrollToSection(nav.id)}
                className="rounded-full px-3.5 py-1 transition hover:bg-white/[0.08] hover:text-white"
              >
                {nav.label}
              </button>
            ))}
          </nav>

          <button
            type="button"
            onClick={onEnterConsole}
            className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.06] px-4 py-1.5 font-mono text-[11px] font-medium text-emerald-300 transition hover:border-emerald-400/60 hover:bg-white/10"
          >
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            Enter Homepage
            <ArrowRight className="h-3 w-3 text-white" />
          </button>
        </div>
      </header>

      {/* Hero Section Centered Over Orbital Singularity */}
      <section
        id="hero"
        className="relative z-10 flex min-h-screen flex-col items-center justify-center px-6 pt-16 text-center"
      >
        <div className="mb-3 font-mono text-[11px] tracking-[0.28em] text-slate-400 uppercase">
          TRUST · RISK · ACTION CONTROL ENGINE
        </div>

        <h1 className="max-w-4xl text-5xl font-light tracking-tight text-white sm:text-7xl md:text-8xl">
          <span className="font-semibold">TRACE</span>{" "}
          <span
            className="font-normal italic text-slate-200"
            style={{ fontFamily: "'Instrument Serif', Georgia, serif" }}
          >
            Security
          </span>
        </h1>

        <p className="mt-5 max-w-xl text-sm leading-relaxed text-slate-300 sm:text-base">
          Trace the source. Verify the intent. Control the action — the deterministic firewall
          sitting between autonomous AI agents and real-world tools.
        </p>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            onClick={onEnterConsole}
            className="inline-flex items-center gap-2 rounded-full bg-white px-6 py-2.5 text-xs font-semibold tracking-wide text-slate-950 shadow-[0_0_30px_rgba(255,255,255,0.22)] transition hover:scale-[1.02] hover:bg-slate-100"
          >
            Open TRACE Console
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => scrollToSection("architecture")}
            className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-[#090d18]/80 px-6 py-2.5 text-xs font-semibold text-slate-200 backdrop-blur transition hover:border-white/35 hover:text-white"
          >
            How It Works
          </button>
        </div>

        {/* Bottom Corner Editorial HUD */}
        <div className="pointer-events-none fixed bottom-6 left-6 z-20 hidden font-mono text-[10px] leading-relaxed tracking-[0.18em] text-slate-500 uppercase sm:block">
          FRAMEWORK-AGNOSTIC MIDDLEWARE
          <br />
          LANGGRAPH · MCP · AGENTDOJO VERIFIED
        </div>
        <div className="pointer-events-none fixed bottom-6 right-6 z-20 hidden text-right font-mono text-[10px] leading-relaxed tracking-[0.18em] text-slate-400 uppercase sm:block">
          {pulling ? "GRAVITY WELL ENGAGED" : "HOLD ANYWHERE"}
          <br />
          TO PULL THE STARS IN
        </div>
      </section>

      {/* 01 / Protection Layers */}
      <section
        id="architecture"
        className="relative z-10 mx-auto max-w-6xl px-6 py-24 lg:px-10"
      >
        <div className="mb-10">
          <div className="font-mono text-[11px] tracking-[0.24em] text-slate-500">
            01 / ARCHITECTURE
          </div>
          <h2 className="mt-2 text-3xl font-light tracking-tight text-white sm:text-5xl">
            How TRACE{" "}
            <span
              className="italic text-slate-200"
              style={{ fontFamily: "'Instrument Serif', Georgia, serif" }}
            >
              governs
            </span>{" "}
            every tool call
          </h2>
        </div>

        <div className="divide-y divide-white/[0.08] border-y border-white/[0.08] bg-[#04060c]/60 backdrop-blur-sm">
          {ARCH_LAYERS.map((layer) => (
            <div
              key={layer.num}
              className="grid grid-cols-1 items-center gap-4 px-5 py-7 sm:grid-cols-12"
            >
              <div className="font-mono text-xs text-rose-400/90 sm:col-span-1">{layer.num}</div>
              <div className="text-xl text-white sm:col-span-4 sm:text-2xl">
                {layer.title}{" "}
                <span
                  className="italic text-slate-300"
                  style={{ fontFamily: "'Instrument Serif', Georgia, serif" }}
                >
                  {layer.italic}
                </span>
              </div>
              <p className="text-xs leading-relaxed text-slate-400 sm:col-span-5 sm:text-sm">
                {layer.desc}
              </p>
              <div className="font-mono text-[10px] tracking-[0.18em] text-slate-400 sm:col-span-2 sm:text-right">
                {layer.tag}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 02 / 8 Enterprise Tool Bundles */}
      <section
        id="bundles"
        className="relative z-10 mx-auto max-w-6xl px-6 py-20 lg:px-10"
      >
        <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="font-mono text-[11px] tracking-[0.24em] text-slate-500">
              02 / PROTECTED ECOSYSTEMS
            </div>
            <h2 className="mt-2 text-3xl font-light tracking-tight text-white sm:text-5xl">
              Eight enterprise{" "}
              <span
                className="italic text-slate-200"
                style={{ fontFamily: "'Instrument Serif', Georgia, serif" }}
              >
                agent bundles
              </span>
            </h2>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] px-3 py-1 font-mono text-[11px] text-slate-300">
            <Sparkles className="h-3 w-3 text-violet-300" />
            80+ Live Indirect Prompt-Injection Scenarios
          </span>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {AGENT_BUNDLES.map((b, i) => (
            <div
              key={b.name}
              className="rounded-xl border border-white/[0.08] bg-[#060913]/80 p-4 backdrop-blur transition hover:border-white/25"
            >
              <div className="flex items-center justify-between font-mono text-[10px] text-slate-500">
                <span>BUNDLE 0{i + 1}</span>
                <Lock className="h-3 w-3 text-emerald-400" />
              </div>
              <div className="mt-2 text-sm font-semibold text-white">{b.name}</div>
              <div className="mt-1 font-mono text-[11px] text-violet-300">{b.scope}</div>
            </div>
          ))}
        </div>
      </section>

      {/* 03 / Closing Gravitational Call to Action -> Current Homepage */}
      <section
        id="launch"
        className="relative z-10 flex min-h-[82vh] flex-col items-center justify-center px-6 py-24 text-center"
      >
        <div className="mb-3 font-mono text-[11px] tracking-[0.26em] text-slate-500 uppercase">
          03 / CONTROL PLANE ACCESS
        </div>
        <h2 className="max-w-3xl text-4xl font-light leading-tight tracking-tight text-white sm:text-6xl md:text-7xl">
          Let&apos;s deploy agents{" "}
          <span
            className="block italic text-slate-200"
            style={{ fontFamily: "'Instrument Serif', Georgia, serif" }}
          >
            with verification
          </span>
        </h2>
        <p className="mt-4 max-w-lg text-xs leading-relaxed text-slate-400 sm:text-sm">
          Proceed into the TRACE Security Homepage to inspect gateway previews, sign in to the
          SaaS control plane, test live prompt injections, and audit real AgentDojo benchmarks.
        </p>

        <button
          type="button"
          onClick={onEnterConsole}
          className="mt-8 inline-flex items-center gap-2.5 rounded-full bg-white px-7 py-3 text-xs font-semibold tracking-wide text-slate-950 shadow-[0_0_40px_rgba(255,255,255,0.28)] transition hover:scale-[1.03] hover:bg-slate-100"
        >
          Launch TRACE Homepage &amp; Gate
          <ArrowRight className="h-4 w-4" />
        </button>
      </section>
    </div>
  );
}
