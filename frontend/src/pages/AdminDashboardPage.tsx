import { useEffect, useState } from "react";
import { Activity, ShieldAlert, Users } from "lucide-react";
import { api } from "../lib/api";
import type { AdminDashboardResponse } from "../types/api";
import { LoadingState, PageHeader, StatusBanner, formatDate } from "../components/StatusPrimitives";

export function AdminDashboardPage() {
  const [data, setData] = useState<AdminDashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await api.adminDashboard());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load admin dashboard.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (loading && !data) return <LoadingState label="Loading platform operational telemetry..." />;
  if (error) return <StatusBanner status="error" message={error} />;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Platform Administrator Operations"
        subtitle="Operational metrics, system health, and security audit logs across CloudPulse."
        onRefresh={load}
        refreshing={loading}
      />

      <div className="flex items-start gap-2.5 rounded-lg border border-sky-500/30 bg-sky-950/20 px-4 py-3 text-xs text-sky-200">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
        <span>{data.privacy_notice}</span>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="cp-card p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Total Registered Users</span>
            <Users className="h-4 w-4 text-sky-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-slate-100">
            {data.user_stats.total_registered_users}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            Active: {data.user_stats.active_users} &middot; Pending: {data.user_stats.pending_verification_users}
          </div>
        </div>

        <div className="cp-card p-4">
          <div className="text-xs text-slate-400">Connected AWS Accounts</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-emerald-400">
            {data.connection_stats.connected_aws_accounts}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            Disconnected: {data.connection_stats.disconnected_accounts}
          </div>
        </div>

        <div className="cp-card p-4">
          <div className="text-xs text-slate-400">Connection / AssumeRole Failures</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-amber-400">
            {data.connection_stats.failed_connections} / {data.connection_stats.failed_assume_role_events}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">Failed conns / STS events</div>
        </div>

        <div className="cp-card p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Usage Stats</span>
            <Activity className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-slate-100">
            {data.usage_stats.successful_logins}
          </div>
          <div className="mt-1 text-[11px] text-slate-500">
            Logins &middot; {data.usage_stats.manual_resource_refreshes} refreshes
          </div>
        </div>
      </div>

      {/* System Health */}
      <div className="cp-card p-5">
        <h2 className="mb-3 text-sm font-semibold text-slate-100">System Health</h2>
        <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
          <div>
            API / Database:{" "}
            <span className="font-mono text-emerald-300">
              {data.system_health.api_status} / {data.system_health.database_status}
            </span>
          </div>
          <div>
            Cognito Configured:{" "}
            <span className="font-mono text-slate-200">
              {data.system_health.cognito_configured ? "Yes" : "No"}
            </span>
          </div>
          <div>
            Environment: <span className="font-mono text-slate-200">{data.system_health.environment}</span>
          </div>
          <div className="sm:col-span-3">
            Platform EC2 Role ARN: <span className="font-mono text-sky-300">{data.system_health.platform_role_arn}</span>
          </div>
        </div>
      </div>

      {/* Audit Logs & App Logs */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="cp-card p-5">
          <h2 className="mb-3 text-sm font-semibold text-slate-100">Recent Security &amp; Audit Logs</h2>
          <div className="max-h-80 divide-y divide-[#1e2637] overflow-y-auto text-xs">
            {data.recent_audit_logs.map((row) => (
              <div key={row.id} className="py-2">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-sky-300">{row.action}</span>
                  <span className={row.status === "success" ? "text-emerald-300" : "text-rose-300"}>
                    {row.status}
                  </span>
                </div>
                <div className="mt-0.5 text-slate-300">{row.detail}</div>
                <div className="mt-0.5 text-[11px] text-slate-500">
                  Actor: {row.actor} &middot; {formatDate(row.created_at)}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="cp-card p-5">
          <h2 className="mb-3 text-sm font-semibold text-slate-100">Application Logs (Tail)</h2>
          <pre className="max-h-80 overflow-auto rounded-lg bg-[#0a0d13] p-3 font-mono text-[11px] text-slate-300">
            {data.recent_application_logs.length > 0
              ? data.recent_application_logs.join("\n")
              : "No log lines recorded yet."}
          </pre>
        </div>
      </div>
    </div>
  );
}
