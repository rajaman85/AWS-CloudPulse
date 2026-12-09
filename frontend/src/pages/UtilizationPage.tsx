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
        title="RESOURCE UTILIZATION"
        subtitle="Historical CloudWatch telemetry across 1h, 24h, 7d, and 30d windows. Memory/disk require CloudWatch Agent."
        onRefresh={() => fetchMetrics(true)}
        refreshing={loading}
      />

      <div className="nb-card grid grid-cols-1 gap-4 p-4 sm:grid-cols-4">
        <div>
          <label className="mb-1.5 block text-xs font-bold uppercase">Resource Type</label>
          <select
            value={resourceType}
            onChange={(e) => {
              setResourceType(e.target.value);
              setResourceId("");
              setMetrics(null);
            }}
            className="nb-input text-xs font-bold"
          >
            <option value="ec2">EC2 Instance</option>
            <option value="rds">RDS Database</option>
            <option value="lambda">Lambda Function</option>
            <option value="s3">S3 Bucket</option>
          </select>
        </div>

        <div className="sm:col-span-2">
          <label className="mb-1.5 block text-xs font-bold uppercase">Resource Identifier</label>
          {discoveredIds.length > 0 ? (
            <select value={resourceId} onChange={(e) => setResourceId(e.target.value)} className="nb-input font-mono text-xs">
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
              placeholder={`Enter ${resourceType.toUpperCase()} ID`}
              className="nb-input font-mono text-xs"
            />
          )}
        </div>

        <div>
          <label className="mb-1.5 block text-xs font-bold uppercase">Time Window</label>
          <div className="grid grid-cols-4 gap-1.5">
            {TIME_RANGES.map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => setTimeRange(r)}
                className={`nb-btn px-2 py-2 text-xs uppercase ${
                  timeRange === r ? "nb-btn-yellow" : "nb-btn-white"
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
          title="NO RESOURCE SELECTED"
          description="Select a discovered resource above (or connect your AWS account / try Demo Mode) to inspect CloudWatch metrics."
        />
      ) : loading && !metrics ? (
        <LoadingState label={`FETCHING CLOUDWATCH METRICS FOR ${resourceId}...`} />
      ) : metrics ? (
        <div className="space-y-5">
          <StatusBanner
            status={metrics.status}
            message={metrics.message}
            errorCode={metrics.error_code}
            dataOrigin={metrics.data_origin}
          />

          {metrics.limitations.map((lim, i) => (
            <div key={i} className="nb-subcard flex items-start gap-2.5 px-4 py-3 text-xs font-bold">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{lim}</span>
            </div>
          ))}

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {metrics.series.map((s) => (
              <div key={s.metric_name} className="nb-card-lg min-w-0 overflow-hidden p-5">
                <div className="mb-3 flex items-center justify-between gap-2">
                  <div>
                    <h3 className="font-display text-base font-extrabold uppercase">{s.label}</h3>
                    <div className="font-mono text-[11px] text-[#000000]/70">
                      {s.metric_name} &middot; {s.stat} ({s.unit})
                    </div>
                  </div>
                  <OriginBadge origin={s.available ? metrics.data_origin : "unavailable"} />
                </div>

                {s.available && s.datapoints.length > 0 ? (
                  <>
                    <div className="mb-3 flex flex-wrap gap-2 font-mono text-xs font-bold">
                      <span className="nb-badge bg-[#f4f4f5]">LATEST: {s.latest_value}</span>
                      <span className="nb-badge bg-[#b7c6c2]">AVG: {s.average_value}</span>
                      <span className="nb-badge bg-[#ffe17c]">MAX: {s.max_value}</span>
                    </div>
                    <div className="h-52">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={s.datapoints}>
                          <CartesianGrid strokeDasharray="4 4" stroke="#000000" strokeOpacity={0.2} />
                          <XAxis
                            dataKey="timestamp"
                            stroke="#000000"
                            fontSize={10}
                            fontWeight={700}
                            tickFormatter={(v) => new Date(v).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                          />
                          <YAxis stroke="#000000" fontSize={11} fontWeight={700} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "#ffffff",
                              border: "2px solid #000000",
                              borderRadius: "12px",
                              boxShadow: "4px 4px 0px 0px #000000",
                            }}
                            labelFormatter={(v) => new Date(v).toLocaleString()}
                          />
                          <Area
                            type="monotone"
                            dataKey="value"
                            stroke="#000000"
                            fill="#ffe17c"
                            fillOpacity={0.8}
                            strokeWidth={2.5}
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </>
                ) : (
                  <div className="nb-subcard p-6 text-center text-xs font-bold">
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
