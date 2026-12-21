import React, { useEffect, useState } from "react";
import { AlertTriangle, Bell, Check, Edit3, Plus, ShieldCheck, Trash2 } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type {
  BudgetsResponse,
  ConnectionSummary,
  GuardianBudgetMonitoring,
  GuardianOverview,
  NotificationFeed,
} from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  OriginBadge,
  PageHeader,
  StatusBanner,
  formatDate,
  formatUsd,
} from "../components/StatusPrimitives";

interface DraftThreshold {
  threshold_pct: number;
  metric_type: "ACTUAL" | "FORECASTED";
}

export function BudgetsPage() {
  const { isDemoMode } = useAppSession();
  const [awsBudgets, setAwsBudgets] = useState<BudgetsResponse | null>(null);
  const [guardian, setGuardian] = useState<GuardianOverview | null>(null);
  const [notifications, setNotifications] = useState<NotificationFeed | null>(null);
  const [connections, setConnections] = useState<ConnectionSummary[]>([]);

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Create / Edit Budget Modal Form
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [budgetName, setBudgetName] = useState("Monthly AWS Student Guardrail");
  const [limitUsd, setLimitUsd] = useState(10);
  const [selectedConnId, setSelectedConnId] = useState<number | "">("");
  const [emailEnabled, setEmailEnabled] = useState(true);
  const [inAppEnabled, setInAppEnabled] = useState(true);
  const [thresholds, setThresholds] = useState<DraftThreshold[]>([
    { threshold_pct: 50, metric_type: "ACTUAL" },
    { threshold_pct: 80, metric_type: "ACTUAL" },
    { threshold_pct: 100, metric_type: "ACTUAL" },
  ]);
  const [newThresholdPct, setNewThresholdPct] = useState(90);
  const [newThresholdType, setNewThresholdType] = useState<"ACTUAL" | "FORECASTED">("FORECASTED");

  const load = async (forceRefresh = false) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const [gRes, awsRes, notifRes, connRes] = await Promise.all([
        api.guardianOverview(isDemoMode),
        api.budgets(forceRefresh, isDemoMode),
        api.guardianNotifications().catch(() => ({ unread_count: 0, items: [] })),
        api.connections().catch(() => []),
      ]);
      setGuardian(gRes);
      setAwsBudgets(awsRes);
      setNotifications(notifRes);
      setConnections(connRes.filter((c) => c.connection_status === "connected"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Budget Guardian.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode]);

  const openCreateForm = () => {
    setEditingId(null);
    setBudgetName("Monthly AWS Guardrail");
    setLimitUsd(10);
    setSelectedConnId(connections[0]?.id ?? "");
    setEmailEnabled(true);
    setInAppEnabled(true);
    setThresholds([
      { threshold_pct: 50, metric_type: "ACTUAL" },
      { threshold_pct: 80, metric_type: "ACTUAL" },
      { threshold_pct: 100, metric_type: "ACTUAL" },
    ]);
    setShowForm(true);
  };

  const openEditForm = (b: GuardianBudgetMonitoring) => {
    setEditingId(b.id);
    setBudgetName(b.name);
    setLimitUsd(b.monthly_limit_usd);
    setSelectedConnId(b.aws_connection_id ?? "");
    setEmailEnabled(b.email_alerts_enabled);
    setInAppEnabled(b.in_app_alerts_enabled);
    setThresholds(
      b.thresholds.map((t) => ({
        threshold_pct: t.threshold_pct,
        metric_type: (t.metric_type === "FORECASTED" ? "FORECASTED" : "ACTUAL") as "ACTUAL" | "FORECASTED",
      }))
    );
    setShowForm(true);
  };

  const handleSaveBudget = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const payload = {
        name: budgetName.trim(),
        monthly_limit_usd: Number(limitUsd),
        aws_connection_id: selectedConnId === "" ? null : Number(selectedConnId),
        email_alerts_enabled: emailEnabled,
        in_app_alerts_enabled: inAppEnabled,
        thresholds: thresholds.map((t) => ({
          threshold_pct: t.threshold_pct,
          metric_type: t.metric_type,
          is_enabled: true,
        })),
      };
      if (editingId !== null) {
        await api.guardianUpdateBudget(editingId, payload);
      } else {
        await api.guardianCreateBudget(payload);
      }
      setShowForm(false);
      await load(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save budget.");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteBudget = async (id: number) => {
    await api.guardianDeleteBudget(id);
    await load(false);
  };

  const addCustomThreshold = () => {
    const pct = Math.min(500, Math.max(1, Number(newThresholdPct)));
    if (thresholds.some((t) => t.threshold_pct === pct && t.metric_type === newThresholdType)) return;
    setThresholds([...thresholds, { threshold_pct: pct, metric_type: newThresholdType }].sort((a, b) => a.threshold_pct - b.threshold_pct));
  };

  if (loading && !guardian) return <LoadingState label="LOADING SMART BUDGET GUARDIAN..." />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="SMART BUDGET GUARDIAN"
        subtitle="Proactive monthly budgets, deterministic rolling-average spending forecasts, anomaly warnings, and in-app notifications."
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      {error && <div className="nb-card bg-[#171e19] px-4 py-3 text-xs font-bold text-[#ffe17c]">{error}</div>}

      <div className="nb-card flex flex-wrap items-center justify-between gap-3 bg-[#ffe17c] px-4 py-3.5 text-xs font-bold">
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{guardian?.important_notice}</span>
        </div>
        <button type="button" onClick={openCreateForm} className="nb-btn nb-btn-primary text-xs uppercase">
          <Plus className="h-3.5 w-3.5" /> CREATE MONTHLY BUDGET
        </button>
      </div>

      {guardian && (
        <StatusBanner
          status={guardian.status as "ok" | "empty" | "unavailable" | "error"}
          message={guardian.incomplete_notice}
          dataOrigin={guardian.data_origin as "aws_live" | "aws_cached" | "demo" | "unavailable"}
        />
      )}

      {/* Create / Edit Budget Panel */}
      {showForm && (
        <form onSubmit={handleSaveBudget} className="nb-card-lg space-y-4 bg-[#ffffff] p-5">
          <div className="flex items-center justify-between border-b-2 border-[#000000] pb-2">
            <h2 className="font-display text-base font-extrabold uppercase">
              {editingId ? "EDIT BUDGET GUARDRAIL" : "CREATE MONTHLY BUDGET"}
            </h2>
            <button type="button" onClick={() => setShowForm(false)} className="text-xs font-bold underline">
              CANCEL
            </button>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-bold uppercase">Budget Name</label>
              <input
                type="text"
                value={budgetName}
                onChange={(e) => setBudgetName(e.target.value)}
                className="nb-input text-xs"
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold uppercase">Monthly Limit (USD)</label>
              <input
                type="number"
                step="0.5"
                min="0.5"
                max="1000000"
                value={limitUsd}
                onChange={(e) => setLimitUsd(Number(e.target.value))}
                className="nb-input font-mono text-xs"
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold uppercase">AWS Account Connection</label>
              <select
                value={selectedConnId}
                onChange={(e) => setSelectedConnId(e.target.value ? Number(e.target.value) : "")}
                className="nb-input font-mono text-xs"
              >
                <option value="">Primary Active Connection</option>
                {connections.map((c) => (
                  <option key={c.id} value={c.id}>
                    AWS {c.aws_account_id_masked} ({c.region})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Thresholds Builder */}
          <div className="nb-subcard space-y-3 p-4">
            <div className="text-xs font-bold uppercase">ALERT THRESHOLDS (DEFAULT 50%, 80%, 100% + CUSTOM)</div>
            <div className="flex flex-wrap gap-2">
              {thresholds.map((t, idx) => (
                <span key={idx} className="nb-badge bg-[#ffe17c] font-mono">
                  {t.threshold_pct}% ({t.metric_type})
                  <button
                    type="button"
                    onClick={() => setThresholds(thresholds.filter((_, i) => i !== idx))}
                    className="ml-1 font-bold underline"
                  >
                    x
                  </button>
                </span>
              ))}
            </div>
            <div className="flex flex-wrap items-end gap-2">
              <div>
                <label className="mb-1 block text-[10px] font-bold uppercase">Custom %</label>
                <input
                  type="number"
                  min={1}
                  max={500}
                  value={newThresholdPct}
                  onChange={(e) => setNewThresholdPct(Number(e.target.value))}
                  className="nb-input w-28 py-1 font-mono text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-[10px] font-bold uppercase">Trigger Metric</label>
                <select
                  value={newThresholdType}
                  onChange={(e) => setNewThresholdType(e.target.value as "ACTUAL" | "FORECASTED")}
                  className="nb-input py-1 font-mono text-xs"
                >
                  <option value="ACTUAL">ACTUAL SPEND</option>
                  <option value="FORECASTED">FORECASTED EOM</option>
                </select>
              </div>
              <button type="button" onClick={addCustomThreshold} className="nb-btn nb-btn-sage py-1.5 text-xs uppercase">
                + ADD THRESHOLD
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap gap-4 text-xs font-bold">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={inAppEnabled} onChange={(e) => setInAppEnabled(e.target.checked)} className="h-4 w-4 accent-[#000000]" />
                IN-APP NOTIFICATIONS
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={emailEnabled} onChange={(e) => setEmailEnabled(e.target.checked)} className="h-4 w-4 accent-[#000000]" />
                EMAIL CHANNEL PREFERENCE ({guardian?.email_delivery_status === "smtp_configured" ? "SMTP READY" : "IN-APP ACTIVE / NO SMTP CONFIGURED"})
              </label>
            </div>
            <button type="submit" disabled={saving} className="nb-btn nb-btn-primary text-xs uppercase">
              {saving ? "SAVING..." : editingId ? "SAVE CHANGES" : "CREATE GUARDIAN BUDGET"}
            </button>
          </div>
        </form>
      )}

      {/* Managed Budget Guardian Cards */}
      {guardian && guardian.budgets.length === 0 ? (
        <EmptyStateCard
          title="NO CLOUD-PULSE BUDGETS CONFIGURED YET"
          description="Click CREATE MONTHLY BUDGET above to track real AWS Cost Explorer spend, rolling-average end-of-month forecasts, and proactive alerts."
        />
      ) : (
        <div className="space-y-6">
          {guardian?.budgets.map((b) => {
            const pct = Math.min(b.percentage_consumed ?? 0, 100);
            const barColor = (b.percentage_consumed ?? 0) >= 80 ? "bg-[#ffe17c]" : "bg-[#b7c6c2]";
            return (
              <div key={`${b.id}-${b.name}`} className="nb-card-lg space-y-5 p-5">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b-2 border-[#000000] pb-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <ShieldCheck className="h-5 w-5" />
                      <h3 className="font-display text-xl font-extrabold uppercase">{b.name}</h3>
                      <OriginBadge origin={b.data_origin as "aws_live" | "aws_cached" | "demo" | "unavailable"} />
                    </div>
                    <div className="mt-1 font-mono text-xs font-bold text-[#000000]/75">
                      Target: {b.aws_account_label} &middot; {b.days_elapsed}/{b.days_in_period} days elapsed ({b.days_remaining_in_period} days remaining)
                    </div>
                  </div>
                  {b.id > 0 && (
                    <div className="flex gap-2">
                      <button type="button" onClick={() => openEditForm(b)} className="nb-btn nb-btn-white px-2.5 py-1.5 text-xs">
                        <Edit3 className="h-3.5 w-3.5" /> EDIT
                      </button>
                      <button type="button" onClick={() => handleDeleteBudget(b.id)} className="nb-btn nb-btn-charcoal px-2.5 py-1.5 text-xs">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  )}
                </div>

                {/* Monitoring Metrics Row */}
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                  <div className="nb-subcard bg-[#ffffff] p-3">
                    <div className="text-[10px] font-bold uppercase">TOTAL BUDGET</div>
                    <div className="mt-1 font-display text-xl font-extrabold">{formatUsd(b.monthly_limit_usd)}</div>
                  </div>
                  <div className="nb-subcard bg-[#ffffff] p-3">
                    <div className="text-[10px] font-bold uppercase">AMOUNT SPENT (MTD)</div>
                    <div className="mt-1 font-display text-xl font-extrabold">
                      {b.amount_spent_usd !== null && b.amount_spent_usd !== undefined ? formatUsd(b.amount_spent_usd) : "UNAVAILABLE"}
                    </div>
                  </div>
                  <div className="nb-subcard bg-[#ffffff] p-3">
                    <div className="text-[10px] font-bold uppercase">REMAINING</div>
                    <div className="mt-1 font-display text-xl font-extrabold">
                      {b.remaining_budget_usd !== null && b.remaining_budget_usd !== undefined ? formatUsd(b.remaining_budget_usd) : "—"}
                    </div>
                  </div>
                  <div className="nb-subcard bg-[#ffffff] p-3">
                    <div className="text-[10px] font-bold uppercase">AVG DAILY SPEND</div>
                    <div className="mt-1 font-display text-xl font-extrabold">
                      {b.average_daily_spending_usd !== null && b.average_daily_spending_usd !== undefined
                        ? `${formatUsd(b.average_daily_spending_usd)}/d`
                        : "—"}
                    </div>
                  </div>
                  <div className="nb-subcard bg-[#ffe17c] p-3">
                    <div className="text-[10px] font-bold uppercase">EOM PROJECTION</div>
                    <div className="mt-1 font-display text-xl font-extrabold">
                      {b.forecasted_eom_spend_usd !== null && b.forecasted_eom_spend_usd !== undefined
                        ? formatUsd(b.forecasted_eom_spend_usd)
                        : "UNAVAILABLE"}
                    </div>
                    <div className="font-mono text-[9px] font-bold uppercase">{b.forecast_method}</div>
                  </div>
                </div>

                {/* Progress Bar */}
                <div>
                  <div className="mb-1 flex justify-between font-mono text-xs font-bold">
                    <span>CONSUMED: {b.percentage_consumed ?? "—"}%</span>
                    <span>LIMIT: {formatUsd(b.monthly_limit_usd)}</span>
                  </div>
                  <div className="h-6 w-full overflow-hidden rounded-xl border-2 border-[#000000] bg-[#f4f4f5]">
                    <div className={`h-full border-r-2 border-[#000000] ${barColor}`} style={{ width: `${pct}%` }} />
                  </div>
                  <p className="mt-1.5 text-[11px] font-medium text-[#000000]/80">{b.forecast_explanation}</p>
                </div>

                {/* Threshold Chips & Predictive Warnings */}
                <div className="flex flex-wrap gap-2">
                  {b.thresholds.map((t, i) => (
                    <span key={i} className={`nb-badge font-mono ${t.triggered ? "bg-[#ffe17c]" : "bg-[#f4f4f5]"}`}>
                      <Bell className="h-3 w-3" /> {t.threshold_pct}% ({formatUsd(t.threshold_usd)}) &middot; {t.metric_type}
                      {t.triggered ? " [TRIGGERED]" : ""}
                    </span>
                  ))}
                </div>

                {b.warnings.length > 0 && (
                  <div className="space-y-2">
                    {b.warnings.map((w, idx) => (
                      <div key={idx} className="nb-subcard flex items-start gap-2.5 bg-[#171e19] p-3 text-xs text-[#ffe17c]">
                        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                        <div>
                          <div className="font-bold uppercase">{w.title}</div>
                          <div className="mt-0.5 font-medium text-[#b7c6c2]">{w.message}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {/* Forecast Chart */}
                {b.forecast_series.length > 0 && (
                  <div className="h-56 rounded-xl border-2 border-[#000000] bg-[#ffffff] p-3">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={b.forecast_series}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#00000022" />
                        <XAxis dataKey="day" tick={{ fontSize: 10, fill: "#000000" }} />
                        <YAxis tick={{ fontSize: 10, fill: "#000000" }} />
                        <Tooltip />
                        <ReferenceLine y={b.monthly_limit_usd} stroke="#000000" strokeDasharray="4 4" label="Budget Cap" />
                        <Line type="monotone" dataKey="actual_cumulative_usd" name="Actual Spend ($)" stroke="#000000" strokeWidth={3} dot={false} />
                        <Line type="monotone" dataKey="projected_cumulative_usd" name="Linear/Rolling Projection ($)" stroke="#71866B" strokeWidth={2.5} strokeDasharray="5 5" dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Persisted In-App Notifications Feed */}
      <div className="nb-card-lg space-y-3 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b-2 border-[#000000] pb-2">
          <h2 className="flex items-center gap-2 font-display text-base font-extrabold uppercase">
            <Bell className="h-4 w-4" /> IN-APP GUARDIAN NOTIFICATIONS ({notifications?.unread_count ?? 0} UNREAD)
          </h2>
          {(notifications?.unread_count ?? 0) > 0 && (
            <button
              type="button"
              onClick={async () => {
                await api.guardianMarkAllNotificationsRead();
                setNotifications(await api.guardianNotifications());
              }}
              className="nb-btn nb-btn-yellow px-3 py-1 text-xs uppercase"
            >
              MARK ALL READ
            </button>
          )}
        </div>
        {!notifications || notifications.items.length === 0 ? (
          <EmptyStateCard title="NO NOTIFICATIONS" description="Alerts appear here when budgets cross thresholds, forecasts exceed caps, or spend spikes occur." />
        ) : (
          <div className="space-y-2">
            {notifications.items.map((n) => (
              <div key={n.id} className={`nb-subcard flex items-start justify-between gap-3 p-3 text-xs ${n.is_read ? "bg-[#f4f4f5]" : "bg-[#ffe17c]"}`}>
                <div>
                  <div className="font-bold uppercase">
                    [{n.severity}] {n.title}
                  </div>
                  <div className="mt-1 font-medium">{n.message}</div>
                  <div className="mt-1 font-mono text-[10px] text-[#000000]/70">{formatDate(n.created_at)}</div>
                </div>
                {!n.is_read && (
                  <button
                    type="button"
                    onClick={async () => {
                      await api.guardianMarkNotificationRead(n.id);
                      setNotifications(await api.guardianNotifications());
                    }}
                    className="nb-btn nb-btn-white shrink-0 px-2.5 py-1 text-[11px] uppercase"
                  >
                    <Check className="h-3 w-3" /> READ
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Preserved Native AWS Budgets Snapshot */}
      {awsBudgets && (
        <div className="nb-card-lg space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b-2 border-[#000000] pb-2">
            <h2 className="font-display text-base font-extrabold uppercase">NATIVE AWS BUDGETS SNAPSHOT (READ-ONLY)</h2>
            <OriginBadge origin={awsBudgets.data_origin} />
          </div>
          {awsBudgets.budgets.length === 0 ? (
            <EmptyStateCard title="NO NATIVE AWS BUDGETS RETURNED" description={awsBudgets.message} />
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {awsBudgets.budgets.map((b) => (
                <div key={b.budget_name} className="nb-subcard space-y-2 bg-[#ffffff] p-4 text-xs">
                  <div className="flex justify-between font-bold">
                    <span>{b.budget_name}</span>
                    <span className="font-mono">
                      {formatUsd(b.actual_spend_usd)} / {formatUsd(b.limit_amount_usd)}
                    </span>
                  </div>
                  <div className="h-4 w-full overflow-hidden rounded-lg border-2 border-[#000000] bg-[#f4f4f5]">
                    <div
                      className={`h-full border-r-2 border-[#000000] ${(b.utilization_pct ?? 0) >= 80 ? "bg-[#ffe17c]" : "bg-[#b7c6c2]"}`}
                      style={{ width: `${Math.min(b.utilization_pct ?? 0, 100)}%` }}
                    />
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
