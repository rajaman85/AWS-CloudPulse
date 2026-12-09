import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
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
import {
  Cloud,
  Database,
  DollarSign,
  HardDrive,
  Lightbulb,
  Server,
  ShieldCheck,
  Workflow,
} from "lucide-react";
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

export function OverviewPage() {
  const { isDemoMode } = useAppSession();
  const [data, setData] = useState<OverviewResponse | null>(null);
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

  if (loading && !data) return <LoadingState label="Loading AWS overview..." />;
  if (error && !data) return <StatusBanner status="error" message={error} />;
  if (!data) return null;

  const { counts, costs, recommendations, connection, utilization_snapshot } = data;
  const formatCount = (val: number | null) => (val === null ? "Unavailable" : String(val));

  const inventoryCards = [
    { label: "Total Discovered", value: formatCount(counts.total_discovered), sub: data.region, icon: ShieldCheck, to: "/settings" },
    {
      label: "Running EC2",
      value: counts.ec2_running === null ? "Unavailable" : `${counts.ec2_running} / ${counts.ec2_total}`,
      sub: "Active / Total",
      icon: Server,
      to: "/ec2",
    },
    { label: "S3 Buckets", value: formatCount(counts.s3_buckets), sub: "Account-wide", icon: Cloud, to: "/s3" },
    { label: "EBS Volumes", value: formatCount(counts.ebs_volumes), sub: data.region, icon: HardDrive, to: "/ebs" },
    { label: "RDS Databases", value: formatCount(counts.rds_databases), sub: data.region, icon: Database, to: "/rds" },
    { label: "Lambda Functions", value: formatCount(counts.lambda_functions), sub: data.region, icon: Workflow, to: "/lambda" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="CloudPulse Overview"
        subtitle={`Real-time AWS inventory, CloudWatch utilization, and billing visibility in ${data.region}`}
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      {!connection.connected && !isDemoMode && (
        <StatusBanner
          status="unavailable"
          errorCode={connection.error_code}
          message={connection.message}
        />
      )}

      {/* KPI Inventory Row */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        {inventoryCards.map((card) => {
          const Icon = card.icon;
          return (
            <Link
              key={card.label}
              to={card.to}
              className="cp-card group p-4 transition hover:border-sky-500/40"
            >
              <div className="flex items-center justify-between text-slate-400">
                <span className="text-xs font-medium">{card.label}</span>
                <Icon className="h-4 w-4 text-sky-400 transition group-hover:scale-110" />
              </div>
              <div className="mt-2 font-mono text-2xl font-semibold text-slate-100">{card.value}</div>
              <div className="mt-1 text-[11px] text-slate-500">{card.sub}</div>
            </Link>
          );
        })}
      </div>

      {/* Financial & Savings Summary */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="cp-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Current Month AWS Spend</span>
            <OriginBadge origin={costs.data_origin} label="Actual Billed" />
          </div>
          <div className="mt-3 font-mono text-3xl font-semibold text-slate-100">
            {formatUsd(costs.current_month_spend, 2)}
          </div>
          <p className="mt-1 text-xs text-slate-400">
            {costs.status === "unavailable"
              ? costs.message
              : "Source: AWS Cost Explorer (UnblendedCost)"}
          </p>
        </div>

        <div className="cp-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Previous Month Spend</span>
            <OriginBadge origin={costs.data_origin} label="Actual Billed" />
          </div>
          <div className="mt-3 font-mono text-3xl font-semibold text-slate-100">
            {formatUsd(costs.previous_month_spend, 2)}
          </div>
          <p className="mt-1 text-xs text-slate-400">
            {costs.month_over_month_delta !== null && costs.month_over_month_delta !== undefined
              ? `MoM delta: ${costs.month_over_month_delta >= 0 ? "+" : ""}${formatUsd(costs.month_over_month_delta)}`
              : "Comparison unavailable"}
          </p>
        </div>

        <div className="cp-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-400">Potential Monthly Savings</span>
            <OriginBadge
              origin={
                isDemoMode
                  ? "demo"
                  : recommendations.total_estimated_monthly_savings_usd !== null &&
                    recommendations.total_estimated_monthly_savings_usd !== undefined
                  ? "estimated"
                  : "unavailable"
              }
            />
          </div>
          <div className="mt-3 font-mono text-3xl font-semibold text-emerald-400">
            {recommendations.total_estimated_monthly_savings_usd !== null &&
            recommendations.total_estimated_monthly_savings_usd !== undefined
              ? formatUsd(recommendations.total_estimated_monthly_savings_usd, 2)
              : recommendations.status === "empty"
              ? "$0.00"
              : "Unavailable"}
          </div>
          <p className="mt-1 text-xs text-slate-400">
            {recommendations.count} active recommendation(s) from 7d CloudWatch history
          </p>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="cp-card min-w-0 overflow-hidden p-5">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <DollarSign className="h-4 w-4 text-sky-400" />
              <h2 className="text-sm font-semibold text-slate-100">Monthly Spending Trend</h2>
            </div>
            <OriginBadge origin={costs.data_origin} />
          </div>
          {costs.trends.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={costs.trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f293d" />
                  <XAxis dataKey="period_start" stroke="#64748b" fontSize={11} />
                  <YAxis stroke="#64748b" fontSize={11} tickFormatter={(v) => `$${v}`} />
                  <Tooltip
                    contentStyle={{ backgroundColor: "#111622", borderColor: "#263147", borderRadius: 8 }}
                    formatter={(value: number) => [`$${value.toFixed(4)}`, "Actual Spend"]}
                  />
                  <Line type="monotone" dataKey="amount" stroke="#38bdf8" strokeWidth={2.5} dot={{ r: 3 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyStateCard
              title="No Cost Explorer trend points available"
              description={costs.message}
            />
          )}
        </div>

        <div className="cp-card min-w-0 overflow-hidden p-5">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Server className="h-4 w-4 text-emerald-400" />
              <h2 className="text-sm font-semibold text-slate-100">EC2 CPU Utilization Snapshot (1h Avg)</h2>
            </div>
            <OriginBadge origin={isDemoMode ? "demo" : utilization_snapshot.length > 0 ? "aws_live" : "unavailable"} />
          </div>
          {utilization_snapshot.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={utilization_snapshot}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f293d" />
                  <XAxis dataKey="name" stroke="#64748b" fontSize={11} />
                  <YAxis stroke="#64748b" fontSize={11} domain={[0, 100]} unit="%" />
                  <Tooltip
                    contentStyle={{ backgroundColor: "#111622", borderColor: "#263147", borderRadius: 8 }}
                    formatter={(value: number) => [`${value.toFixed(2)}%`, "CPU Avg"]}
                  />
                  <Bar dataKey="cpu_avg" fill="#10b981" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyStateCard
              title="No running EC2 CPU datapoints"
              description="CPU bars appear when running EC2 instances publish CloudWatch CPUUtilization metrics."
            />
          )}
        </div>
      </div>

      {/* Recent Recommendations */}
      <div className="cp-card p-5">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Lightbulb className="h-4 w-4 text-amber-400" />
            <h2 className="text-sm font-semibold text-slate-100">Recent Optimization Recommendations</h2>
          </div>
          <Link to="/recommendations" className="text-xs font-medium text-sky-400 hover:text-sky-300">
            View all &rarr;
          </Link>
        </div>

        {recommendations.recent.length > 0 ? (
          <div className="divide-y divide-[#20293b]">
            {recommendations.recent.map((rec) => (
              <div key={rec.rec_key} className="flex flex-col justify-between gap-2 py-3 sm:flex-row sm:items-center">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-xs text-sky-300">
                      {rec.resource_type}
                    </span>
                    <span className="font-mono text-sm font-medium text-slate-200">{rec.resource_id}</span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">{rec.reason}</p>
                </div>
                <div className="text-right">
                  <div className="font-mono text-sm font-semibold text-emerald-400">
                    {rec.estimated_monthly_savings_usd !== null && rec.estimated_monthly_savings_usd !== undefined
                      ? `${formatUsd(rec.estimated_monthly_savings_usd)}/mo`
                      : "Review"}
                  </div>
                  <div className="text-[11px] text-slate-500">Confidence: {rec.confidence_level}</div>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <StatusBanner status={recommendations.status} message={recommendations.message} errorCode={recommendations.error_code} />
        )}
      </div>
    </div>
  );
}
