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
  const [emailAlertEnabled, setEmailAlertEnabled] = useState(true);
  const [webhookAlertEnabled, setWebhookAlertEnabled] = useState(false);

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

  if (loading && !data) return <LoadingState label="CHECKING AWS BUDGETS & SPEND..." />;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="BUDGETS & ALERTS"
        subtitle="Track monthly AWS Budgets, threshold triggers (50%, 80%, 100%), and actual month-to-date spending."
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      <div className="nb-card flex items-start gap-3 bg-[#ffe17c] px-4 py-3.5 text-xs font-bold text-[#000000]">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
        <span>{data.important_notice}</span>
      </div>

      <StatusBanner status={data.status} message={data.message} errorCode={data.error_code} dataOrigin={data.data_origin} />

      <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
        <div className="nb-card p-5">
          <div className="text-xs font-bold uppercase">CONFIGURED TARGET BUDGET</div>
          <div className="mt-2 font-display text-3xl font-extrabold">
            {formatUsd(data.configured_target_budget_usd)} /MO
          </div>
        </div>
        <div className="nb-card p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase">ACTUAL MTD SPEND</span>
            <OriginBadge origin={isDemoMode ? "demo" : data.actual_month_spend_usd !== null ? "aws_cached" : "unavailable"} />
          </div>
          <div className="mt-2 font-display text-3xl font-extrabold">
            {formatUsd(data.actual_month_spend_usd, 4)}
          </div>
        </div>
        <div className="nb-card space-y-2.5 p-5">
          <div className="text-xs font-bold uppercase">ALERT CHANNELS</div>
          <div className="flex items-center justify-between text-xs font-bold">
            <span>EMAIL NOTIFICATIONS</span>
            <button
              type="button"
              role="switch"
              aria-checked={emailAlertEnabled}
              onClick={() => setEmailAlertEnabled(!emailAlertEnabled)}
              className={`flex h-7 w-12 items-center rounded-xl border-2 border-[#000000] px-1 ${
                emailAlertEnabled ? "justify-end bg-[#ffe17c]" : "justify-start bg-[#f4f4f5]"
              }`}
            >
              <span className="h-4 w-4 rounded border-2 border-[#000000] bg-[#000000]" />
            </button>
          </div>
          <div className="flex items-center justify-between text-xs font-bold">
            <span>WEBHOOK DIGEST</span>
            <button
              type="button"
              role="switch"
              aria-checked={webhookAlertEnabled}
              onClick={() => setWebhookAlertEnabled(!webhookAlertEnabled)}
              className={`flex h-7 w-12 items-center rounded-xl border-2 border-[#000000] px-1 ${
                webhookAlertEnabled ? "justify-end bg-[#b7c6c2]" : "justify-start bg-[#f4f4f5]"
              }`}
            >
              <span className="h-4 w-4 rounded border-2 border-[#000000] bg-[#000000]" />
            </button>
          </div>
        </div>
      </div>

      {data.budgets.length === 0 ? (
        <EmptyStateCard title="NO LIVE AWS BUDGETS RETURNED" description={data.message} />
      ) : (
        <div className="space-y-4">
          {data.budgets.map((b) => {
            const pct = Math.min(b.utilization_pct ?? 0, 100);
            const barColor = pct >= 80 ? "bg-[#ffe17c]" : "bg-[#b7c6c2]";
            return (
              <div key={b.budget_name} className="nb-card-lg space-y-4 p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="font-display text-lg font-extrabold uppercase">{b.budget_name}</h3>
                    <div className="font-mono text-xs font-bold text-[#000000]/70">
                      {b.budget_type} &middot; {b.time_unit}
                    </div>
                  </div>
                  <div className="text-right font-mono">
                    <div className="font-display text-xl font-extrabold">
                      {formatUsd(b.actual_spend_usd, 2)} / {formatUsd(b.limit_amount_usd, 2)}
                    </div>
                    <div className="text-xs font-bold">
                      REMAINING: {formatUsd(b.remaining_usd, 2)} ({b.utilization_pct ?? "—"}% USED)
                    </div>
                  </div>
                </div>

                {/* Thick 2px black border progress bar (#b7c6c2 safe, #ffe17c >= 80%) */}
                <div className="h-6 w-full overflow-hidden rounded-xl border-2 border-[#000000] bg-[#f4f4f5]">
                  <div className={`h-full border-r-2 border-[#000000] ${barColor}`} style={{ width: `${pct}%` }} />
                </div>

                {b.alerts.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {b.alerts.map((a, idx) => (
                      <div
                        key={idx}
                        className={`nb-badge ${a.triggered ? "bg-[#ffe17c]" : "bg-[#f4f4f5]"}`}
                      >
                        <Bell className="h-3.5 w-3.5" />
                        <span>
                          {a.threshold_pct}% (
                          {a.threshold_usd !== null && a.threshold_usd !== undefined ? formatUsd(a.threshold_usd) : ""}) &middot;{" "}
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
