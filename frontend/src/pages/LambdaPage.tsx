import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Activity } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { LambdaFunction, ResourceEnvelope } from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  PageHeader,
  StatusBanner,
  formatBytes,
  formatDate,
} from "../components/StatusPrimitives";

export function LambdaPage() {
  const { isDemoMode } = useAppSession();
  const [env, setEnv] = useState<ResourceEnvelope<LambdaFunction> | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = async (forceRefresh = false) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      setEnv(await api.lambda(forceRefresh, isDemoMode));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode]);

  if (loading && !env) return <LoadingState label="Discovering Lambda functions..." />;
  if (!env) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Lambda Functions"
        subtitle={`Serverless functions, runtimes, memory allocation, and timeouts in ${env.region}`}
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      <StatusBanner status={env.status} message={env.message} errorCode={env.error_code} dataOrigin={env.data_origin} />

      {env.items.length === 0 ? (
        <EmptyStateCard title="No Lambda functions displayed" description={env.message} />
      ) : (
        <div className="cp-card overflow-x-auto">
          <table className="w-full min-w-[740px] text-left text-sm">
            <thead className="border-b border-[#232c3f] bg-[#0f1420] text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Function Name</th>
                <th className="px-4 py-3">Runtime</th>
                <th className="px-4 py-3">Memory</th>
                <th className="px-4 py-3">Timeout</th>
                <th className="px-4 py-3">Code Size</th>
                <th className="px-4 py-3">Last Modified</th>
                <th className="px-4 py-3">Metrics</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1e2637]">
              {env.items.map((fn) => (
                <tr key={fn.function_name} className="hover:bg-[#171e2e]/60">
                  <td className="px-4 py-3 font-mono text-xs font-medium text-slate-100">{fn.function_name}</td>
                  <td className="px-4 py-3 font-mono text-xs text-sky-300">{fn.runtime || "Container/Custom"}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-200">{fn.memory_mb ?? "—"} MB</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">{fn.timeout_seconds ?? "—"} s</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-400">{formatBytes(fn.code_size_bytes)}</td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(fn.last_modified)}</td>
                  <td className="px-4 py-3">
                    <Link
                      to={`/utilization?type=lambda&id=${encodeURIComponent(fn.function_name)}`}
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
