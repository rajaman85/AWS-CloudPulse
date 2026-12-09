import React from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, CloudOff, FlaskConical, Info, Link2, RefreshCw } from "lucide-react";
import type { DataOrigin, DataStatus } from "../types/api";
import { useAppSession } from "../lib/demoContext";

export function CloudPulseLogoIcon({ size = 40 }: { size?: number }) {
  return (
    <div
      style={{ width: size, height: size }}
      className="flex shrink-0 items-center justify-center rounded-xl border-2 border-[#000000] bg-[#000000] text-[#ffe17c]"
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.3"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="h-6 w-6"
      >
        <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z" />
        <path d="M8 14h2l1.5-3 2 5 1.5-2h2" />
      </svg>
    </div>
  );
}

export function formatUsd(val?: number | null, decimals = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "UNAVAILABLE";
  return `$${val.toFixed(decimals)}`;
}

export function formatBytes(bytes?: number | null): string {
  if (bytes === null || bytes === undefined) return "UNAVAILABLE";
  if (bytes === 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const idx = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / Math.pow(1024, idx)).toFixed(idx === 0 ? 0 : 2)} ${units[idx]}`;
}

export function formatDate(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString();
}

export function OriginBadge({
  origin,
  label,
}: {
  origin?: DataOrigin | "simulated" | "estimated";
  label?: string;
}) {
  const styles: Record<string, string> = {
    aws_live: "bg-[#b7c6c2]",
    aws_cached: "bg-[#ffffff]",
    demo: "bg-[#ffe17c]",
    estimated: "bg-[#ffe17c]",
    simulated: "bg-[#b7c6c2]",
    unavailable: "bg-[#f4f4f5]",
  };
  const defaults: Record<string, string> = {
    aws_live: "AWS LIVE",
    aws_cached: "AWS CACHED",
    demo: "DEMO DATA",
    estimated: "ESTIMATED",
    simulated: "SIMULATED",
    unavailable: "UNAVAILABLE",
  };
  const key = origin || "unavailable";
  return (
    <span className={`nb-badge ${styles[key] || styles.unavailable}`}>
      {label || defaults[key] || key}
    </span>
  );
}

export function ResourceStateBadge({ state }: { state: string }) {
  const norm = state.toLowerCase();
  const bg = ["running", "available", "in-use", "active", "enabled", "connected"].includes(norm)
    ? "bg-[#b7c6c2] text-[#000000]"
    : ["stopped", "disabled", "inactive", "pending", "disconnected"].includes(norm)
    ? "bg-[#ffe17c] text-[#000000]"
    : "bg-[#171e19] text-[#ffe17c]";

  return (
    <span
      className={`inline-flex items-center rounded-xl border-2 border-[#000000] px-2.5 py-0.5 font-mono text-xs font-bold uppercase shadow-[2px_2px_0px_0px_#000000] ${bg}`}
    >
      {state}
    </span>
  );
}

