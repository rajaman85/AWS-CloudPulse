import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, History, Search, Send, Sparkles, Trash2 } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { BillingOverview, InvestigationResult } from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  OriginBadge,
  PageHeader,
  StatusBanner,
  formatDate,
  formatUsd,
} from "../components/StatusPrimitives";

const SAMPLE_QUESTIONS = [
  "Where are my AWS credits being used?",
  "Why did my AWS bill increase?",
  "Which service costs me the most?",
  "What changed compared with last month?",
  "Which region has the highest spending?",
  "What are my biggest potential savings?",
  "Explain my EC2 spending.",
  "Am I likely to exceed my monthly budget?",
];

export function BillDetectivePage() {
  const { isDemoMode } = useAppSession();
  const [overview, setOverview] = useState<BillingOverview | null>(null);
  const [history, setHistory] = useState<InvestigationResult[]>([]);
  const [activeResult, setActiveResult] = useState<InvestigationResult | null>(null);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(true);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, hist] = await Promise.all([
        api.billDetectiveOverview(isDemoMode),
        api.billDetectiveHistory().catch(() => []),
      ]);
      setOverview(ov);
      setHistory(hist);
      if (!activeResult && hist.length > 0 && !isDemoMode) {
        setActiveResult(hist[0]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Bill Detective.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode]);

  const askQuestion = async (qText: string) => {
    const clean = qText.trim();
    if (!clean) return;
    setAsking(true);
    setError(null);
    try {
      const res = await api.billDetectiveInvestigate({ question: clean, demo: isDemoMode });
      setActiveResult(res);
      setQuestion("");
      if (!isDemoMode) {
        setHistory(await api.billDetectiveHistory());
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Billing investigation failed.");
    } finally {
      setAsking(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    askQuestion(question);
  };

  const handleDeleteHistory = async (id: number) => {
    await api.billDetectiveDeleteHistory(id);
    const updated = await api.billDetectiveHistory();
    setHistory(updated);
    if (activeResult?.id === id) setActiveResult(updated[0] ?? null);
  };

  if (loading && !overview) return <LoadingState label="INVESTIGATING AWS BILLING DATA..." />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="BILL DETECTIVE AI"
        subtitle="Explainable Cost Explorer root-cause investigations backed by real billing, utilization, and budget telemetry."
        onRefresh={loadAll}
        refreshing={loading}
      />

      {error && <div className="nb-card bg-[#171e19] px-4 py-3 text-xs font-bold text-[#ffe17c]">{error}</div>}

      {overview && (
        <>
          <div className="nb-card flex flex-wrap items-center justify-between gap-2 bg-[#ffe17c] px-4 py-3 text-xs font-bold">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{overview.incomplete_notice}</span>
            </div>
            <OriginBadge origin={overview.data_origin as "aws_live" | "aws_cached" | "demo" | "unavailable"} />
          </div>

          <StatusBanner
            status={overview.status as "ok" | "empty" | "unavailable" | "error"}
            message={overview.message}
            dataOrigin={overview.data_origin as "aws_live" | "aws_cached" | "demo" | "unavailable"}
          />

          {/* Billing Overview KPI Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="nb-card p-5">
              <div className="text-xs font-bold uppercase">CURRENT MONTH (MTD)</div>
              <div className="mt-2 font-display text-3xl font-extrabold">
                {overview.current_month_spend_usd !== null && overview.current_month_spend_usd !== undefined
                  ? formatUsd(overview.current_month_spend_usd)
                  : "UNAVAILABLE"}
              </div>
              {(overview.credits_applied_current_month_usd ?? 0) > 0 && (
                <div className="mt-1 font-mono text-[10px] font-bold">
                  CREDITS: -{formatUsd(overview.credits_applied_current_month_usd)} &middot; NET: {formatUsd(overview.net_current_month_spend_usd ?? 0)}
                </div>
              )}
            </div>
            <div className="nb-card p-5">
              <div className="text-xs font-bold uppercase">PREVIOUS MONTH</div>
              <div className="mt-2 font-display text-3xl font-extrabold">
                {overview.previous_month_spend_usd !== null && overview.previous_month_spend_usd !== undefined
                  ? formatUsd(overview.previous_month_spend_usd)
                  : "UNAVAILABLE"}
              </div>
            </div>
            <div className="nb-card bg-[#ffe17c] p-5">
              <div className="text-xs font-bold uppercase">MOM CHANGE</div>
              <div className="mt-2 font-display text-3xl font-extrabold">
                {overview.month_over_month_pct !== null && overview.month_over_month_pct !== undefined
                  ? `${overview.month_over_month_pct >= 0 ? "+" : ""}${overview.month_over_month_pct}%`
                  : "—"}
              </div>
              <div className="mt-1 font-mono text-xs font-bold">
                {overview.month_over_month_delta_usd !== null && overview.month_over_month_delta_usd !== undefined
                  ? `${overview.month_over_month_delta_usd >= 0 ? "+" : ""}${formatUsd(overview.month_over_month_delta_usd)}`
                  : ""}
              </div>
            </div>
            <div className="nb-card bg-[#b7c6c2] p-5">
              <div className="text-xs font-bold uppercase">FORECASTED EOM SPEND</div>
              <div className="mt-2 font-display text-3xl font-extrabold">
                {overview.forecasted_monthly_spend_usd !== null && overview.forecasted_monthly_spend_usd !== undefined
                  ? formatUsd(overview.forecasted_monthly_spend_usd)
                  : "UNAVAILABLE"}
              </div>
              <div className="mt-1 font-mono text-[10px] font-bold uppercase">{overview.forecast_source}</div>
            </div>
          </div>

          {/* Daily Trend & Largest Service Increases */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="nb-card-lg p-5 lg:col-span-7">
              <h2 className="mb-3 font-display text-base font-extrabold uppercase">DAILY SPENDING TREND</h2>
              {overview.daily_trend.length === 0 ? (
                <EmptyStateCard title="NO DAILY SERIES" description="Daily Cost Explorer points are unavailable or empty." />
              ) : (
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={overview.daily_trend}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#00000022" />
                      <XAxis dataKey="period_start" tick={{ fontSize: 10, fill: "#000000" }} />
                      <YAxis tick={{ fontSize: 10, fill: "#000000" }} />
                      <Tooltip />
                      <Area
                        type="monotone"
                        dataKey="amount"
                        name="Daily Spend ($)"
                        stroke="#000000"
                        strokeWidth={2.5}
                        fill="#ffe17c"
                        fillOpacity={0.85}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="nb-card-lg space-y-3 p-5 lg:col-span-5">
              <h2 className="font-display text-base font-extrabold uppercase">LARGEST COST MOVERS (MOM)</h2>
              {overview.largest_increases.length === 0 ? (
                <EmptyStateCard title="NO MOM DELTAS" description="No service-level deltas found between previous month and current MTD." />
              ) : (
                <div className="space-y-2">
                  {overview.largest_increases.slice(0, 5).map((d) => (
                    <div key={d.service} className="nb-subcard flex items-center justify-between gap-2 bg-[#ffffff] p-2.5 text-xs">
                      <div className="min-w-0">
                        <div className="truncate font-bold">{d.service}</div>
                        <div className="font-mono text-[10px] text-[#000000]/70">
                          {formatUsd(d.previous_month_usd)} → {formatUsd(d.current_month_usd)}
                        </div>
                      </div>
                      <span className={`nb-badge shrink-0 font-mono ${d.delta_usd > 0 ? "bg-[#ffe17c]" : "bg-[#b7c6c2]"}`}>
                        {d.delta_usd >= 0 ? "+" : ""}
                        {formatUsd(d.delta_usd)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      )}

      {/* Conversational Investigation Box */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-5 lg:col-span-8">
          <div className="nb-card-lg space-y-4 p-5">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-base font-extrabold uppercase">ASK BILL DETECTIVE</h2>
              <span className="nb-badge bg-[#b7c6c2]">
                <Sparkles className="h-3.5 w-3.5" /> DETERMINISTIC EVIDENCE ENGINE
              </span>
            </div>

            <form onSubmit={handleSubmit} className="flex flex-col gap-2 sm:flex-row">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2" />
                <input
                  type="text"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask: Why did my AWS bill increase? Explain my EC2 spending..."
                  className="nb-input pl-9 text-xs"
                  required
                />
              </div>
              <button type="submit" disabled={asking} className="nb-btn nb-btn-primary text-xs uppercase">
                <Send className="h-3.5 w-3.5" /> {asking ? "ANALYZING..." : "INVESTIGATE →"}
              </button>
            </form>

            <div className="flex flex-wrap gap-2">
              {SAMPLE_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={asking}
                  onClick={() => askQuestion(q)}
                  className="nb-btn nb-btn-white px-2.5 py-1 text-[11px]"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>

          {/* Structured Finding & Evidence */}
          {activeResult && (
            <div className="nb-card-lg space-y-4 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b-2 border-[#000000] pb-3">
                <div>
                  <div className="text-[11px] font-bold uppercase text-[#000000]/70">QUESTION</div>
                  <h3 className="font-display text-lg font-extrabold">{activeResult.question}</h3>
                </div>
                <div className="flex items-center gap-2">
                  <OriginBadge origin={activeResult.data_origin as "aws_live" | "aws_cached" | "demo" | "unavailable"} />
                  <span className="nb-badge bg-[#ffe17c] uppercase">CONFIDENCE: {activeResult.confidence_level}</span>
                </div>
              </div>

              <div className="nb-subcard bg-[#ffe17c] p-4">
                <div className="text-[11px] font-bold uppercase">MAIN FINDING</div>
                <p className="mt-1 text-sm font-bold leading-relaxed">{activeResult.main_finding}</p>
              </div>

              {activeResult.supporting_evidence.length > 0 && (
                <div>
                  <div className="mb-2 text-xs font-bold uppercase">SUPPORTING EVIDENCE</div>
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    {activeResult.supporting_evidence.map((ev, i) => (
                      <div key={i} className="nb-subcard bg-[#ffffff] p-3 text-xs">
                        <div className="font-bold uppercase text-[#000000]/70">{ev.label}</div>
                        <div className="mt-1 font-mono text-sm font-bold">{ev.value}</div>
                        <div className="mt-0.5 font-mono text-[10px] text-[#000000]/60">Source: {ev.source}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="nb-subcard bg-[#ffffff] p-4">
                  <div className="text-xs font-bold uppercase">POSSIBLE CAUSES</div>
                  <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs font-medium">
                    {activeResult.possible_causes.map((c, idx) => (
                      <li key={idx}>{c}</li>
                    ))}
                  </ul>
                </div>
                <div className="nb-subcard bg-[#b7c6c2] p-4">
                  <div className="text-xs font-bold uppercase">RECOMMENDED ACTIONS</div>
                  <ul className="mt-2 space-y-1.5 text-xs font-bold">
                    {activeResult.recommended_actions.map((a, idx) => (
                      <li key={idx} className="flex items-start gap-1.5">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>{a}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Right: User-Scoped History */}
        <div className="nb-card-lg space-y-3 p-5 lg:col-span-4">
          <div className="flex items-center justify-between border-b-2 border-[#000000] pb-2">
            <h2 className="flex items-center gap-2 font-display text-sm font-extrabold uppercase">
              <History className="h-4 w-4" /> INVESTIGATION HISTORY
            </h2>
            <span className="nb-badge bg-[#ffe17c]">{history.length}</span>
          </div>
          {history.length === 0 ? (
            <EmptyStateCard title="NO SAVED INVESTIGATIONS" description="Ask a billing question to save your investigation log." />
          ) : (
            <div className="max-h-[540px] space-y-2.5 overflow-y-auto">
              {history.map((item) => (
                <div
                  key={item.id}
                  onClick={() => setActiveResult(item)}
                  className={`nb-subcard cursor-pointer p-3 text-xs transition ${
                    activeResult?.id === item.id ? "bg-[#ffe17c]" : "bg-[#ffffff] hover:bg-[#f4f4f5]"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-bold">{item.question}</div>
                    {item.id && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeleteHistory(item.id!);
                        }}
                        className="rounded border border-[#000000] bg-[#ffffff] p-1"
                        title="Delete investigation"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    )}
                  </div>
                  <div className="mt-1 line-clamp-2 text-[11px] font-medium text-[#000000]/80">{item.main_finding}</div>
                  <div className="mt-1 font-mono text-[10px] text-[#000000]/60">{formatDate(item.created_at)}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
