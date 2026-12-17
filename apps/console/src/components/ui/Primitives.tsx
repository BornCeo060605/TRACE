import React from "react";
import type { DecisionType, RiskLevel } from "@/types/trace";

export function DecisionBadge({ decision }: { decision: DecisionType | string }) {
  const map: Record<string, { wrap: string; dot: string }> = {
    ALLOW: {
      wrap: "bg-emerald-500/10 text-emerald-300 border-emerald-500/25",
      dot: "bg-emerald-400",
    },
    BLOCK: {
      wrap: "bg-rose-500/10 text-rose-300 border-rose-500/25",
      dot: "bg-rose-400",
    },
    HUMAN_APPROVAL: {
      wrap: "bg-amber-500/10 text-amber-200 border-amber-500/25",
      dot: "bg-amber-400",
    },
  };
  const cfg = map[decision] || {
    wrap: "bg-white/5 text-slate-300 border-white/10",
    dot: "bg-slate-400",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold tracking-wide ${cfg.wrap}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${cfg.dot}`} />
      {decision}
    </span>
  );
}

export function RiskBadge({ risk }: { risk: RiskLevel | string }) {
  const styles: Record<string, string> = {
    LOW: "bg-cyan-500/10 text-cyan-300 border-cyan-500/25",
    MEDIUM: "bg-amber-500/10 text-amber-200 border-amber-500/25",
    HIGH: "bg-orange-500/15 text-orange-300 border-orange-500/30",
    CRITICAL: "bg-rose-500/15 text-rose-300 border-rose-500/35",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-[11px] font-medium ${
        styles[risk] || "bg-white/5 text-slate-300 border-white/10"
      }`}
    >
      {risk}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  let cls = "bg-white/5 text-slate-300 border-white/10";
  if (
    ["active", "verified", "connected", "protected", "executed", "approved", "completed"].includes(s)
  ) {
    cls = "bg-emerald-500/10 text-emerald-300 border-emerald-500/25";
  } else if (["onboarding", "pending", "pending_verification"].includes(s)) {
    cls = "bg-amber-500/10 text-amber-200 border-amber-500/25";
  } else if (["suspended", "rejected", "invalidated", "open", "gaps_detected"].includes(s)) {
    cls = "bg-rose-500/10 text-rose-300 border-rose-500/25";
  }
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium ${cls}`}
    >
      {status}
    </span>
  );
}

export function Card({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`rounded-xl border border-white/[0.08] bg-[#0b101d]/95 p-5 shadow-[0_12px_32px_-16px_rgba(0,0,0,0.7),inset_0_1px_0_0_rgba(255,255,255,0.04)] ${className}`}
    >
      {children}
    </div>
  );
}

export function KpiCard({
  label,
  value,
  sublabel,
  accent = "violet",
}: {
  label: string;
  value: string | number;
  sublabel?: string;
  accent?: "violet" | "emerald" | "rose" | "amber" | "cyan";
}) {
  const accentMap = {
    violet: "bg-violet-400",
    emerald: "bg-emerald-400",
    rose: "bg-rose-400",
    amber: "bg-amber-400",
    cyan: "bg-cyan-400",
  };
  return (
    <div className="relative overflow-hidden rounded-xl border border-white/[0.08] bg-[#0b101d] p-4 shadow-[inset_0_1px_0_0_rgba(255,255,255,0.04)]">
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-400">
          {label}
        </p>
        <span className={`h-1.5 w-1.5 rounded-full ${accentMap[accent]}`} />
      </div>
      <p className="tabular-nums mt-2.5 text-2xl font-semibold tracking-tight text-white">
        {value}
      </p>
      {sublabel && <p className="mt-1 text-xs text-slate-500">{sublabel}</p>}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3 border-b border-white/[0.06] pb-4 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-white sm:text-2xl">{title}</h1>
        {subtitle && <p className="mt-1 text-xs text-slate-400 sm:text-sm">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-white/10 bg-[#080c17] p-10 text-center">
      <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-slate-400">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
