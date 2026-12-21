import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Lightbulb, Terminal } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { CostAnalysisResponse, RecommendationsResponse } from "../types/api";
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
  const [recs, setRecs] = useState<RecommendationsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = async (forceRefresh = false, customGranularity = granularity) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      const [costRes, recRes] = await Promise.all([
        api.costs({
          granularity: customGranularity,
          start_date: startDate || undefined,
          end_date: endDate || undefined,
          service: serviceFilter !== "ALL" ? serviceFilter : undefined,
          region: regionFilter !== "ALL" ? regionFilter : undefined,
          force_refresh: forceRefresh,
          demo: isDemoMode,
        }),
        api.recommendations(forceRefresh, isDemoMode),
      ]);
      setData(costRes);
      setRecs(recRes);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false, granularity);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [granularity, isDemoMode]);

  if (loading && !data) return <LoadingState label="QUERYING AWS COST EXPLORER..." />;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="COST OPTIMIZER"
        subtitle="Actual AWS Cost Explorer billed spend (UnblendedCost) paired with explainable optimization actions."
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      <StatusBanner status={data.status} message={data.message} errorCode={data.error_code} dataOrigin={data.data_origin} />

      {/* Filters */}
      <div className="nb-card grid grid-cols-1 gap-3 p-4 sm:grid-cols-2 lg:grid-cols-6">
        <div>
          <label className="mb-1 block text-xs font-bold uppercase">Granularity</label>
          <select
            value={granularity}
            onChange={(e) => setGranularity(e.target.value as "MONTHLY" | "DAILY")}
            className="nb-input text-xs font-bold"
          >
            <option value="MONTHLY">MONTHLY</option>
            <option value="DAILY">DAILY</option>
          </select>
        </div>
        <div>
          <label className="mb-1 block text-xs font-bold uppercase">Start Date</label>
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="nb-input font-mono text-xs" />
        </div>
        <div>
          <label className="mb-1 block text-xs font-bold uppercase">End Date (excl.)</label>
          <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="nb-input font-mono text-xs" />
        </div>
        <div>
          <label className="mb-1 block text-xs font-bold uppercase">AWS Service</label>
          <select value={serviceFilter} onChange={(e) => setServiceFilter(e.target.value)} className="nb-input text-xs">
            <option value="ALL">All Services</option>
            {data.by_service.map((s) => (
              <option key={s.service} value={s.service}>
                {s.service}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="mb-1 block text-xs font-bold uppercase">Region</label>
          <select value={regionFilter} onChange={(e) => setRegionFilter(e.target.value)} className="nb-input font-mono text-xs">
            <option value="ALL">All Regions</option>
            {data.by_region.map((r) => (
              <option key={r.region} value={r.region}>
                {r.region}
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-end">
          <button onClick={() => load(false)} className="nb-btn nb-btn-primary w-full py-2.5 text-xs uppercase">
            APPLY FILTERS
          </button>
        </div>
      </div>

      {/* KPI Summary */}
      <div className="grid grid-cols-1 gap-6 md:grid-cols-4">
        <div className="nb-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase">GROSS USAGE (MTD)</span>
            <OriginBadge origin={isDemoMode ? "demo" : data.data_origin} label={isDemoMode ? "DEMO DATA" : "PRE-CREDIT"} />
          </div>
          <div className="mt-3 font-display text-3xl font-extrabold">
            {formatUsd(data.gross_current_month_spend ?? data.current_month_spend, 4)}
          </div>
        </div>
        <div className="nb-card bg-[#b7c6c2] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase">AWS CREDITS APPLIED</span>
            <OriginBadge origin={isDemoMode ? "demo" : data.data_origin} />
          </div>
          <div className="mt-3 font-display text-3xl font-extrabold">
            -{formatUsd(data.credits_applied_current_month ?? 0, 4)}
          </div>
          <div className="mt-1 font-mono text-[11px] font-bold">
            NET INVOICE: {formatUsd(data.net_current_month_spend ?? 0, 4)}
          </div>
        </div>
        <div className="nb-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase">PREVIOUS MONTH SPEND</span>
            <OriginBadge origin={isDemoMode ? "demo" : data.data_origin} />
          </div>
          <div className="mt-3 font-display text-3xl font-extrabold">
            {formatUsd(data.previous_month_spend, 4)}
          </div>
        </div>
        <div className="nb-card bg-[#ffe17c] p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase">PERIOD TOTAL</span>
            <OriginBadge origin={isDemoMode ? "demo" : data.data_origin} />
          </div>
          <div className="mt-3 font-display text-3xl font-extrabold">
            {formatUsd(data.total_period_spend, 4)}
          </div>
          {(data.credits_applied_period ?? 0) > 0 && (
            <div className="mt-1 font-mono text-[11px] font-bold">
              CREDITS: -{formatUsd(data.credits_applied_period, 4)} &middot; NET: {formatUsd(data.net_period_spend ?? 0, 4)}
            </div>
          )}
        </div>
      </div>

      {/* Trend Chart */}
      <div className="nb-card-lg p-5">
        <h2 className="mb-4 font-display text-lg font-extrabold uppercase">
          {granularity} SPEND TREND ({data.cost_type_label})
        </h2>
        {data.trends.length > 0 ? (
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.trends}>
                <CartesianGrid strokeDasharray="4 4" stroke="#000000" strokeOpacity={0.2} />
                <XAxis dataKey="period_start" stroke="#000000" fontSize={11} fontWeight={700} />
                <YAxis stroke="#000000" fontSize={11} fontWeight={700} tickFormatter={(v) => `$${v}`} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#ffffff",
                    border: "2px solid #000000",
                    borderRadius: "12px",
                    boxShadow: "4px 4px 0px 0px #000000",
                    fontWeight: 700,
                  }}
                  formatter={(v: number) => [`$${v.toFixed(4)} ${data.currency}`, "Spend"]}
                />
                <Area type="monotone" dataKey="amount" stroke="#000000" strokeWidth={2.5} fill="#ffe17c" fillOpacity={0.8} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyStateCard title="NO BILLING TREND POINTS AVAILABLE" description={data.message} />
        )}
      </div>

      {/* Service & Region Breakdown */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="nb-card-lg p-5">
          <h2 className="mb-4 font-display text-lg font-extrabold uppercase">SERVICE-WISE SPEND</h2>
          {data.by_service.length > 0 ? (
            <>
              <div className="mb-4 h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.by_service.slice(0, 8)} layout="vertical">
                    <CartesianGrid strokeDasharray="4 4" stroke="#000000" strokeOpacity={0.2} />
                    <XAxis type="number" stroke="#000000" fontSize={11} tickFormatter={(v) => `$${v}`} />
                    <YAxis type="category" dataKey="service" width={150} stroke="#000000" fontSize={11} fontWeight={700} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#ffffff",
                        border: "2px solid #000000",
                        borderRadius: "12px",
                        boxShadow: "4px 4px 0px 0px #000000",
                      }}
                      formatter={(v: number) => [`$${v.toFixed(4)}`, "Spend"]}
                    />
                    <Bar dataKey="amount" fill="#ffe17c" stroke="#000000" strokeWidth={2} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="divide-y-2 divide-[#000000] border-t-2 border-[#000000] text-xs font-bold">
                {data.by_service.map((s) => (
                  <div key={s.service} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                    <span>{s.service}</span>
                    <div className="flex flex-wrap items-center gap-2 font-mono">
                      <span>
                        {formatUsd(s.amount, 4)} ({s.percentage}%)
                      </span>
                      {(s.credit_amount ?? 0) > 0 && (
                        <span className="nb-badge bg-[#b7c6c2] text-[10px]">
                          CREDITS -{formatUsd(s.credit_amount, 4)} &middot; NET {formatUsd(s.net_amount ?? 0, 4)}
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <EmptyStateCard title="NO SERVICE BREAKDOWN" description="No service spend groups returned for this window." />
          )}
        </div>

        <div className="nb-card-lg p-5">
          <h2 className="mb-4 font-display text-lg font-extrabold uppercase">REGION-WISE SPEND</h2>
          {data.by_region.length > 0 ? (
            <div className="divide-y-2 divide-[#000000] border-t-2 border-[#000000] text-xs font-bold">
              {data.by_region.map((r) => (
                <div key={r.region} className="flex flex-wrap items-center justify-between gap-2 py-3">
                  <span className="font-mono">{r.region}</span>
                  <div className="flex flex-wrap items-center gap-2 font-mono">
                    <span>
                      {formatUsd(r.amount, 4)} ({r.percentage}%)
                    </span>
                    {(r.credit_amount ?? 0) > 0 && (
                      <span className="nb-badge bg-[#b7c6c2] text-[10px]">
                        CREDITS -{formatUsd(r.credit_amount, 4)} &middot; NET {formatUsd(r.net_amount ?? 0, 4)}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyStateCard title="NO REGION BREAKDOWN" description="No region spend groups returned for this window." />
          )}
        </div>
      </div>

      {/* Recommendations Panel */}
      {recs && (
        <div className="nb-card-lg p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b-2 border-[#000000] pb-3">
            <div className="flex items-center gap-2">
              <Lightbulb className="h-5 w-5" />
              <h2 className="font-display text-lg font-extrabold uppercase">
                OPTIMIZATION RECOMMENDATIONS (7D CLOUDWATCH AUDIT)
              </h2>
            </div>
            <span className="nb-badge bg-[#ffe17c]">
              {recs.total_estimated_monthly_savings_usd !== null &&
              recs.total_estimated_monthly_savings_usd !== undefined
                ? `EST. SAVINGS: ${formatUsd(recs.total_estimated_monthly_savings_usd)}/MO`
                : `${recs.count} ITEMS`}
            </span>
          </div>

          {recs.items.length === 0 ? (
            <EmptyStateCard title="NO OPTIMIZATION ISSUES TRIGGERED" description={recs.message} />
          ) : (
            <div className="space-y-3">
              {recs.items.map((rec) => (
                <div key={rec.rec_key} className="nb-subcard space-y-2 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="nb-badge bg-[#ffe17c]">[{rec.resource_type}]</span>
                      <span className="font-mono text-sm font-bold">{rec.resource_id}</span>
                    </div>
                    <span className="font-display text-base font-extrabold">
                      {rec.estimated_monthly_savings_usd !== null &&
                      rec.estimated_monthly_savings_usd !== undefined
                        ? `SAVE ${formatUsd(rec.estimated_monthly_savings_usd)}/MO`
                        : "MANUAL REVIEW"}
                    </span>
                  </div>
                  <p className="text-sm font-medium">{rec.reason}</p>
                  <div className="rounded-xl border-2 border-[#000000] bg-[#ffffff] p-3 text-xs">
                    <div className="font-bold uppercase">Suggested Action:</div>
                    <p className="mt-1">{rec.suggested_action}</p>
                    <div className="mt-2 flex items-center gap-1.5 font-mono text-[11px] font-bold">
                      <Terminal className="h-3.5 w-3.5" />
                      <span>{rec.console_action_hint}</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
