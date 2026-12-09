import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertCircle } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { ResourceMetricsResponse } from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  OriginBadge,
  PageHeader,
  StatusBanner,
} from "../components/StatusPrimitives";

const TIME_RANGES = ["1h", "24h", "7d", "30d"] as const;

export function UtilizationPage() {
  const { isDemoMode } = useAppSession();
  const [searchParams] = useSearchParams();
  const [resourceType, setResourceType] = useState(searchParams.get("type") || "ec2");
  const [resourceId, setResourceId] = useState(searchParams.get("id") || "");
  const [timeRange, setTimeRange] = useState<string>("24h");
  const [discoveredIds, setDiscoveredIds] = useState<string[]>([]);
  const [metrics, setMetrics] = useState<ResourceMetricsResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const loadCandidates = async (rtype: string) => {
    try {
      let ids: string[] = [];
      if (rtype === "ec2") {
        const res = await api.ec2(false, isDemoMode);
        ids = res.items.map((i) => i.instance_id);
      } else if (rtype === "rds") {
        const res = await api.rds(false, isDemoMode);
        ids = res.items.map((i) => i.db_identifier);
      } else if (rtype === "lambda") {
        const res = await api.lambda(false, isDemoMode);
        ids = res.items.map((i) => i.function_name);
      } else if (rtype === "s3") {
        const res = await api.s3(false, isDemoMode);
        ids = res.items.map((i) => i.bucket_name);
      }
      setDiscoveredIds(ids);
      if (!searchParams.get("id") && ids.length > 0) {
        setResourceId(ids[0]);
      }
    } catch {
      setDiscoveredIds([]);
    }
  };

  useEffect(() => {
    loadCandidates(resourceType);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resourceType, isDemoMode]);

  const fetchMetrics = async (forceRefresh = false) => {
    if (!resourceId.trim()) return;
    setLoading(true);
    try {
      const res = await api.metrics(resourceType, resourceId.trim(), timeRange, forceRefresh, isDemoMode);
      setMetrics(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (resourceId.trim()) {
      fetchMetrics(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resourceType, resourceId, timeRange, isDemoMode]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Resource Utilization (CloudWatch)"
        subtitle="Historical telemetry across 1h, 24h, 7d, and 30d windows. Memory/disk require CloudWatch Agent."
        onRefresh={() => fetchMetrics(true)}
        refreshing={loading}
      />

      <div className="cp-card grid grid-cols-1 gap-3 p-4 sm:grid-cols-4">
        <div>
          <label className="mb-1 block text-xs text-slate-400">Resource Type</label>
          <select
            value={resourceType}
            onChange={(e) => {
              setResourceType(e.target.value);
              setResourceId("");
              setMetrics(null);
            }}
            className="cp-input"
          >
            <option value="ec2">EC2 Instance</option>
            <option value="rds">RDS Database</option>
            <option value="lambda">Lambda Function</option>
            <option value="s3">S3 Bucket</option>
          </select>
        </div>

        <div className="sm:col-span-2">
          <label className="mb-1 block text-xs text-slate-400">Resource Identifier</label>
          {discoveredIds.length > 0 ? (
            <select value={resourceId} onChange={(e) => setResourceId(e.target.value)} className="cp-input font-mono">
              {discoveredIds.map((id) => (
                <option key={id} value={id}>
                  {id}
                </option>
              ))}
            </select>
          ) : (
            <input
              type="text"
              value={resourceId}
              onChange={(e) => setResourceId(e.target.value)}
              placeholder={`Enter ${resourceType.toUpperCase()} ID or discover resources first`}
              className="cp-input font-mono"
            />
          )}
        </div>

        <div>
          <label className="mb-1 block text-xs text-slate-400">Time Range</label>
          <div className="grid grid-cols-4 gap-1">
            {TIME_RANGES.map((r) => (
              <button
                key={r}
                onClick={() => setTimeRange(r)}
                className={`rounded-lg border px-2 py-2 text-xs font-medium transition ${
                  timeRange === r
                    ? "border-sky-500 bg-sky-500/20 text-sky-300"
                    : "border-[#283349] bg-[#0d111a] text-slate-400 hover:text-slate-200"
                }`}
              >
                {r}
              </button>
            ))}
          </div>
        </div>
      </div>

      {!resourceId.trim() ? (
        <EmptyStateCard
          title="No resource selected"
          description="Select a discovered resource above (or enter an ID) to inspect historical CloudWatch metrics."
        />
      ) : loading && !metrics ? (
        <LoadingState label={`Fetching CloudWatch metrics for ${resourceId}...`} />
      ) : metrics ? (
        <div className="space-y-4">
          <StatusBanner
            status={metrics.status}
            message={metrics.message}
            errorCode={metrics.error_code}
            dataOrigin={metrics.data_origin}
          />

          {metrics.limitations.map((lim, i) => (
            <div key={i} className="flex items-start gap-2 rounded-lg border border-[#232c3f] bg-[#111622] px-4 py-2.5 text-xs text-slate-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
              <span>{lim}</span>
            </div>
          ))}

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {metrics.series.map((s) => (
              <div key={s.metric_name} className="cp-card p-5">
                <div className="mb-3 flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-100">{s.label}</h3>
                    <div className="font-mono text-[11px] text-slate-500">
                      {s.metric_name} &middot; {s.stat} ({s.unit})
                    </div>
                  </div>
                  <OriginBadge origin={s.available ? metrics.data_origin : "unavailable"} />
                </div>

                {s.available && s.datapoints.length > 0 ? (
                  <>
                    <div className="mb-3 flex gap-4 font-mono text-xs text-slate-300">
                      <span>Latest: {s.latest_value}</span>
                      <span>Avg: {s.average_value}</span>
                      <span>Max: {s.max_value}</span>
                    </div>
                    <div className="h-52">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={s.datapoints}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1f293d" />
                          <XAxis
                            dataKey="timestamp"
                            stroke="#64748b"
                            fontSize={10}
                            tickFormatter={(v) => new Date(v).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                          />
                          <YAxis stroke="#64748b" fontSize={11} />
                          <Tooltip
                            contentStyle={{ backgroundColor: "#111622", borderColor: "#263147", borderRadius: 8 }}
                            labelFormatter={(v) => new Date(v).toLocaleString()}
                          />
                          <Area type="monotone" dataKey="value" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.15} strokeWidth={2} />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </>
                ) : (
                  <div className="rounded-lg border border-dashed border-[#29344b] bg-[#0d111a] p-6 text-center text-xs text-slate-400">
                    {s.note || "Metric datapoints unavailable for this window."}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
