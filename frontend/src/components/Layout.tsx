import React, { useState } from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  AlertCircle,
  Calculator,
  Cloud,
  Database,
  DollarSign,
  FlaskConical,
  HardDrive,
  LayoutDashboard,
  Lightbulb,
  Link2,
  LogOut,
  Menu,
  Server,
  Settings,
  ShieldAlert,
  Wallet,
  Workflow,
  X,
} from "lucide-react";
import { useAppSession } from "../lib/demoContext";

export function Layout({
  onLogout,
  children,
}: {
  onLogout: () => void;
  children: React.ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { user, isDemoMode, setDemoMode } = useAppSession();

  const navGroups = [
    {
      label: "Command Center",
      items: [
        { to: "/", label: "Overview", icon: LayoutDashboard },
        { to: "/costs", label: "Cost Analysis", icon: DollarSign },
        { to: "/utilization", label: "Utilization", icon: Activity },
      ],
    },
    {
      label: "AWS Inventory",
      items: [
        { to: "/ec2", label: "EC2 Instances", icon: Server },
        { to: "/s3", label: "S3 Storage", icon: Cloud },
        { to: "/ebs", label: "EBS Volumes", icon: HardDrive },
        { to: "/rds", label: "RDS Databases", icon: Database },
        { to: "/lambda", label: "Lambda Functions", icon: Workflow },
      ],
    },
    {
      label: "Optimization & AWS Setup",
      items: [
        { to: "/recommendations", label: "Recommendations", icon: Lightbulb },
        { to: "/simulator", label: "What-If Simulator", icon: Calculator },
        { to: "/budgets", label: "Budgets & Alerts", icon: Wallet },
        { to: "/connect-aws", label: "Connect AWS Account", icon: Link2 },
        { to: "/settings", label: "Profile & Connections", icon: Settings },
      ],
    },
    ...(user.role === "admin"
      ? [
          {
            label: "Platform Administration",
            items: [{ to: "/admin", label: "Admin Operations", icon: ShieldAlert }],
          },
        ]
      : []),
  ];

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-[#1f283a] px-5 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-sky-400 to-indigo-500 text-slate-950 shadow-md shadow-sky-500/20">
            <Activity className="h-4 w-4 stroke-[2.5]" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-slate-100">CloudPulse V2</div>
            <div className="text-[11px] text-slate-400">Multi-Tenant FinOps</div>
          </div>
        </div>
        <button
          onClick={() => setMobileOpen(false)}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-200 lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Demo Mode Toggle */}
      <div className="border-b border-[#1f283a] px-4 py-3">
        <button
          onClick={() => setDemoMode(!isDemoMode)}
          className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-xs font-medium transition ${
            isDemoMode
              ? "border-fuchsia-500/40 bg-fuchsia-500/15 text-fuchsia-200"
              : "border-[#253045] bg-[#131926] text-slate-300 hover:border-slate-500"
          }`}
        >
          <span className="flex items-center gap-2">
            <FlaskConical className="h-3.5 w-3.5 text-fuchsia-400" />
            Demo Mode
          </span>
          <span className="font-mono text-[11px]">{isDemoMode ? "ON" : "OFF"}</span>
        </button>
      </div>

      <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
        {navGroups.map((group) => (
          <div key={group.label}>
            <div className="mb-1.5 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              {group.label}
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
                      `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                        isActive
                          ? "bg-sky-500/15 text-sky-300 ring-1 ring-inset ring-sky-500/30"
                          : "text-slate-400 hover:bg-[#161d2c] hover:text-slate-100"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-[#1f283a] p-3">
        <div className="mb-2 flex items-center gap-2 rounded-lg bg-[#0d111a] px-3 py-2 text-xs text-slate-400">
          <AlertCircle className="h-3.5 w-3.5 shrink-0 text-sky-400" />
          <span>Tenant-isolated read-only STS.</span>
        </div>
        <div className="flex items-center justify-between gap-2 px-2 py-1">
          <div className="min-w-0">
            <div className="truncate text-xs font-semibold text-slate-100">{user.email || user.username}</div>
            <div className="text-[10px] uppercase tracking-wide text-slate-500">
              {user.role} &middot; {user.auth_provider === "cognito" ? "Cognito" : "Local Admin"}
            </div>
          </div>
          <button
            onClick={onLogout}
            className="inline-flex shrink-0 items-center gap-1 rounded-md px-2 py-1 text-xs text-slate-400 hover:bg-slate-800 hover:text-rose-300"
            title="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
            Exit
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#0b0e14] text-slate-100">
      <aside className="hidden w-64 shrink-0 border-r border-[#1f283a] bg-[#0e121b] lg:block">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/70" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 border-r border-[#1f283a] bg-[#0e121b]">
            {sidebarContent}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-[#1f283a] bg-[#0b0e14]/90 px-4 py-3 backdrop-blur lg:hidden">
          <button
            onClick={() => setMobileOpen(true)}
            className="inline-flex items-center gap-2 rounded-lg border border-[#232c3f] bg-[#131824] px-2.5 py-1.5 text-sm text-slate-200"
          >
            <Menu className="h-4 w-4" />
            Menu
          </button>
          <span className="text-sm font-semibold text-slate-100">CloudPulse V2</span>
          <button onClick={onLogout} className="text-xs text-slate-400 hover:text-rose-300">
            Sign out
          </button>
        </header>

        {isDemoMode && (
          <div className="border-b border-fuchsia-500/30 bg-fuchsia-950/30 px-4 py-2 text-xs text-fuchsia-200">
            <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <FlaskConical className="h-4 w-4 text-fuchsia-400" />
                <span>
                  <strong>DEMO DATA MODE ACTIVE:</strong> Displaying isolated sample AWS inventory, utilization, and billing data. No live AWS account is queried.
                </span>
              </div>
              <button
                onClick={() => setDemoMode(false)}
                className="rounded border border-fuchsia-400/40 bg-fuchsia-500/20 px-2.5 py-1 font-medium text-fuchsia-100 hover:bg-fuchsia-500/30"
              >
                Exit Demo Mode
              </button>
            </div>
          </div>
        )}

        <main className="mx-auto w-full max-w-7xl flex-1 overflow-x-hidden px-4 py-6 sm:px-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
}
