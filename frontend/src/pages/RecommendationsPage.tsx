import { useEffect, useState } from "react";
import { Lightbulb, Terminal } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { RecommendationsResponse } from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  OriginBadge,
  PageHeader,
  StatusBanner,
  formatUsd,
} from "../components/StatusPrimitives";

export function RecommendationsPage() {
  const { isDemoMode } = useAppSession();
  const [data, setData] = useState<RecommendationsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = async (forceRefresh = false) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      setData(await api.recommendations(forceRefresh, isDemoMode));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode]);

  if (loading && !data) return <LoadingState label="Analyzing 7-day metrics and resource configs..." />;
  if (!data) return null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Optimization Recommendations"
        subtitle="Explainable rule-based recommendations generated from 7-day CloudWatch history. Never auto-executed."
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      <StatusBanner status={data.status} message={data.message} errorCode={data.error_code} dataOrigin={data.data_origin} />

      {data.total_estimated_monthly_savings_usd !== null && data.total_estimated_monthly_savings_usd !== undefined && (
        <div className="cp-card flex flex-wrap items-center justify-between gap-3 p-5">
          <div>
            <div className="text-xs text-slate-400">Total Defensibly Estimated Monthly Savings</div>
            <div className="mt-1 font-mono text-2xl font-semibold text-emerald-400">
              {formatUsd(data.total_estimated_monthly_savings_usd)}/month
            </div>
          </div>
          <OriginBadge origin="estimated" label="Rule-Based Estimate" />
        </div>
      )}

      {data.items.length === 0 ? (
        <EmptyStateCard title="No recommendations currently triggered" description={data.message} />
      ) : (
        <div className="space-y-4">
          {data.items.map((rec) => (
            <div key={rec.rec_key} className="cp-card space-y-3 p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <Lightbulb className="h-5 w-5 text-amber-400" />
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-xs text-sky-300">
                        {rec.resource_type}
                      </span>
                      <span className="font-mono text-sm font-semibold text-slate-100">{rec.resource_id}</span>
                    </div>
                    <div className="mt-0.5 text-xs text-slate-400">
                      Current: <span className="font-mono text-slate-200">{rec.current_configuration}</span> &middot; Window:{" "}
                      {rec.observation_period}
                    </div>
                  </div>
                </div>
                <div className="text-right">
                  <div className="font-mono text-lg font-semibold text-emerald-400">
                    {rec.estimated_monthly_savings_usd !== null && rec.estimated_monthly_savings_usd !== undefined
                      ? `${formatUsd(rec.estimated_monthly_savings_usd)}/mo`
                      : "Savings not quantified"}
                  </div>
                  <div className="mt-0.5 flex justify-end gap-2 text-[11px]">
                    <span className="rounded border border-slate-700 px-2 py-0.5 text-slate-300">
                      Confidence: {rec.confidence_level}
                    </span>
                    <span className="rounded border border-slate-700 px-2 py-0.5 text-slate-300">
                      Risk: {rec.risk_level}
                    </span>
                  </div>
                </div>
              </div>

              <p className="text-sm text-slate-200">{rec.reason}</p>

              <div className="rounded-lg bg-[#0d111a] p-3 text-xs">
                <div className="font-medium text-sky-300">Suggested Action (Manual Review)</div>
                <p className="mt-1 text-slate-300">{rec.suggested_action}</p>
                {rec.savings_note && <p className="mt-1 text-slate-500">{rec.savings_note}</p>}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                <div className="flex items-center gap-1.5 font-mono">
                  <Terminal className="h-3.5 w-3.5 text-slate-500" />
                  <span>{rec.console_action_hint}</span>
                </div>
                <div className="font-mono text-[11px] text-slate-500">
                  Metrics: {JSON.stringify(rec.supporting_metrics)}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
