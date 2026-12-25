import React from "react";
import type { DecisionType, RiskLevel } from "@/types/trace";

export function DecisionBadge({ decision }: { decision: DecisionType | string }) {
  const map: Record<string, { wrap: string; dot: string }> = {
    ALLOW: {
      wrap: "bg-emerald-50 text-emerald-700 border-emerald-200",
      dot: "bg-emerald-500",
    },
    BLOCK: {
      wrap: "bg-rose-50 text-rose-700 border-rose-200",
      dot: "bg-rose-500",
    },
    HUMAN_APPROVAL: {
      wrap: "bg-amber-50 text-amber-800 border-amber-200",
      dot: "bg-amber-500",
    },
  };
  const cfg = map[decision] || {
    wrap: "bg-sky-50 text-slate-700 border-sky-200",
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
    LOW: "bg-sky-50 text-sky-700 border-sky-200",
    MEDIUM: "bg-amber-50 text-amber-800 border-amber-200",
    HIGH: "bg-orange-50 text-orange-700 border-orange-200",
    CRITICAL: "bg-rose-50 text-rose-700 border-rose-200",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-[11px] font-medium ${
        styles[risk] || "bg-slate-100 text-slate-700 border-slate-200"
      }`}
    >
      {risk}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  let cls = "bg-slate-100 text-slate-700 border-slate-200";
  if (
    ["active", "verified", "connected", "protected", "executed", "approved", "completed"].includes(s)
  ) {
    cls = "bg-emerald-50 text-emerald-700 border-emerald-200";
  } else if (["onboarding", "pending", "pending_verification"].includes(s)) {
    cls = "bg-amber-50 text-amber-800 border-amber-200";
  } else if (["suspended", "rejected", "invalidated", "open", "gaps_detected"].includes(s)) {
    cls = "bg-rose-50 text-rose-700 border-rose-200";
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
      className={`rounded-xl border border-sky-200/75 bg-white p-5 shadow-[0_8px_28px_-14px_rgba(2,132,199,0.14)] ${className}`}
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
    violet: "bg-sky-500",
    emerald: "bg-emerald-500",
    rose: "bg-rose-500",
    amber: "bg-amber-500",
    cyan: "bg-cyan-500",
  };
  return (
    <div className="relative overflow-hidden rounded-xl border border-sky-200/75 bg-white p-4 shadow-[0_6px_22px_-12px_rgba(2,132,199,0.14)]">
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">
          {label}
        </p>
        <span className={`h-2 w-2 rounded-full ${accentMap[accent]}`} />
      </div>
      <p className="tabular-nums mt-2.5 text-2xl font-semibold tracking-tight text-slate-900">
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
    <div className="flex flex-col gap-3 border-b border-sky-200/70 pb-4 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900 sm:text-2xl">{title}</h1>
        {subtitle && <p className="mt-1 text-xs text-slate-600 sm:text-sm">{subtitle}</p>}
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
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-sky-300/80 bg-white/90 px-6 py-12 text-center shadow-sm">
      <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-slate-500">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
