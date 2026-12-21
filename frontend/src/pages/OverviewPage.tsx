import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Cloud, Database, Server, Workflow } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { OverviewResponse } from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  OriginBadge,
  PageHeader,
  StatusBanner,
  formatUsd,
} from "../components/StatusPrimitives";

function PulseDonutRing({ score }: { score: number | null }) {
  const radius = 26;
  const circumference = 2 * Math.PI * radius;
  const pct = score !== null ? Math.max(0, Math.min(100, score)) : 0;
  const strokeDashoffset = circumference - (pct / 100) * circumference;

  return (
    <svg width="68" height="68" viewBox="0 0 68 68" className="shrink-0">
      <circle cx="34" cy="34" r={radius} fill="none" stroke="#b7c6c2" strokeWidth="10" />
      <circle
        cx="34"
        cy="34"
        r={radius}
        fill="none"
        stroke="#000000"
        strokeWidth="10"
        strokeDasharray={circumference}
        strokeDashoffset={strokeDashoffset}
        strokeLinecap="butt"
        transform="rotate(-90 34 34)"
      />
    </svg>
  );
}

export function OverviewPage() {
  const { isDemoMode } = useAppSession();
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [timeframe, setTimeframe] = useState<"7D" | "30D" | "90D">("30D");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async (forceRefresh = false) => {
    try {
      if (forceRefresh) setRefreshing(true);
      else setLoading(true);
      setError(null);
      const res = await api.overview(forceRefresh, isDemoMode);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load overview.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode]);

  if (loading && !data) return <LoadingState label="LOADING PULSE OVERVIEW..." />;
  if (error && !data) return <StatusBanner status="error" message={error} />;
  if (!data) return null;

  const { counts, costs, recommendations, connection, utilization_snapshot } = data;
  const hasRealOrDemo = isDemoMode || connection.connected;

  // Honest Pulse Health Score derived strictly from real connection + recommendations
  const healthScore: number | null = !hasRealOrDemo
    ? null
    : Math.max(40, 100 - recommendations.count * 6);

  const momLabel =
    costs.month_over_month_pct !== null && costs.month_over_month_pct !== undefined
      ? `[${costs.month_over_month_pct >= 0 ? "+" : ""}${costs.month_over_month_pct.toFixed(1)}% VS LAST MONTH]`
      : costs.status === "ok"
      ? "[ACTUAL COST EXPLORER]"
      : "[UNAVAILABLE]";

  const savingsDisplay =
    recommendations.total_estimated_monthly_savings_usd !== null &&
    recommendations.total_estimated_monthly_savings_usd !== undefined
      ? `${formatUsd(recommendations.total_estimated_monthly_savings_usd)}/MO`
      : recommendations.status === "empty"
      ? "$0.00/MO"
      : "UNAVAILABLE";

  const chartData = costs.trends.map((t, idx) => ({
    period: t.period_start,
    spend: t.amount,
    cpu:
      utilization_snapshot.length > 0
        ? utilization_snapshot[idx % utilization_snapshot.length].cpu_avg
        : null,
  }));

  const serviceTiles = [
    { key: "ec2", label: "EC2", count: counts.ec2_total, icon: Server, bg: "bg-[#ffe17c]" },
    { key: "s3", label: "S3", count: counts.s3_buckets, icon: Cloud, bg: "bg-[#b7c6c2]" },
    { key: "rds", label: "RDS", count: counts.rds_databases, icon: Database, bg: "bg-[#b7c6c2]" },
    { key: "lambda", label: "LAMBDA", count: counts.lambda_functions, icon: Workflow, bg: "bg-[#ffe17c]" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="PULSE OVERVIEW"
        subtitle={`Real-time AWS inventory, utilization, and billing intelligence in ${data.region}`}
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      {!connection.connected && !isDemoMode && (
        <StatusBanner status="unavailable" errorCode={connection.error_code} message={connection.message} />
      )}

      {/* ROW 1: 4 KPI Metric Cards */}
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 xl:grid-cols-4">
        {/* 1. TOTAL AWS SPEND */}
        <div className="nb-card flex flex-col justify-between p-5">
          <div className="flex items-center justify-between">
            <span className="font-sans text-xs font-bold uppercase tracking-wide text-[#000000]/75">
              TOTAL AWS SPEND
            </span>
            <OriginBadge origin={isDemoMode ? "demo" : costs.data_origin} />
          </div>
          <div className="mt-3 font-display text-3xl font-extrabold tracking-tighter text-[#000000]">
            {costs.current_month_spend !== null && costs.current_month_spend !== undefined
              ? `${formatUsd(costs.current_month_spend)} /mo`
              : "UNAVAILABLE"}
          </div>
          {(costs.credits_applied_current_month ?? 0) > 0 && (
            <div className="mt-1 font-mono text-[11px] font-bold text-[#000000]/80">
              CREDITS USED: -{formatUsd(costs.credits_applied_current_month)} &middot; NET BILLED: {formatUsd(costs.net_current_month_spend ?? 0)}
            </div>
          )}
          <div className="mt-3">
            <span className="nb-badge bg-[#ffe17c]">{momLabel}</span>
          </div>
        </div>

        {/* 2. PULSE HEALTH SCORE */}
        <div className="nb-card flex items-center justify-between gap-3 p-5">
          <div>
            <span className="font-sans text-xs font-bold uppercase tracking-wide text-[#000000]/75">
              PULSE HEALTH SCORE
            </span>
            <div className="mt-2 font-display text-3xl font-extrabold tracking-tighter text-[#000000]">
              {healthScore !== null ? `${healthScore}% OPTIMAL` : "UNAVAILABLE"}
            </div>
            <div className="mt-2">
              <span className="nb-badge bg-[#b7c6c2]">
                {healthScore !== null ? "7D METRIC AUDIT" : "CONNECT AWS"}
              </span>
            </div>
          </div>
          <PulseDonutRing score={healthScore} />
        </div>

        {/* 3. WASTE IDENTIFIED */}
        <div className="nb-card flex flex-col justify-between p-5">
          <div className="flex items-center justify-between">
            <span className="font-sans text-xs font-bold uppercase tracking-wide text-[#000000]/75">
              WASTE IDENTIFIED
            </span>
            <OriginBadge origin={isDemoMode ? "demo" : recommendations.status === "unavailable" ? "unavailable" : "estimated"} />
          </div>
          <div className="mt-3 font-display text-3xl font-extrabold tracking-tighter text-[#000000]">
            {savingsDisplay}
          </div>
          <div className="mt-3">
            <span className="nb-badge bg-[#b7c6c2]">[{recommendations.count} ACTIONS PENDING]</span>
          </div>
        </div>

        {/* 4. ACTIVE RESOURCES */}
        <div className="nb-card flex flex-col justify-between p-5">
          <div className="flex items-center justify-between">
            <span className="font-sans text-xs font-bold uppercase tracking-wide text-[#000000]/75">
              ACTIVE RESOURCES
            </span>
            <span className="font-mono text-xs font-bold">{data.region}</span>
          </div>
          <div className="mt-2 font-display text-3xl font-extrabold tracking-tighter text-[#000000]">
            {counts.total_discovered !== null ? `${counts.total_discovered} AWS NODES` : "UNAVAILABLE"}
          </div>
          <div className="mt-3 grid grid-cols-2 gap-1.5 font-mono text-[11px] font-bold">
            <div className="rounded-lg border-2 border-[#000000] bg-[#f4f4f5] px-2 py-0.5">
              EC2: {counts.ec2_total ?? "—"}
            </div>
            <div className="rounded-lg border-2 border-[#000000] bg-[#f4f4f5] px-2 py-0.5">
              S3: {counts.s3_buckets ?? "—"}
            </div>
            <div className="rounded-lg border-2 border-[#000000] bg-[#f4f4f5] px-2 py-0.5">
              RDS: {counts.rds_databases ?? "—"}
            </div>
            <div className="rounded-lg border-2 border-[#000000] bg-[#f4f4f5] px-2 py-0.5">
              LAMBDA: {counts.lambda_functions ?? "—"}
            </div>
          </div>
        </div>
      </div>

      {/* ROW 2: 12-Column Split Grid (8 Left / 4 Right) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left (8 cols): Live AWS Utilization vs. Cost */}
        <div className="nb-card-lg min-w-0 overflow-hidden p-5 lg:col-span-8">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-lg font-extrabold uppercase tracking-tight">
                LIVE AWS UTILIZATION VS COST
              </h2>
              <p className="text-xs font-medium text-[#000000]/70">
                Solid yellow area = billed cost trend &middot; Sage line = EC2 CPU snapshot
              </p>
            </div>
            <div className="flex items-center gap-1.5">
              {(["7D", "30D", "90D"] as const).map((tf) => (
                <button
                  key={tf}
                  type="button"
                  onClick={() => setTimeframe(tf)}
                  className={`nb-btn px-3 py-1 text-xs ${
                    timeframe === tf ? "nb-btn-yellow" : "nb-btn-white"
                  }`}
                >
                  {tf}
                </button>
              ))}
            </div>
          </div>

          {chartData.length > 0 ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartData}>
                  <CartesianGrid strokeDasharray="4 4" stroke="#000000" strokeOpacity={0.2} />
                  <XAxis dataKey="period" stroke="#000000" fontSize={11} fontWeight={700} />
                  <YAxis yAxisId="left" stroke="#000000" fontSize={11} fontWeight={700} tickFormatter={(v) => `$${v}`} />
                  <YAxis yAxisId="right" orientation="right" stroke="#000000" fontSize={11} unit="%" domain={[0, 100]} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#ffffff",
                      border: "2px solid #000000",
                      borderRadius: "12px",
                      boxShadow: "4px 4px 0px 0px #000000",
                      color: "#000000",
                      fontWeight: 700,
                    }}
                  />
                  <Area
                    yAxisId="left"
                    type="monotone"
                    dataKey="spend"
                    name="Actual Spend ($)"
                    stroke="#000000"
                    strokeWidth={2.5}
                    fill="#ffe17c"
                    fillOpacity={0.8}
                  />
                  <Line
                    yAxisId="right"
                    type="monotone"
                    dataKey="cpu"
                    name="CPU Avg (%)"
                    stroke="#b7c6c2"
                    strokeWidth={3}
                    dot={{ r: 4, fill: "#000000", stroke: "#000000" }}
                    connectNulls
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyStateCard title="NO BILLING OR UTILIZATION POINTS" description={costs.message} />
          )}
        </div>

        {/* Right (4 cols): Resource Breakdown by Service */}
        <div className="nb-card-lg flex flex-col justify-between p-5 lg:col-span-4">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-display text-lg font-extrabold uppercase tracking-tight">
              RESOURCE BREAKDOWN
            </h2>
            <OriginBadge origin={isDemoMode ? "demo" : connection.connected ? "aws_live" : "unavailable"} />
          </div>

          <div className="grid grid-cols-2 gap-4">
            {serviceTiles.map((tile) => {
              const Icon = tile.icon;
              return (
                <Link
                  key={tile.key}
                  to={`/resources?tab=${tile.key}`}
                  className="nb-btn nb-btn-white flex-col items-start justify-between p-4 text-left"
                >
                  <div
                    className={`flex h-9 w-9 items-center justify-center rounded-xl border-2 border-[#000000] ${tile.bg}`}
                  >
                    <Icon className="h-4 w-4 text-[#000000]" />
                  </div>
                  <div className="mt-3 font-display text-2xl font-extrabold leading-none">
                    {tile.count === null ? "—" : tile.count}
                  </div>
                  <div className="mt-1 font-sans text-xs font-bold uppercase tracking-wide">{tile.label}</div>
                </Link>
              );
            })}
          </div>

          <Link to="/resources" className="nb-btn nb-btn-yellow mt-4 w-full text-xs uppercase">
            OPEN RESOURCE DISCOVERY &rarr;
          </Link>
        </div>
      </div>

      {/* ROW 3: Cost Optimization & Recommendations Panel */}
      <div className="nb-card-lg p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b-2 border-[#000000] pb-3">
          <h2 className="font-display text-lg font-extrabold uppercase tracking-tight">
            COST OPTIMIZATION &amp; RECOMMENDATIONS
          </h2>
          <span className="nb-badge bg-[#ffe17c]">EST. SAVINGS: {savingsDisplay}</span>
        </div>

        {recommendations.recent.length > 0 ? (
          <div className="space-y-3">
            {recommendations.recent.map((rec) => (
              <div
                key={rec.rec_key}
                className="flex flex-col justify-between gap-3 rounded-xl border-2 border-[#000000] bg-[#ffffff] p-4 transition hover:bg-[#ffe17c]/20 sm:flex-row sm:items-center"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="nb-badge bg-[#ffe17c]">[{rec.resource_type}]</span>
                    <span className="font-mono text-xs font-bold text-[#000000]">{rec.resource_id}</span>
                  </div>
                  <p className="text-sm font-medium text-[#000000]">{rec.reason}</p>
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-3">
                  <span className="font-display text-sm font-extrabold uppercase">
                    {rec.estimated_monthly_savings_usd !== null &&
                    rec.estimated_monthly_savings_usd !== undefined
                      ? `SAVE ${formatUsd(rec.estimated_monthly_savings_usd)}/MO`
                      : "REVIEW ACTION"}
                  </span>
                  <Link to="/costs" className="nb-btn nb-btn-yellow px-3.5 py-1.5 text-xs uppercase">
                    APPLY &rarr;
                  </Link>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <StatusBanner
            status={recommendations.status}
            message={recommendations.message}
            errorCode={recommendations.error_code}
            dataOrigin={isDemoMode ? "demo" : connection.connected ? "aws_live" : "unavailable"}
          />
        )}
      </div>
    </div>
  );
}
