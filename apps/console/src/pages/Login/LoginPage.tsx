import React, { useEffect, useRef, useState } from "react";
import { ArrowRight, KeyRound, ShieldCheck } from "lucide-react";
import { TraceLogin3DVault } from "@/components/three/TraceLogin3DVault";
import { TraceLogoMark } from "@/components/ui/TraceLogoMark";
import { api, setAuthSession } from "@/services/api";
import type { PublicSSOConnection, UserInfo } from "@/types/trace";

const TRACE_LETTERS = [
  { char: "T", word: "Trust", delay: "0.06s" },
  { char: "R", word: "Risk", delay: "0.18s" },
  { char: "A", word: "Action", delay: "0.30s" },
  { char: "C", word: "Control", delay: "0.42s" },
  { char: "E", word: "Engine", delay: "0.54s" },
];

const ECOSYSTEMS = [
  "LangGraph",
  "CrewAI",
  "Microsoft AutoGen",
  "OpenAI Agents SDK",
  "Google ADK",
  "MCP Security Proxy",
  "Python & TypeScript SDK",
];

function SkyMeshCanvas() {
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

    const nodes = Array.from({ length: 30 }, () => ({
      x: Math.random() * width,
      y: Math.random() * height,
      vx: (Math.random() - 0.5) * 0.25,
      vy: (Math.random() - 0.5) * 0.25,
      r: Math.random() * 1.5 + 1,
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
        ctx.fillStyle = "rgba(14, 165, 233, 0.28)";
        ctx.fill();

        for (let j = i + 1; j < nodes.length; j++) {
          const m = nodes[j];
          const dist = Math.hypot(n.x - m.x, n.y - m.y);
          if (dist < 155) {
            ctx.beginPath();
            ctx.moveTo(n.x, n.y);
            ctx.lineTo(m.x, m.y);
            ctx.strokeStyle = `rgba(2, 132, 199, ${(1 - dist / 155) * 0.12})`;
            ctx.lineWidth = 0.85;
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
      className="pointer-events-none fixed inset-0 z-0 opacity-85"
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
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [ssoConnections, setSsoConnections] = useState<PublicSSOConnection[]>([]);
  const [mfaChallengeToken, setMfaChallengeToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");

  useEffect(() => {
    api
      .listPublicSSOProviders()
      .then((res) => setSsoConnections(res.connections || []))
      .catch(() => setSsoConnections([]));

    // Handle OIDC redirect callback if IdP returned ?code=...&state=...&sso_connection=...
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    const connId = params.get("sso_connection");
    if (code && state && connId) {
      setLoading(true);
      api
        .completeOIDCCallback(connId, { code, state })
        .then((res) => {
          window.history.replaceState({}, document.title, window.location.pathname);
          if (res.mfa_required && res.mfa_challenge_token) {
            setMfaChallengeToken(res.mfa_challenge_token);
          } else if (res.access_token && res.user) {
            setAuthSession(res.access_token, res.refresh_token, res.session_id);
            onAuthenticated(res.user);
          }
        })
        .catch((err) => setError(err instanceof Error ? err.message : "SSO login failed"))
        .finally(() => setLoading(false));
    }
  }, [onAuthenticated]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = mfaChallengeToken
        ? await api.verifyMFA({ code: mfaCode, mfa_challenge_token: mfaChallengeToken })
        : await api.login(email, password);
      if (res.mfa_required && res.mfa_challenge_token) {
        setMfaChallengeToken(res.mfa_challenge_token);
      } else if (res.access_token && res.user) {
        setAuthSession(res.access_token, res.refresh_token, res.session_id);
        onAuthenticated(res.user);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleSSOClick(conn: PublicSSOConnection) {
    setError("");
    if (conn.protocol === "saml2") {
      setError(`IdP-initiated or SAML HTTP-POST SSO targets /api/v1/auth/sso/saml/${conn.id}/acs`);
      return;
    }
    try {
      const cb = `${window.location.origin}/?sso_connection=${encodeURIComponent(conn.id)}`;
      const res = await api.startOIDCAuthorize(conn.id, cb);
      window.location.href = res.authorization_url;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not initiate SSO flow");
    }
  }

  return (
    <div className="relative flex min-h-screen flex-col justify-between overflow-hidden bg-gradient-to-br from-white via-[#F0F7FF] to-[#DBEAFE] text-slate-900">
      <SkyMeshCanvas />
      <div className="trace-grid-bg pointer-events-none absolute inset-0 z-0 opacity-70" />

      {/* Clean White & Bright-Blue Architectural Header */}
      <header className="relative z-10 border-b border-sky-100 bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex w-full max-w-7xl items-center justify-between px-6 py-4 lg:px-10">
          <div className="flex items-center gap-3">
            <TraceLogoMark className="animate-trace-pulse-ring h-9 w-9 rounded-xl shadow-sm" />
            <div className="flex items-baseline gap-3">
              <span className="text-sm font-extrabold tracking-[0.24em] text-slate-900">TRACE</span>
              <span className="hidden h-3.5 w-px bg-sky-200 sm:inline-block" />
              <span className="hidden text-xs font-medium text-slate-500 sm:inline">
                Trust, Risk &amp; Action Control Engine
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3 text-[11px] font-medium">
            {onBackToLanding && (
              <button
                type="button"
                onClick={onBackToLanding}
                className="rounded-full border border-sky-200 bg-white px-3.5 py-1 font-mono font-semibold text-[#0284C7] shadow-sm transition hover:border-sky-400 hover:bg-sky-50"
              >
                ← Overview
              </button>
            )}
            <span className="hidden rounded-full border border-sky-200 bg-sky-50 px-3 py-1 font-mono text-[#0369A1] md:inline-block">
              FRAMEWORK-AGNOSTIC GATEWAY
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 font-mono font-semibold text-emerald-700">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              FAIL-CLOSED ENFORCEMENT
            </span>
          </div>
        </div>
      </header>

      {/* Main Split Grid: Left 3D Visual + TRACE Tiles, Right Clean White Sign-In */}
      <main className="relative z-10 mx-auto grid w-full max-w-7xl grid-cols-1 items-center gap-10 px-6 py-8 lg:grid-cols-12 lg:px-10">
        {/* Left 7 Cols: 3D Letter Tiles + Tagline + Interactive 3D Enforcement Stack */}
        <section className="space-y-6 lg:col-span-7">
          <div className="trace-3d-stage space-y-4">
            <div className="flex flex-wrap items-end gap-2.5 sm:gap-3.5">
              {TRACE_LETTERS.map((item) => (
                <div
                  key={item.char}
                  style={{ animationDelay: item.delay }}
                  className="animate-trace-letter group relative"
                >
                  <div className="relative flex h-16 w-14 flex-col items-center justify-center overflow-hidden rounded-2xl border border-sky-200 bg-gradient-to-b from-white via-[#F4FAFF] to-[#E0F2FE] shadow-[0_18px_36px_-12px_rgba(2,132,199,0.28),inset_0_2px_0_0_rgba(255,255,255,1)] transition duration-300 group-hover:-translate-y-1.5 group-hover:border-[#0EA5E9] sm:h-20 sm:w-16">
                    <div
                      style={{ animationDelay: item.delay }}
                      className="animate-trace-sweep pointer-events-none absolute inset-y-0 left-0 w-1/2 bg-gradient-to-r from-transparent via-sky-200/50 to-transparent"
                    />
                    <span className="relative text-2xl font-black tracking-tight text-[#0284C7] sm:text-4xl">
                      {item.char}
                    </span>
                    <span className="relative mt-0.5 text-[9px] font-bold uppercase tracking-[0.16em] text-slate-600">
                      {item.word}
                    </span>
                  </div>
                </div>
              ))}
            </div>

            <div style={{ animationDelay: "0.65s" }} className="animate-trace-fade-up space-y-2">
              <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
                Trace the Source. Verify the Intent.{" "}
                <span className="text-[#0284C7]">Control the Action.</span>
              </h1>
              <p className="max-w-2xl text-sm leading-relaxed text-slate-600">
                Every agent tool call passes through deterministic provenance, intent alignment,
                capability verification, and outbound DLP inspection before reaching your systems.
              </p>
            </div>
          </div>

          <div style={{ animationDelay: "0.8s" }} className="animate-trace-fade-up">
            <TraceLogin3DVault />
          </div>
        </section>

        {/* Right 5 Cols: Clean White Enterprise Authentication Panel */}
        <section style={{ animationDelay: "0.3s" }} className="animate-trace-fade-up lg:col-span-5">
          <div className="rounded-3xl border border-sky-200/90 bg-white p-7 shadow-[0_24px_64px_-18px_rgba(2,132,199,0.22)] sm:p-8">
            <div className="mb-6">
              <div className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider text-[#0284C7]">
                SaaS Security Control Plane
              </div>
              <h2 className="mt-3 text-xl font-bold tracking-tight text-slate-900">
                Sign in to TRACE Console
              </h2>
              <p className="mt-1 text-xs text-slate-500">
                Onboard agents, review approvals, inspect provenance lineage &amp; run AgentDojo benchmarks.
              </p>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {mfaChallengeToken ? (
                <div>
                  <label className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-[#0284C7]">
                    <ShieldCheck className="h-4 w-4" /> Authenticator 6-Digit MFA Code
                  </label>
                  <input
                    type="text"
                    required
                    value={mfaCode}
                    onChange={(e) => setMfaCode(e.target.value)}
                    placeholder="123456 or recovery code"
                    className="w-full rounded-xl border border-sky-300 bg-[#F8FBFF] px-3.5 py-2.5 font-mono text-sm text-slate-900 placeholder-slate-400 focus:border-[#0284C7] focus:bg-white focus:outline-none"
                  />
                </div>
              ) : (
                <>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                      Work Email
                    </label>
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="admin@company.example"
                      className="w-full rounded-xl border border-sky-200 bg-[#F8FBFF] px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 transition focus:border-[#0284C7] focus:bg-white focus:outline-none"
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                      Password
                    </label>
                    <input
                      type="password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••••••"
                      className="w-full rounded-xl border border-sky-200 bg-[#F8FBFF] px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 transition focus:border-[#0284C7] focus:bg-white focus:outline-none"
                    />
                  </div>
                </>
              )}

              {error && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#0284C7] px-4 py-3 text-sm font-semibold text-white shadow-lg shadow-sky-500/25 transition hover:bg-[#0369A1] disabled:opacity-50"
              >
                {loading
                  ? "Authenticating..."
                  : mfaChallengeToken
                    ? "Verify MFA & Enter Console"
                    : "Launch Security Console"}
                <ArrowRight className="h-4 w-4" />
              </button>
            </form>

            {ssoConnections.length > 0 && !mfaChallengeToken && (
              <div className="mt-5 space-y-2 border-t border-sky-100 pt-4">
                <div className="text-center text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  Enterprise Single Sign-On
                </div>
                <div className="grid grid-cols-1 gap-2">
                  {ssoConnections.map((conn) => (
                    <button
                      key={conn.id}
                      type="button"
                      onClick={() => handleSSOClick(conn)}
                      className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-sky-200 bg-[#F8FBFF] px-3.5 py-2 text-xs font-semibold text-slate-800 transition hover:border-[#0284C7] hover:bg-sky-50 hover:text-[#0284C7]"
                    >
                      <KeyRound className="h-3.5 w-3.5 text-[#0284C7]" />
                      Continue with {conn.display_name} ({conn.protocol.toUpperCase()})
                    </button>
                  ))}
                </div>
              </div>
            )}

            <p className="mt-5 text-center text-[11px] text-slate-500">
              Public self-registration is disabled. Sign in with your organization credentials.
            </p>
          </div>
        </section>
      </main>

      {/* Clean White Ecosystem Compatibility Footer */}
      <footer className="relative z-10 border-t border-sky-100 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-4 text-[11px] text-slate-500 lg:px-10">
          <span className="font-mono font-semibold uppercase tracking-[0.16em] text-[#0284C7]">
            Universal Adapter Compatibility
          </span>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-1 font-medium text-slate-600">
            {ECOSYSTEMS.map((eco) => (
              <span key={eco} className="transition hover:text-[#0284C7]">
                {eco}
              </span>
            ))}
          </div>
        </div>
      </footer>
    </div>
  );
}
