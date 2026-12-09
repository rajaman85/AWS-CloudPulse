import { useEffect, useState } from "react";
import { Lock, Unlock } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { ResourceEnvelope, S3Bucket } from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  PageHeader,
  StatusBanner,
  formatBytes,
  formatDate,
} from "../components/StatusPrimitives";

export function S3Page() {
  const { isDemoMode } = useAppSession();
  const [env, setEnv] = useState<ResourceEnvelope<S3Bucket> | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = async (forceRefresh = false) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      setEnv(await api.s3(forceRefresh, isDemoMode));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode]);

  if (loading && !env) return <LoadingState label="Discovering S3 buckets..." />;
  if (!env) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="S3 Storage"
        subtitle="Account-wide Amazon S3 buckets, security settings, and daily CloudWatch storage metrics"
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      <StatusBanner status={env.status} message={env.message} errorCode={env.error_code} dataOrigin={env.data_origin} />

      <div className="rounded-lg border border-[#232c3f] bg-[#111622] px-4 py-2.5 text-xs text-slate-400">
        Note: AWS CloudWatch publishes S3 <span className="font-mono text-slate-200">BucketSizeBytes</span> and{" "}
        <span className="font-mono text-slate-200">NumberOfObjects</span> once per day. Newly created or empty buckets may show storage as unavailable until the daily report runs.
      </div>

      {env.items.length === 0 ? (
        <EmptyStateCard title="No S3 buckets displayed" description={env.message} />
      ) : (
        <div className="cp-card overflow-x-auto">
          <table className="w-full min-w-[780px] text-left text-sm">
            <thead className="border-b border-[#232c3f] bg-[#0f1420] text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Bucket Name</th>
                <th className="px-4 py-3">Region</th>
                <th className="px-4 py-3">Storage Size</th>
                <th className="px-4 py-3">Objects</th>
                <th className="px-4 py-3">Public Access Block</th>
                <th className="px-4 py-3">Encryption / Versioning</th>
                <th className="px-4 py-3">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1e2637]">
              {env.items.map((b) => (
                <tr key={b.bucket_name} className="hover:bg-[#171e2e]/60">
                  <td className="px-4 py-3 font-mono text-sm font-medium text-slate-100">{b.bucket_name}</td>
                  <td className="px-4 py-3 font-mono text-xs text-sky-300">{b.region}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-200">{formatBytes(b.storage_bytes)}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">
                    {b.object_count !== null && b.object_count !== undefined ? b.object_count.toLocaleString() : "Unavailable"}
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {b.public_access_blocked === true ? (
                      <span className="inline-flex items-center gap-1 text-emerald-300">
                        <Lock className="h-3.5 w-3.5" /> Private (Blocked)
                      </span>
                    ) : b.public_access_blocked === false ? (
                      <span className="inline-flex items-center gap-1 text-amber-300">
                        <Unlock className="h-3.5 w-3.5" /> Review Policy
                      </span>
                    ) : (
                      <span className="text-slate-500">Unknown</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-300">
                    Enc: {b.encryption_enabled === null ? "Unknown" : b.encryption_enabled ? "On" : "Off"} &middot; Ver:{" "}
                    {b.versioning_status || "Unknown"}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(b.creation_date)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
