import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { CostAnalysisResponse } from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  OriginBadge,
  PageHeader,
  StatusBanner,
  formatUsd,
} from "../components/StatusPrimitives";

export function CostAnalysisPage() {
  const { isDemoMode } = useAppSession();
  const [granularity, setGranularity] = useState<"MONTHLY" | "DAILY">("MONTHLY");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [serviceFilter, setServiceFilter] = useState("ALL");
  const [regionFilter, setRegionFilter] = useState("ALL");
  const [data, setData] = useState<CostAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = async (forceRefresh = false, customGranularity = granularity) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      const res = await api.costs({
        granularity: customGranularity,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        service: serviceFilter !== "ALL" ? serviceFilter : undefined,
        region: regionFilter !== "ALL" ? regionFilter : undefined,
        force_refresh: forceRefresh,
        demo: isDemoMode,
      });
      setData(res);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false, granularity);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [granularity, isDemoMode]);

  if (loading && !data) return <LoadingState label="Querying AWS Cost Explorer..." />;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cost Analysis"
        subtitle="Actual AWS billed spend from AWS Cost Explorer (UnblendedCost). Cached to minimize $0.01/request API fees."
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      <StatusBanner status={data.status} message={data.message} errorCode={data.error_code} dataOrigin={data.data_origin} />

      {/* Filters */}
      <div className="cp-card grid grid-cols-1 gap-3 p-4 sm:grid-cols-2 lg:grid-cols-6">
        <div>
          <label className="mb-1 block text-xs text-slate-400">Granularity</label>
          <select
            value={granularity}
            onChange={(e) => setGranularity(e.target.value as "MONTHLY" | "DAILY")}
            className="cp-input"
          >
            <option value="MONTHLY">Monthly</option>
            <option value="DAILY">Daily</option>
          </select>
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-400">Start Date</label>
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="cp-input" />
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-400">End Date (excl.)</label>
          <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="cp-input" />
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-400">AWS Service</label>
          <select value={serviceFilter} onChange={(e) => setServiceFilter(e.target.value)} className="cp-input">
            <option value="ALL">All Services</option>
            {data.by_service.map((s) => (
              <option key={s.service} value={s.service}>
                {s.service}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-400">Region</label>
          <select value={regionFilter} onChange={(e) => setRegionFilter(e.target.value)} className="cp-input">
            <option value="ALL">All Regions</option>
            {data.by_region.map((r) => (
              <option key={r.region} value={r.region}>
                {r.region}
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-end">
          <button onClick={() => load(false)} className="cp-btn-primary w-full">
            Apply Filters
          </button>
        </div>
      </div>

      {/* KPI summary */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="cp-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-400">Current Month Spend</span>
            <OriginBadge origin={data.data_origin} label="Actual Billed" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-slate-100">
            {formatUsd(data.current_month_spend, 4)} {data.currency}
          </div>
        </div>
        <div className="cp-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-400">Previous Month Spend</span>
            <OriginBadge origin={data.data_origin} label="Actual Billed" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-slate-100">
            {formatUsd(data.previous_month_spend, 4)} {data.currency}
          </div>
        </div>
        <div className="cp-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-400">Selected Period Total ({data.start_date} &rarr; {data.end_date})</span>
            <OriginBadge origin={data.data_origin} label="Actual Billed" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-sky-300">
            {formatUsd(data.total_period_spend, 4)} {data.currency}
          </div>
        </div>
      </div>

      {data.cache_note && (
        <div className="text-xs text-slate-400">{data.cache_note}</div>
      )}

      {/* Trend Chart */}
      <div className="cp-card p-5">
        <h2 className="mb-4 text-sm font-semibold text-slate-100">
          {granularity === "DAILY" ? "Daily" : "Monthly"} Spend Trend ({data.cost_type_label})
        </h2>
        {data.trends.length > 0 ? (
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.trends}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f293d" />
                <XAxis dataKey="period_start" stroke="#64748b" fontSize={11} />
                <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `$${v}`} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#111622", borderColor: "#263147", borderRadius: 8 }}
                  formatter={(v: number) => [`$${v.toFixed(4)} ${data.currency}`, "Actual Spend"]}
                />
                <Line type="monotone" dataKey="amount" stroke="#38bdf8" strokeWidth={2.5} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyStateCard title="No billing trend points available" description={data.message} />
        )}
      </div>

      {/* Service & Region Breakdown */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="cp-card p-5">
          <h2 className="mb-4 text-sm font-semibold text-slate-100">Service-Wise Spend</h2>
          {data.by_service.length > 0 ? (
            <>
              <div className="mb-4 h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.by_service.slice(0, 8)} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" stroke="#1f293d" />
                    <XAxis type="number" stroke="#64748b" fontSize={11} tickFormatter={(v) => `$${v}`} />
                    <YAxis type="category" dataKey="service" width={150} stroke="#94a3b8" fontSize={11} />
                    <Tooltip
                      contentStyle={{ backgroundColor: "#111622", borderColor: "#263147", borderRadius: 8 }}
                      formatter={(v: number) => [`$${v.toFixed(4)}`, "Actual"]}
                    />
                    <Bar dataKey="amount" fill="#38bdf8" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="divide-y divide-[#1e2637] text-xs">
                {data.by_service.map((s) => (
                  <div key={s.service} className="flex items-center justify-between py-2">
                    <span className="text-slate-300">{s.service}</span>
                    <span className="font-mono text-slate-200">
                      {formatUsd(s.amount, 4)} ({s.percentage}%)
                    </span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <EmptyStateCard title="No service breakdown" description="Cost Explorer returned no service groups for this range." />
          )}
        </div>

        <div className="cp-card p-5">
          <h2 className="mb-4 text-sm font-semibold text-slate-100">Region-Wise Spend</h2>
          {data.by_region.length > 0 ? (
            <div className="divide-y divide-[#1e2637] text-xs">
              {data.by_region.map((r) => (
                <div key={r.region} className="flex items-center justify-between py-2.5">
                  <span className="font-mono text-slate-300">{r.region}</span>
                  <span className="font-mono text-slate-200">
                    {formatUsd(r.amount, 4)} ({r.percentage}%)
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <EmptyStateCard title="No region breakdown" description="Cost Explorer returned no region groups for this range." />
          )}
        </div>
      </div>
    </div>
  );
}
