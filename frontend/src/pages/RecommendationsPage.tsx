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

  if (loading && !data) return <LoadingState label="ANALYZING 7-DAY METRICS & CONFIGS..." />;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="OPTIMIZATION RECOMMENDATIONS"
        subtitle="Explainable rule-based recommendations generated from 7-day CloudWatch history. Never auto-executed."
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      <StatusBanner status={data.status} message={data.message} errorCode={data.error_code} dataOrigin={data.data_origin} />

      {data.total_estimated_monthly_savings_usd !== null && data.total_estimated_monthly_savings_usd !== undefined && (
        <div className="nb-card flex flex-wrap items-center justify-between gap-3 bg-[#ffe17c] p-5">
          <div>
            <div className="text-xs font-bold uppercase">TOTAL ESTIMATED MONTHLY SAVINGS</div>
            <div className="mt-1 font-display text-3xl font-extrabold">
              {formatUsd(data.total_estimated_monthly_savings_usd)}/MO
            </div>
          </div>
          <OriginBadge origin={isDemoMode ? "demo" : "estimated"} label={isDemoMode ? "DEMO DATA" : "RULE ESTIMATE"} />
        </div>
      )}

      {data.items.length === 0 ? (
        <EmptyStateCard title="NO RECOMMENDATIONS CURRENTLY TRIGGERED" description={data.message} />
      ) : (
        <div className="space-y-4">
          {data.items.map((rec) => (
            <div key={rec.rec_key} className="nb-card-lg space-y-3 p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border-2 border-[#000000] bg-[#ffe17c]">
                    <Lightbulb className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="nb-badge bg-[#ffe17c]">[{rec.resource_type}]</span>
                      <span className="font-mono text-sm font-bold">{rec.resource_id}</span>
                    </div>
                    <div className="mt-1 text-xs font-bold text-[#000000]/75">
                      CURRENT: <span className="font-mono">{rec.current_configuration}</span> &middot; WINDOW:{" "}
                      {rec.observation_period}
                    </div>
                  </div>
                </div>
                <div className="text-right">
                  <div className="font-display text-xl font-extrabold">
                    {rec.estimated_monthly_savings_usd !== null && rec.estimated_monthly_savings_usd !== undefined
                      ? `SAVE ${formatUsd(rec.estimated_monthly_savings_usd)}/MO`
                      : "MANUAL REVIEW"}
                  </div>
                  <div className="mt-1 flex justify-end gap-2">
                    <span className="nb-badge bg-[#b7c6c2]">CONF: {rec.confidence_level}</span>
                    <span className="nb-badge bg-[#f4f4f5]">RISK: {rec.risk_level}</span>
                  </div>
                </div>
              </div>

              <p className="text-sm font-medium">{rec.reason}</p>

              <div className="nb-subcard p-3.5 text-xs">
                <div className="font-bold uppercase">Suggested Action (Manual AWS Console Review)</div>
                <p className="mt-1 font-medium">{rec.suggested_action}</p>
                {rec.savings_note && <p className="mt-1 text-[#000000]/70">{rec.savings_note}</p>}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono">
                <div className="flex items-center gap-1.5 font-bold">
                  <Terminal className="h-3.5 w-3.5" />
                  <span>{rec.console_action_hint}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
