import React, { useState } from "react";
import { Link, NavLink } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bot,
  CheckCircle2,
  Cpu,
  FileCode2,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Menu,
  PlusCircle,
  SearchCode,
  Settings,
  ShieldAlert,
  Wrench,
  X,
} from "lucide-react";
import { TraceLogoMark } from "@/components/ui/TraceLogoMark";
import type { UserInfo } from "@/types/trace";

const NAV_GROUPS = [
  {
    heading: "Operations",
    items: [
      { to: "/", label: "Overview", icon: LayoutDashboard },
      { to: "/monitor", label: "Live Security Monitor", icon: Activity },
      { to: "/approvals", label: "Approval Center", icon: CheckCircle2 },
      { to: "/threats", label: "Threat Investigation", icon: SearchCode },
    ],
  },
  {
    heading: "Governance",
    items: [
      { to: "/agents", label: "Agents", icon: Bot },
      { to: "/onboarding", label: "Onboard Agent", icon: PlusCircle },
      { to: "/integrations", label: "Integrations", icon: Cpu },
      { to: "/tools", label: "Tools & Capabilities", icon: Wrench },
      { to: "/policies", label: "Policies", icon: FileCode2 },
    ],
  },
  {
    heading: "Assurance",
    items: [
      { to: "/redteam", label: "Red Team Lab", icon: ShieldAlert },
      { to: "/playground", label: "Agent Playground", icon: FlaskConical },
      { to: "/analytics", label: "Analytics", icon: BarChart3 },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

export function AppLayout({
  user,
  onLogout,
  children,
}: {
  user: UserInfo;
  onLogout: () => void;
  children: React.ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const sidebarBody = (
    <>
      <div className="flex items-center justify-between border-b border-sky-100 px-4 py-3.5">
        <Link to="/" className="flex items-center gap-2.5">
          <TraceLogoMark className="h-8 w-8 shadow-sm" />
          <div>
            <div className="text-sm font-bold tracking-[0.18em] text-slate-900">TRACE</div>
            <div className="text-[10px] font-medium text-sky-700/75">Trust Control Engine</div>
          </div>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="rounded p-1 text-slate-500 hover:text-slate-900 lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
        {NAV_GROUPS.map((group) => (
          <div key={group.heading}>
            <div className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400">
              {group.heading}
            </div>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition ${
                        isActive
                          ? "border-l-2 border-[#0284C7] bg-sky-50 text-[#0369A1] shadow-[inset_0_0_0_1px_rgba(14,165,233,0.18)]"
                          : "text-slate-600 hover:bg-sky-50/60 hover:text-slate-900"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0 opacity-85" />
                    <span className="truncate">{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-sky-100 p-3">
        <div className="rounded-lg border border-sky-200/80 bg-[#F4F8FF] p-3">
          <p className="truncate text-xs font-semibold text-slate-900">{user.organization_name}</p>
          <p className="truncate text-[11px] text-slate-500">{user.email}</p>
          <div className="mt-2.5 flex items-center justify-between">
            <span className="rounded border border-sky-200 bg-sky-100/80 px-1.5 py-0.5 font-mono text-[10px] uppercase text-[#0369A1]">
              {user.role}
            </span>
            <button
              onClick={onLogout}
              className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 transition hover:text-rose-600"
            >
              <LogOut className="h-3 w-3" /> Sign out
            </button>
          </div>
        </div>
      </div>
    </>
  );

  return (
    <div className="flex min-h-screen bg-[#F4F8FF] text-slate-900">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-sky-200/80 bg-white shadow-[4px_0_24px_-16px_rgba(2,132,199,0.12)] lg:flex">
        {sidebarBody}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/25 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 flex w-64 flex-col border-r border-sky-200 bg-white">
            {sidebarBody}
          </aside>
        </div>
      )}

      <div className="flex flex-1 flex-col overflow-x-hidden">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-sky-200/80 bg-white/90 px-4 py-2.5 backdrop-blur-md lg:px-7">
          <div className="flex items-center gap-3 text-xs">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-md border border-sky-200 p-1.5 text-slate-600 lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-2 text-slate-500">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              <span className="font-semibold text-slate-800">Controlled Execution Gateway</span>
              <span className="hidden text-slate-300 sm:inline">·</span>
              <span className="hidden font-mono text-[11px] font-semibold text-[#0284C7] sm:inline">
                FAIL-CLOSED ACTIVE
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <Link
              to="/monitor"
              className="hidden rounded-lg border border-sky-200 bg-sky-50/70 px-3 py-1.5 text-xs font-medium text-[#0369A1] transition hover:border-sky-300 hover:bg-sky-100 sm:inline-block"
            >
              Live Monitor
            </Link>
            <Link
              to="/onboarding"
              className="rounded-lg bg-[#0284C7] px-3 py-1.5 text-xs font-semibold text-white shadow-sm shadow-sky-500/20 transition hover:bg-[#0369A1]"
            >
              + Onboard Agent
            </Link>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 p-5 lg:p-7">{children}</main>
      </div>
    </div>
  );
}