export function StatusBanner({
  status,
  message,
  errorCode,
  dataOrigin,
}: {
  status: DataStatus;
  message: string;
  errorCode?: string | null;
  dataOrigin?: DataOrigin;
}) {
  const { setDemoMode } = useAppSession();

  if (dataOrigin === "demo") {
    return (
      <div className="nb-card flex flex-wrap items-center justify-between gap-3 bg-[#ffe17c] px-4 py-3 text-xs font-bold text-[#000000]">
        <div className="flex items-center gap-2">
          <FlaskConical className="h-4 w-4 shrink-0" />
          <span>{message}</span>
        </div>
        <OriginBadge origin="demo" />
      </div>
    );
  }
  if (status === "ok") {
    return (
      <div className="nb-card flex flex-wrap items-center justify-between gap-3 bg-[#ffffff] px-4 py-3 text-xs font-bold text-[#000000]">
        <div className="flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{message}</span>
        </div>
        {dataOrigin && <OriginBadge origin={dataOrigin} />}
      </div>
    );
  }
  if (status === "empty") {
    return (
      <div className="nb-card flex flex-wrap items-center justify-between gap-3 bg-[#f4f4f5] px-4 py-3 text-sm font-bold text-[#000000]">
        <div className="flex items-center gap-2.5">
          <Info className="h-4 w-4 shrink-0" />
          <span>{message}</span>
        </div>
        {dataOrigin && <OriginBadge origin={dataOrigin} />}
      </div>
    );
  }
  if (status === "unavailable") {
    const needsConn = errorCode === "AwsConnectionRequired" || errorCode === "AwsConnectionDisconnected";
    return (
      <div className="nb-card-lg flex flex-wrap items-center justify-between gap-4 bg-[#ffe17c] px-5 py-4 text-sm text-[#000000]">
        <div className="flex items-start gap-3">
          <CloudOff className="mt-0.5 h-5 w-5 shrink-0" />
          <div>
            <div className="font-display text-sm font-extrabold uppercase tracking-tight">
              {needsConn ? "AWS ACCOUNT NOT CONNECTED" : `AWS DATA UNAVAILABLE${errorCode ? ` (${errorCode})` : ""}`}
            </div>
            <p className="mt-0.5 text-xs font-medium">{message}</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {needsConn && (
            <>
              <Link to="/connect-aws" className="nb-btn nb-btn-primary text-xs">
                <Link2 className="h-3.5 w-3.5" />
                CONNECT AWS ACCOUNT &rarr;
              </Link>
              <button onClick={() => setDemoMode(true)} className="nb-btn nb-btn-white text-xs">
                <FlaskConical className="h-3.5 w-3.5" />
                TRY DEMO MODE
              </button>
            </>
          )}
          <OriginBadge origin="unavailable" />
        </div>
      </div>
    );
  }
  return (
    <div className="nb-card flex items-start gap-3 bg-[#171e19] px-4 py-3.5 text-sm text-[#ffe17c]">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div>
        <div className="font-display font-extrabold uppercase">ERROR{errorCode ? ` (${errorCode})` : ""}</div>
        <p className="mt-0.5 text-xs text-[#ffffff]">{message}</p>
      </div>
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  onRefresh,
  refreshing = false,
  actions,
}: {
  title: string;
  subtitle: string;
  onRefresh?: () => void;
  refreshing?: boolean;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="font-display text-2xl font-extrabold uppercase tracking-tighter text-[#000000] sm:text-3xl">
          {title}
        </h1>
        <p className="mt-1 text-sm font-medium text-[#000000]/75">{subtitle}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2.5">
        {actions}
        {onRefresh && (
          <button onClick={onRefresh} disabled={refreshing} className="nb-btn nb-btn-yellow text-xs uppercase">
            <RefreshCw className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
            {refreshing ? "REFRESHING..." : "REFRESH AWS"}
          </button>
        )}
      </div>
    </div>
  );
}

export function LoadingState({ label = "PULSING CLOUDPULSE API..." }: { label?: string }) {
  return (
    <div className="nb-card flex min-h-[220px] flex-col items-center justify-center gap-3 p-8 text-[#000000]">
      <div className="flex h-12 w-12 items-center justify-center rounded-xl border-2 border-[#000000] bg-[#ffe17c] shadow-[4px_4px_0px_0px_#000000]">
        <RefreshCw className="h-6 w-6 animate-spin" />
      </div>
      <span className="font-display text-sm font-extrabold uppercase tracking-tight">{label}</span>
    </div>
  );
}

export function EmptyStateCard({ title, description }: { title: string; description: string }) {
  return (
    <div className="nb-card flex flex-col items-center justify-center p-10 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl border-2 border-[#000000] bg-[#b7c6c2] shadow-[4px_4px_0px_0px_#000000]">
        <Info className="h-6 w-6 text-[#000000]" />
      </div>
      <h3 className="font-display text-base font-extrabold uppercase text-[#000000]">{title}</h3>
      <p className="mt-1 max-w-md text-sm font-medium text-[#000000]/75">{description}</p>
    </div>
  );
}
