import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { EbsVolume, ResourceEnvelope } from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  PageHeader,
  ResourceStateBadge,
  StatusBanner,
} from "../components/StatusPrimitives";

export function EbsPage() {
  const { isDemoMode } = useAppSession();
  const [env, setEnv] = useState<ResourceEnvelope<EbsVolume> | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = async (forceRefresh = false) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      setEnv(await api.ebs(forceRefresh, isDemoMode));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode]);

  if (loading && !env) return <LoadingState label="Discovering EBS volumes..." />;
  if (!env) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="EBS Volumes"
        subtitle={`Block storage volumes, attachment status, encryption, and snapshots in ${env.region}`}
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      <StatusBanner status={env.status} message={env.message} errorCode={env.error_code} dataOrigin={env.data_origin} />

      {env.items.length === 0 ? (
        <EmptyStateCard title="No EBS volumes displayed" description={env.message} />
      ) : (
        <div className="cp-card overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="border-b border-[#232c3f] bg-[#0f1420] text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Volume ID</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Size</th>
                <th className="px-4 py-3">State</th>
                <th className="px-4 py-3">AZ</th>
                <th className="px-4 py-3">Attachment</th>
                <th className="px-4 py-3">Snapshots</th>
                <th className="px-4 py-3">Encrypted</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1e2637]">
              {env.items.map((v) => (
                <tr key={v.volume_id} className="hover:bg-[#171e2e]/60">
                  <td className="px-4 py-3 font-mono text-xs font-medium text-slate-100">{v.volume_id}</td>
                  <td className="px-4 py-3 font-mono text-xs text-sky-300">{v.volume_type}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-200">{v.size_gb} GiB</td>
                  <td className="px-4 py-3">
                    <ResourceStateBadge state={v.state} />
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">{v.availability_zone}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">
                    {v.attached_instance_id ? `${v.attached_instance_id} (${v.attachment_state})` : "Unattached"}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">
                    {v.snapshot_count} {v.latest_snapshot_id ? `(${v.latest_snapshot_id})` : ""}
                  </td>
                  <td className="px-4 py-3 text-xs">
                    <span className={v.encrypted ? "text-emerald-300" : "text-amber-300"}>
                      {v.encrypted ? "Encrypted" : "Unencrypted"}
                    </span>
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
