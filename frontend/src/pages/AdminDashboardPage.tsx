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

  if (loading && !data) return <LoadingState label="LOADING ADMIN OPERATIONS..." />;
  if (error) return <StatusBanner status="error" message={error} />;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="ADMIN OPERATIONS"
        subtitle="Platform operational metrics, system health, and security audit logs."
        onRefresh={load}
        refreshing={loading}
      />

      <div className="nb-card flex items-start gap-2.5 bg-[#ffe17c] px-4 py-3 text-xs font-bold">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
        <span>{data.privacy_notice}</span>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="nb-card p-4">
          <div className="flex items-center justify-between text-xs font-bold uppercase">
            <span>TOTAL USERS</span>
            <Users className="h-4 w-4" />
          </div>
          <div className="mt-2 font-display text-3xl font-extrabold">{data.user_stats.total_registered_users}</div>
          <div className="mt-1 font-mono text-[11px] font-bold">
            ACTIVE: {data.user_stats.active_users} &middot; PENDING: {data.user_stats.pending_verification_users}
          </div>
        </div>

        <div className="nb-card bg-[#b7c6c2] p-4">
          <div className="text-xs font-bold uppercase">CONNECTED AWS</div>
          <div className="mt-2 font-display text-3xl font-extrabold">{data.connection_stats.connected_aws_accounts}</div>
          <div className="mt-1 font-mono text-[11px] font-bold">
            DISCONNECTED: {data.connection_stats.disconnected_accounts}
          </div>
        </div>

        <div className="nb-card bg-[#ffe17c] p-4">
          <div className="text-xs font-bold uppercase">STS / CONN FAILURES</div>
          <div className="mt-2 font-display text-3xl font-extrabold">
            {data.connection_stats.failed_connections} / {data.connection_stats.failed_assume_role_events}
          </div>
          <div className="mt-1 font-mono text-[11px] font-bold">FAILED CONNS / ASSUMEROLE</div>
        </div>

        <div className="nb-card p-4">
          <div className="flex items-center justify-between text-xs font-bold uppercase">
            <span>USAGE STATS</span>
            <Activity className="h-4 w-4" />
          </div>
          <div className="mt-2 font-display text-3xl font-extrabold">{data.usage_stats.successful_logins}</div>
          <div className="mt-1 font-mono text-[11px] font-bold">
            LOGINS &middot; {data.usage_stats.manual_resource_refreshes} REFRESHES
          </div>
        </div>
      </div>

      {/* System Health */}
      <div className="nb-card p-5">
        <h2 className="mb-3 font-display text-base font-extrabold uppercase">SYSTEM HEALTH</h2>
        <div className="grid grid-cols-1 gap-3 font-mono text-xs font-bold sm:grid-cols-3">
          <div>
            API / DB: {data.system_health.api_status.toUpperCase()} / {data.system_health.database_status.toUpperCase()}
          </div>
          <div>COGNITO: {data.system_health.cognito_configured ? "ENABLED" : "DISABLED"}</div>
          <div>ENV: {data.system_health.environment.toUpperCase()}</div>
          <div className="sm:col-span-3">PLATFORM ROLE: {data.system_health.platform_role_arn}</div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="nb-card-lg p-5">
          <h2 className="mb-3 font-display text-base font-extrabold uppercase">RECENT AUDIT LOGS</h2>
          <div className="max-h-80 divide-y-2 divide-[#000000] overflow-y-auto text-xs">
            {data.recent_audit_logs.map((row) => (
              <div key={row.id} className="py-2.5">
                <div className="flex items-center justify-between font-mono font-bold">
                  <span>{row.action}</span>
                  <span className="nb-badge bg-[#b7c6c2]">{row.status}</span>
                </div>
                <div className="mt-1 font-medium">{row.detail}</div>
                <div className="mt-0.5 font-mono text-[11px] text-[#000000]/70">
                  {row.actor} &middot; {formatDate(row.created_at)}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="nb-card-lg p-5">
          <h2 className="mb-3 font-display text-base font-extrabold uppercase">APPLICATION LOGS (TAIL)</h2>
          <pre className="max-h-80 overflow-auto rounded-xl border-2 border-[#000000] bg-[#171e19] p-3.5 font-mono text-[11px] text-[#ffe17c]">
            {data.recent_application_logs.length > 0
              ? data.recent_application_logs.join("\n")
              : "No log lines recorded yet."}
          </pre>
        </div>
      </div>
    </div>
  );
}
