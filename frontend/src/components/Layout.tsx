import React, { useEffect, useRef, useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Bell,
  Check,
  ChevronDown,
  FlaskConical,
  Globe,
  Link2,
  LogOut,
  Menu,
  Package,
  Search,
  ShieldAlert,
  User,
  X,
} from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { NotificationFeed } from "../types/api";
import { CloudPulseLogoIcon, formatDate } from "./StatusPrimitives";

const REGION_OPTIONS = [
  { code: "ap-south-1", label: "ap-south-1 (Mumbai)" },
  { code: "us-east-1", label: "us-east-1 (N. Virginia)" },
  { code: "us-west-2", label: "us-west-2 (Oregon)" },
  { code: "eu-west-1", label: "eu-west-1 (Ireland)" },
  { code: "ap-southeast-1", label: "ap-southeast-1 (Singapore)" },
];

export function Layout({
  onLogout,
  children,
}: {
  onLogout: () => void;
  children: React.ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [regionOpen, setRegionOpen] = useState(false);
  const [acctOpen, setAcctOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifFeed, setNotifFeed] = useState<NotificationFeed | null>(null);
  const notifRef = useRef<HTMLDivElement | null>(null);
  const { user, isDemoMode, setDemoMode, connectionStatus, refreshConnectionStatus, globalSearch, setGlobalSearch } =
    useAppSession();
  const navigate = useNavigate();

  const loadNotifications = async () => {
    try {
      setNotifFeed(await api.guardianNotifications());
    } catch {
      // ignore if endpoint unavailable briefly
    }
  };

  useEffect(() => {
    loadNotifications();
  }, [isDemoMode]);

  useEffect(() => {
    if (!notifOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [notifOpen]);

  const activeRegionCode = connectionStatus?.region || "ap-south-1";
  const activeRegionLabel =
    REGION_OPTIONS.find((r) => r.code === activeRegionCode)?.label || `${activeRegionCode}`;

  const navItems = [
    { to: "/dashboard", label: "⚡ PULSE OVERVIEW" },
    { to: "/resources", label: "🔍 RESOURCE DISCOVERY" },
    { to: "/costs", label: "💰 COST EXPLORER" },
    { to: "/recommendations", label: "💡 RECOMMENDATIONS" },
    { to: "/architecture-twin", label: "📐 ARCHITECTURE TWIN" },
    { to: "/bill-detective", label: "🕵️ BILL DETECTIVE" },
    { to: "/budgets", label: "🛡️ BUDGET GUARDIAN" },
    { to: "/simulator", label: "📊 COST SIMULATOR" },
    { to: "/connect-aws", label: "🔗 AWS CONNECTIONS" },
    { to: "/settings", label: "⚙️ SETTINGS" },
    ...(user.role === "admin" ? [{ to: "/admin", label: "🛡️ ADMIN OPERATIONS" }] : []),
  ];

  const handleGlobalSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    navigate(`/resources${globalSearch.trim() ? `?q=${encodeURIComponent(globalSearch.trim())}` : ""}`);
    setMobileOpen(false);
  };

  const handleRegionSelect = async (code: string) => {
    setRegionOpen(false);
    if (!connectionStatus?.connected) {
      navigate("/connect-aws");
      return;
    }
    try {
      await api.updateSettings({ aws_region: code });
      await refreshConnectionStatus();
      navigate(0);
    } catch {
      // ignore if unconnected
    }
  };

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#171e19] text-[#b7c6c2]">
      <div className="flex items-center justify-between border-b-2 border-[#000000] px-5 py-4 lg:hidden">
        <div className="flex items-center gap-2.5">
          <CloudPulseLogoIcon size={36} />
          <span className="font-display text-lg font-extrabold uppercase tracking-tighter text-[#ffe17c]">
            CLOUDPULSE
          </span>
        </div>
        <button
          onClick={() => setMobileOpen(false)}
          className="rounded-xl border-2 border-[#000000] bg-[#ffe17c] p-1 text-[#000000]"
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 space-y-2.5 overflow-y-auto px-4 py-5">
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `block rounded-xl px-3.5 py-2.5 font-sans text-xs font-bold uppercase tracking-wide transition ${
                isActive
                  ? "border-2 border-[#000000] bg-[#b7c6c2] text-[#000000] shadow-[4px_4px_0px_0px_#ffe17c]"
                  : "border-2 border-transparent text-[#b7c6c2] hover:text-[#ffe17c]"
              }`
            }
          >
            {item.label}
          </NavLink>
        ))}

        {/* Demo Mode Mechanical Toggle */}
        <div className="pt-3">
          <button
            type="button"
            onClick={() => setDemoMode(!isDemoMode)}
            className={`flex w-full items-center justify-between rounded-xl border-2 border-[#000000] px-3.5 py-2.5 text-xs font-bold uppercase transition ${
              isDemoMode
                ? "bg-[#ffe17c] text-[#000000] shadow-[4px_4px_0px_0px_#b7c6c2]"
                : "bg-[#000000] text-[#b7c6c2] hover:text-[#ffe17c]"
            }`}
          >
            <span className="flex items-center gap-2">
              <FlaskConical className="h-4 w-4" />
              DEMO MODE
            </span>
            <span className="font-mono">{isDemoMode ? "ON" : "OFF"}</span>
          </button>
        </div>
      </nav>

      {/* Bottom Sidebar STS Status Box */}
      <div className="space-y-3 border-t-2 border-[#000000] p-4">
        <div className="rounded-xl border-2 border-[#000000] bg-[#ffe17c] p-3 text-[#000000] shadow-[4px_4px_0px_0px_#000000]">
          <div className="font-display text-xs font-extrabold uppercase tracking-tight">
            STS SESSION:{" "}
            {isDemoMode
              ? "DEMO SANDBOX"
              : connectionStatus?.connected
              ? "ACTIVE"
              : "NOT CONNECTED"}
          </div>
          <div className="mt-1 font-mono text-[11px] font-medium text-[#000000]/80">
            {isDemoMode
              ? "Sample dataset active"
              : connectionStatus?.last_verified_at
              ? `Sync: ${formatDate(connectionStatus.last_verified_at)}`
              : "Connect IAM Role via STS"}
          </div>
        </div>

        <button
          onClick={onLogout}
          className="nb-btn nb-btn-white w-full justify-between text-xs uppercase"
        >
          <span className="truncate">{user.email || user.username}</span>
          <span className="inline-flex items-center gap-1">
            <LogOut className="h-3.5 w-3.5" /> EXIT
          </span>
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen flex-col bg-[#f4f4f5] text-[#000000]">
      {/* Persistent Top Navigation Bar */}
      <header className="sticky top-0 z-40 flex h-16 items-center justify-between gap-3 border-b-2 border-[#000000] bg-[#ffe17c] px-4 lg:px-6">
        {/* Left: Brand */}
        <div className="flex items-center gap-3">
          <button
            onClick={() => setMobileOpen(true)}
            className="nb-btn nb-btn-white px-2.5 py-2 lg:hidden"
            aria-label="Open menu"
          >
            <Menu className="h-4 w-4" />
          </button>
          <NavLink to="/dashboard" className="flex items-center gap-2.5">
            <CloudPulseLogoIcon size={40} />
            <div className="hidden sm:block">
              <div className="font-display text-xl font-extrabold uppercase leading-none tracking-tighter text-[#000000]">
                CLOUDPULSE
              </div>
              <div className="font-sans text-[10px] font-bold uppercase tracking-wider text-[#000000]/75">
                AWS RESOURCE INTELLIGENCE
              </div>
            </div>
          </NavLink>
        </div>

        {/* Center: Global Resource Search */}
        <form onSubmit={handleGlobalSearchSubmit} className="hidden max-w-md flex-1 md:block">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#000000]" />
            <input
              type="text"
              value={globalSearch}
              onChange={(e) => setGlobalSearch(e.target.value)}
              placeholder="Search EC2, S3, RDS, ARNs..."
              className="nb-input py-1.5 pl-9 pr-3 font-mono text-xs"
            />
          </div>
        </form>

        {/* Right Controls */}
        <div className="flex items-center gap-2">
          {/* Region Switcher Pill */}
          <div className="relative hidden sm:block">
            <button
              type="button"
              onClick={() => {
                setRegionOpen(!regionOpen);
                setAcctOpen(false);
              }}
              className="nb-btn nb-btn-white px-3 py-1.5 text-xs"
            >
              <Globe className="h-3.5 w-3.5" />
              <span className="font-mono">{activeRegionLabel}</span>
              <ChevronDown className="h-3.5 w-3.5" />
            </button>
            {regionOpen && (
              <div className="nb-card absolute right-0 mt-2 w-56 p-1.5">
                {REGION_OPTIONS.map((r) => (
                  <button
                    key={r.code}
                    type="button"
                    onClick={() => handleRegionSelect(r.code)}
                    className={`block w-full rounded-lg px-3 py-1.5 text-left font-mono text-xs font-medium ${
                      r.code === activeRegionCode
                        ? "bg-[#ffe17c] font-bold text-[#000000]"
                        : "hover:bg-[#f4f4f5]"
                    }`}
                  >
                    {r.label}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* AWS Account Switcher Pill */}
          <div className="relative hidden xl:block">
            <button
              type="button"
              onClick={() => {
                setAcctOpen(!acctOpen);
                setRegionOpen(false);
              }}
              className="nb-btn nb-btn-white px-3 py-1.5 text-xs"
            >
              <Package className="h-3.5 w-3.5" />
              <span className="font-mono">
                {isDemoMode
                  ? "DEMO SANDBOX"
                  : connectionStatus?.connected
                  ? `AWS (${connectionStatus.account_id_masked})`
                  : "NO AWS ACCOUNT"}
              </span>
              <ChevronDown className="h-3.5 w-3.5" />
            </button>
            {acctOpen && (
              <div className="nb-card absolute right-0 mt-2 w-60 space-y-1 p-2 text-xs">
                <button
                  type="button"
                  onClick={() => {
                    setAcctOpen(false);
                    navigate("/connect-aws");
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-3 py-2 font-bold hover:bg-[#ffe17c]"
                >
                  <Link2 className="h-3.5 w-3.5" />
                  CONNECT / SWITCH AWS ACCOUNT
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDemoMode(!isDemoMode);
                    setAcctOpen(false);
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-3 py-2 font-bold hover:bg-[#b7c6c2]"
                >
                  <FlaskConical className="h-3.5 w-3.5" />
                  {isDemoMode ? "EXIT DEMO MODE" : "ENABLE DEMO MODE"}
                </button>
              </div>
            )}
          </div>

          {/* Notification Bell with Real Budget Guardian Feed */}
          <div ref={notifRef} className="relative">
            <button
              type="button"
              onClick={() => {
                const next = !notifOpen;
                setNotifOpen(next);
                setRegionOpen(false);
                setAcctOpen(false);
                if (next) loadNotifications();
              }}
              className="nb-btn nb-btn-white relative px-2.5 py-2"
              title="Notifications"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {(notifFeed?.unread_count ?? 0) > 0 && (
                <span className="absolute -right-1.5 -top-1.5 flex h-5 min-w-[20px] items-center justify-center rounded-md border-2 border-[#000000] bg-[#ffe17c] px-1 font-mono text-[10px] font-bold">
                  {notifFeed?.unread_count}
                </span>
              )}
            </button>
            {notifOpen && (
              <div className="nb-card-lg absolute right-0 mt-2 w-80 space-y-2 p-3 text-xs">
                <div className="flex items-center justify-between border-b-2 border-[#000000] pb-2">
                  <span className="font-display text-sm font-extrabold uppercase">NOTIFICATIONS ({notifFeed?.unread_count ?? 0})</span>
                  {(notifFeed?.unread_count ?? 0) > 0 && (
                    <button
                      type="button"
                      onClick={async () => {
                        await api.guardianMarkAllNotificationsRead();
                        await loadNotifications();
                      }}
                      className="font-bold underline"
                    >
                      MARK ALL READ
                    </button>
                  )}
                </div>
                {!notifFeed || notifFeed.items.length === 0 ? (
                  <div className="py-4 text-center font-bold text-[#000000]/70">
                    No notifications.
                  </div>
                ) : (
                  <div className="max-h-64 space-y-2 overflow-y-auto">
                    {notifFeed.items.slice(0, 6).map((n) => (
                      <div
                        key={n.id}
                        className={`rounded-xl border-2 border-[#000000] p-2.5 ${
                          n.is_read ? "bg-[#f4f4f5]" : "bg-[#ffe17c]"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="font-bold">{n.title}</div>
                          {!n.is_read && (
                            <button
                              type="button"
                              onClick={async () => {
                                await api.guardianMarkNotificationRead(n.id);
                                await loadNotifications();
                              }}
                              className="rounded border-2 border-[#000000] bg-[#ffffff] p-0.5"
                              title="Mark read"
                            >
                              <Check className="h-3 w-3" />
                            </button>
                          )}
                        </div>
                        <div className="mt-1 text-[11px] font-medium">{n.message}</div>
                      </div>
                    ))}
                  </div>
                )}
                <button
                  type="button"
                  onClick={() => {
                    setNotifOpen(false);
                    navigate("/budgets");
                  }}
                  className="nb-btn nb-btn-primary w-full py-1.5 text-[11px] uppercase"
                >
                  OPEN BUDGET GUARDIAN →
                </button>
              </div>
            )}
          </div>

          {/* User Profile Pill */}
          <button
            type="button"
            onClick={() => navigate(user.role === "admin" ? "/admin" : "/settings")}
            className="nb-btn nb-btn-sage px-3 py-1.5 text-xs uppercase"
            title="Profile & Settings"
          >
            {user.role === "admin" ? <ShieldAlert className="h-3.5 w-3.5" /> : <User className="h-3.5 w-3.5" />}
            <span className="hidden max-w-[120px] truncate md:inline">{user.email || user.username}</span>
          </button>
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        {/* Desktop Sidebar */}
        <aside className="hidden w-64 shrink-0 border-r-2 border-[#000000] bg-[#171e19] lg:block">
          <div className="sticky top-16 h-[calc(100vh-4rem)]">{sidebarContent}</div>
        </aside>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <div className="fixed inset-0 bg-[#000000]/75" onClick={() => setMobileOpen(false)} />
            <aside className="relative z-10 w-64 border-r-2 border-[#000000] bg-[#171e19]">
              {sidebarContent}
            </aside>
          </div>
        )}

        <div className="flex min-w-0 flex-1 flex-col">
          {isDemoMode && (
            <div className="nb-dots-yellow border-b-2 border-[#000000] px-4 py-2 text-xs text-[#000000]">
              <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-bold">
                  <FlaskConical className="h-4 w-4" />
                  <span>
                    DEMO DATA MODE ACTIVE: EXPLORING ISOLATED SAMPLE DATA (NOT LIVE AWS).
                  </span>
                </div>
                <button onClick={() => setDemoMode(false)} className="nb-btn nb-btn-white px-3 py-1 text-xs uppercase">
                  EXIT DEMO MODE
                </button>
              </div>
            </div>
          )}

          <main className="mx-auto w-full max-w-7xl flex-1 overflow-x-hidden px-4 py-6 sm:px-6 lg:px-8">
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
