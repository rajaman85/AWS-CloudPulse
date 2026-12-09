import React from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, CloudOff, FlaskConical, Info, Link2, RefreshCw } from "lucide-react";
import type { DataOrigin, DataStatus } from "../types/api";
import { useAppSession } from "../lib/demoContext";

export function formatUsd(val?: number | null, decimals = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "Unavailable";
  return `$${val.toFixed(decimals)}`;
}

export function formatBytes(bytes?: number | null): string {
  if (bytes === null || bytes === undefined) return "Unavailable";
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
    aws_live: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
    aws_cached: "border-sky-500/30 bg-sky-500/10 text-sky-300",
    demo: "border-fuchsia-500/40 bg-fuchsia-500/15 text-fuchsia-300",
    estimated: "border-amber-500/30 bg-amber-500/10 text-amber-300",
    simulated: "border-violet-500/30 bg-violet-500/10 text-violet-300",
    unavailable: "border-slate-600/50 bg-slate-800/60 text-slate-400",
  };
  const defaults: Record<string, string> = {
    aws_live: "AWS Live",
    aws_cached: "AWS Cached",
    demo: "DEMO DATA",
    estimated: "Estimated",
    simulated: "Simulated",
    unavailable: "Unavailable",
  };
  const key = origin || "unavailable";
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${styles[key] || styles.unavailable}`}>
      {label || defaults[key] || key}
    </span>
  );
}

export function ResourceStateBadge({ state }: { state: string }) {
  const norm = state.toLowerCase();
  let cls = "border-slate-600/50 bg-slate-800 text-slate-300";
  if (["running", "available", "in-use", "active", "enabled", "connected"].includes(norm)) {
    cls = "border-emerald-500/30 bg-emerald-500/10 text-emerald-300";
  } else if (["stopped", "disabled", "inactive", "pending", "disconnected"].includes(norm)) {
    cls = "border-amber-500/30 bg-amber-500/10 text-amber-300";
  } else if (["terminated", "error", "failed", "deleting"].includes(norm)) {
    cls = "border-rose-500/30 bg-rose-500/10 text-rose-300";
  }
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-xs ${cls}`}>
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
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-fuchsia-500/30 bg-fuchsia-950/20 px-4 py-2.5 text-xs text-fuchsia-200">
        <div className="flex items-center gap-2">
          <FlaskConical className="h-4 w-4 shrink-0 text-fuchsia-400" />
          <span>{message}</span>
        </div>
        <OriginBadge origin="demo" />
      </div>
    );
  }
  if (status === "ok") {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-500/20 bg-emerald-950/20 px-4 py-2.5 text-xs text-emerald-200">
        <div className="flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
          <span>{message}</span>
        </div>
        {dataOrigin && <OriginBadge origin={dataOrigin} />}
      </div>
    );
  }
  if (status === "empty") {
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-sky-500/20 bg-sky-950/20 px-4 py-3 text-sm text-sky-200">
        <div className="flex items-center gap-2.5">
          <Info className="h-4 w-4 shrink-0 text-sky-400" />
          <span>{message}</span>
        </div>
        {dataOrigin && <OriginBadge origin={dataOrigin} />}
      </div>
    );
  }
  if (status === "unavailable") {
    const needsConn = errorCode === "AwsConnectionRequired" || errorCode === "AwsConnectionDisconnected";
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-500/30 bg-amber-950/25 px-4 py-3 text-sm text-amber-200">
        <div className="flex items-start gap-2.5">
          <CloudOff className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <div>
            <div className="font-medium">
              {needsConn ? "AWS Account Not Connected" : `AWS Data Unavailable${errorCode ? ` (${errorCode})` : ""}`}
            </div>
            <p className="mt-0.5 text-xs text-amber-200/80">{message}</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {needsConn && (
            <>
              <Link to="/connect-aws" className="cp-btn-primary px-3 py-1.5 text-xs">
                <Link2 className="h-3.5 w-3.5" />
                Connect AWS Account
              </Link>
              <button onClick={() => setDemoMode(true)} className="cp-btn-secondary px-3 py-1.5 text-xs">
                <FlaskConical className="h-3.5 w-3.5 text-fuchsia-300" />
                Try Demo Mode
              </button>
            </>
          )}
          <OriginBadge origin="unavailable" />
        </div>
      </div>
    );
  }
  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-rose-500/30 bg-rose-950/25 px-4 py-3 text-sm text-rose-200">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
      <div>
        <div className="font-medium">Error{errorCode ? ` (${errorCode})` : ""}</div>
        <p className="mt-0.5 text-xs text-rose-200/80">{message}</p>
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
        <h1 className="text-xl font-semibold tracking-tight text-slate-100 sm:text-2xl">{title}</h1>
        <p className="mt-1 text-sm text-slate-400">{subtitle}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {actions}
        {onRefresh && (
          <button onClick={onRefresh} disabled={refreshing} className="cp-btn-secondary">
            <RefreshCw className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
            {refreshing ? "Refreshing..." : "Refresh AWS"}
          </button>
        )}
      </div>
    </div>
  );
}

export function LoadingState({ label = "Querying CloudPulse API..." }: { label?: string }) {
  return (
    <div className="cp-card flex min-h-[220px] flex-col items-center justify-center gap-3 p-8 text-slate-400">
      <RefreshCw className="h-6 w-6 animate-spin text-sky-400" />
      <span className="text-sm">{label}</span>
    </div>
  );
}

export function EmptyStateCard({ title, description }: { title: string; description: string }) {
  return (
    <div className="cp-card flex flex-col items-center justify-center p-10 text-center">
      <Info className="mb-3 h-8 w-8 text-slate-500" />
      <h3 className="text-base font-medium text-slate-200">{title}</h3>
      <p className="mt-1 max-w-md text-sm text-slate-400">{description}</p>
    </div>
  );
}
