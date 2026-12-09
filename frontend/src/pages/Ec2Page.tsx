import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Activity } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { Ec2Instance, ResourceEnvelope } from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  PageHeader,
  ResourceStateBadge,
  StatusBanner,
  formatDate,
} from "../components/StatusPrimitives";

export function Ec2Page() {
  const { isDemoMode } = useAppSession();
  const [env, setEnv] = useState<ResourceEnvelope<Ec2Instance> | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = async (forceRefresh = false) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      setEnv(await api.ec2(forceRefresh, isDemoMode));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode]);

  if (loading && !env) return <LoadingState label="Discovering EC2 instances..." />;
  if (!env) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="EC2 Instances"
        subtitle={`Discovered compute instances and 1-hour average CloudWatch CPU in ${env.region}`}
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      <StatusBanner status={env.status} message={env.message} errorCode={env.error_code} dataOrigin={env.data_origin} />

      {env.items.length === 0 ? (
        <EmptyStateCard title="No EC2 instances displayed" description={env.message} />
      ) : (
        <div className="cp-card overflow-x-auto">
          <table className="w-full min-w-[820px] text-left text-sm">
            <thead className="border-b border-[#232c3f] bg-[#0f1420] text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Instance</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">State</th>
                <th className="px-4 py-3">AZ</th>
                <th className="px-4 py-3">Public / Private IP</th>
                <th className="px-4 py-3">CPU (1h Avg)</th>
                <th className="px-4 py-3">Launch Time</th>
                <th className="px-4 py-3">Metrics</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1e2637]">
              {env.items.map((inst) => (
                <tr key={inst.instance_id} className="hover:bg-[#171e2e]/60">
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-100">{inst.name || "Unnamed"}</div>
                    <div className="font-mono text-xs text-slate-400">{inst.instance_id}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-sky-300">{inst.instance_type}</td>
                  <td className="px-4 py-3">
                    <ResourceStateBadge state={inst.state} />
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">{inst.availability_zone}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">
                    <div>{inst.public_ip || "—"}</div>
                    <div className="text-slate-500">{inst.private_ip || "—"}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">
                    {inst.cpu_utilization_avg !== null && inst.cpu_utilization_avg !== undefined ? (
                      <span className="text-emerald-300">{inst.cpu_utilization_avg.toFixed(2)}%</span>
                    ) : (
                      <span className="text-slate-500" title={inst.cpu_note || ""}>
                        Unavailable
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(inst.launch_time)}</td>
                  <td className="px-4 py-3">
                    <Link
                      to={`/utilization?type=ec2&id=${encodeURIComponent(inst.instance_id)}`}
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
