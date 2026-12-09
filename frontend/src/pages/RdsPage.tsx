import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Activity } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { RdsInstance, ResourceEnvelope } from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  PageHeader,
  ResourceStateBadge,
  StatusBanner,
} from "../components/StatusPrimitives";

export function RdsPage() {
  const { isDemoMode } = useAppSession();
  const [env, setEnv] = useState<ResourceEnvelope<RdsInstance> | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = async (forceRefresh = false) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      setEnv(await api.rds(forceRefresh, isDemoMode));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode]);

  if (loading && !env) return <LoadingState label="Discovering RDS databases..." />;
  if (!env) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="RDS Databases"
        subtitle={`Managed relational database instances in ${env.region}`}
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      <StatusBanner status={env.status} message={env.message} errorCode={env.error_code} dataOrigin={env.data_origin} />

      {env.items.length === 0 ? (
        <EmptyStateCard title="No RDS databases displayed" description={env.message} />
      ) : (
        <div className="cp-card overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="border-b border-[#232c3f] bg-[#0f1420] text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">DB Identifier</th>
                <th className="px-4 py-3">Engine</th>
                <th className="px-4 py-3">Class</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Storage</th>
                <th className="px-4 py-3">Multi-AZ</th>
                <th className="px-4 py-3">Metrics</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1e2637]">
              {env.items.map((db) => (
                <tr key={db.db_identifier} className="hover:bg-[#171e2e]/60">
                  <td className="px-4 py-3 font-mono text-xs font-medium text-slate-100">{db.db_identifier}</td>
                  <td className="px-4 py-3 text-xs text-slate-200">
                    {db.engine} {db.engine_version || ""}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-sky-300">{db.instance_class}</td>
                  <td className="px-4 py-3">
                    <ResourceStateBadge state={db.status} />
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">
                    {db.allocated_storage_gb ?? "—"} GiB ({db.storage_type || "—"})
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-300">{db.multi_az ? "Yes" : "No"}</td>
                  <td className="px-4 py-3">
                    <Link
                      to={`/utilization?type=rds&id=${encodeURIComponent(db.db_identifier)}`}
                      className="inline-flex items-center gap-1 rounded-md border border-sky-500/30 bg-sky-500/10 px-2.5 py-1 text-xs text-sky-300 hover:bg-sky-500/20"
                    >
                      <Activity className="h-3.5 w-3.5" />
                      Charts
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
