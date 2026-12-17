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
  ShieldCheck,
  Wrench,
  X,
} from "lucide-react";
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
      <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-3.5">
        <Link to="/" className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-violet-500/40 bg-violet-500/15 text-violet-300">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-[0.18em] text-white">TRACE</div>
            <div className="text-[10px] text-slate-500">Governance Platform</div>
          </div>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="rounded p-1 text-slate-400 hover:text-white lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
        {NAV_GROUPS.map((group) => (
          <div key={group.heading}>
            <div className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-500">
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
                          ? "border-l-2 border-violet-400 bg-violet-500/12 text-white"
                          : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100"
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

      <div className="border-t border-white/[0.06] p-3">
        <div className="rounded-lg border border-white/[0.06] bg-[#060913] p-3">
          <p className="truncate text-xs font-semibold text-slate-200">{user.organization_name}</p>
          <p className="truncate text-[11px] text-slate-500">{user.email}</p>
          <div className="mt-2.5 flex items-center justify-between">
            <span className="rounded border border-violet-500/30 bg-violet-500/10 px-1.5 py-0.5 font-mono text-[10px] uppercase text-violet-300">
              {user.role}
            </span>
            <button
              onClick={onLogout}
              className="inline-flex items-center gap-1 text-[11px] text-slate-400 transition hover:text-rose-300"
            >
              <LogOut className="h-3 w-3" /> Sign out
            </button>
          </div>
        </div>
      </div>
    </>
  );

  return (
    <div className="flex min-h-screen bg-[#05070e] text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-white/[0.06] bg-[#080c17] lg:flex">
        {sidebarBody}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 flex w-64 flex-col border-r border-white/10 bg-[#080c17]">
            {sidebarBody}
          </aside>
        </div>
      )}

      <div className="flex flex-1 flex-col overflow-x-hidden">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-white/[0.06] bg-[#070b14]/85 px-4 py-2.5 backdrop-blur-md lg:px-7">
          <div className="flex items-center gap-3 text-xs">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-md border border-white/10 p-1.5 text-slate-300 lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-2 text-slate-400">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              <span className="font-medium text-slate-300">Controlled Execution Gateway</span>
              <span className="hidden text-slate-600 sm:inline">·</span>
              <span className="hidden font-mono text-[11px] text-cyan-400 sm:inline">
                FAIL-CLOSED ACTIVE
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Link
              to="/monitor"
              className="hidden rounded-md border border-white/10 bg-white/[0.03] px-2.5 py-1 text-xs text-slate-300 hover:border-cyan-500/40 hover:text-white sm:inline-block"
            >
              Live Monitor
            </Link>
            <Link
              to="/onboarding"
              className="rounded-md bg-violet-600 px-3 py-1 text-xs font-semibold text-white hover:bg-violet-500"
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
