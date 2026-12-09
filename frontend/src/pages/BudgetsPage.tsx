import { useEffect, useState } from "react";
import { AlertTriangle, Bell } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { BudgetsResponse } from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  OriginBadge,
  PageHeader,
  StatusBanner,
  formatUsd,
} from "../components/StatusPrimitives";

export function BudgetsPage() {
  const { isDemoMode } = useAppSession();
  const [data, setData] = useState<BudgetsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = async (forceRefresh = false) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      setData(await api.budgets(forceRefresh, isDemoMode));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode]);

  if (loading && !data) return <LoadingState label="Checking AWS Budgets & current spend..." />;
  if (!data) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Budgets & Alerts"
        subtitle="Track monthly AWS Budgets, threshold notifications, and actual month-to-date spending."
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      <div className="flex items-start gap-2.5 rounded-lg border border-amber-500/30 bg-amber-950/20 px-4 py-3 text-xs text-amber-200">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
        <span>{data.important_notice}</span>
      </div>

      <StatusBanner status={data.status} message={data.message} errorCode={data.error_code} dataOrigin={data.data_origin} />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="cp-card p-5">
          <div className="text-xs text-slate-400">Configured Target Budget</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-slate-100">
            {formatUsd(data.configured_target_budget_usd)} / month
          </div>
        </div>
        <div className="cp-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs text-slate-400">Actual Month-to-Date Spend</span>
            <OriginBadge origin={data.actual_month_spend_usd !== null && data.actual_month_spend_usd !== undefined ? "aws_cached" : "unavailable"} />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-sky-300">
            {formatUsd(data.actual_month_spend_usd, 4)}
          </div>
        </div>
      </div>

      {data.budgets.length === 0 ? (
        <EmptyStateCard title="No live AWS Budgets returned" description={data.message} />
      ) : (
        <div className="space-y-4">
          {data.budgets.map((b) => {
            const pct = Math.min(b.utilization_pct ?? 0, 100);
            return (
              <div key={b.budget_name} className="cp-card space-y-4 p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold text-slate-100">{b.budget_name}</h3>
                    <div className="text-xs text-slate-400">
                      {b.budget_type} &middot; {b.time_unit}
                    </div>
                  </div>
                  <div className="text-right font-mono">
                    <div className="text-lg font-semibold text-slate-100">
                      {formatUsd(b.actual_spend_usd, 2)} / {formatUsd(b.limit_amount_usd, 2)}
                    </div>
                    <div className="text-xs text-slate-400">
                      Remaining: {formatUsd(b.remaining_usd, 2)} ({b.utilization_pct ?? "—"}% used)
                    </div>
                  </div>
                </div>

                <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className={`h-full rounded-full ${
                      pct >= 100 ? "bg-rose-500" : pct >= 80 ? "bg-amber-400" : "bg-emerald-400"
                    }`}
                    style={{ width: `${pct}%` }}
                  />
                </div>

                {b.alerts.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {b.alerts.map((a, idx) => (
                      <div
                        key={idx}
                        className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs ${
                          a.triggered
                            ? "border-rose-500/40 bg-rose-950/30 text-rose-200"
                            : "border-[#283349] bg-[#0d111a] text-slate-300"
                        }`}
                      >
                        <Bell className="h-3.5 w-3.5" />
                        <span>
                          {a.threshold_pct}% ({a.threshold_usd !== null && a.threshold_usd !== undefined ? formatUsd(a.threshold_usd) : ""}) &middot;{" "}
                          {a.notification_type}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
