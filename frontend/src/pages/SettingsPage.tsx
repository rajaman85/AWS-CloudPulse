import React, { useEffect, useState } from "react";
import { CheckCircle2, CloudOff, Shield } from "lucide-react";
import { api } from "../lib/api";
import type { AccountConnectionStatus, AppSettings } from "../types/api";
import { LoadingState, PageHeader } from "../components/StatusPrimitives";

const REGIONS = ["ap-south-1", "us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"];

export function SettingsPage() {
  const [conn, setConn] = useState<AccountConnectionStatus | null>(null);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [regionInput, setRegionInput] = useState("ap-south-1");
  const [budgetInput, setBudgetInput] = useState("5.00");
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const load = async () => {
    const [c, s] = await Promise.all([api.accountStatus(), api.getSettings()]);
    setConn(c);
    setSettings(s);
    setRegionInput(s.aws_region);
    setBudgetInput(String(s.monthly_budget_usd));
  };

  useEffect(() => {
    load();
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg(null);
    try {
      const updated = await api.updateSettings({
        aws_region: regionInput,
        monthly_budget_usd: Number(budgetInput),
      });
      setSettings(updated);
      setConn(await api.accountStatus());
      setSavedMsg("Settings saved and discovery cache cleared.");
    } finally {
      setSaving(false);
    }
  };

  if (!conn || !settings) return <LoadingState label="Checking AWS connection status..." />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="AWS Account Connection & Settings"
        subtitle="Verify backend IAM role / credential status and manage region & budget target preferences."
        onRefresh={load}
      />

      <div className="cp-card p-5">
        <div className="flex items-start gap-3">
          {conn.connected ? (
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
          ) : (
            <CloudOff className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
          )}
          <div className="space-y-1">
            <div className="text-sm font-semibold text-slate-100">
              {conn.connected ? "Connected to AWS STS" : "AWS Connection Unavailable"}
            </div>
            <p className="text-xs text-slate-300">{conn.message}</p>
            <div className="mt-2 grid grid-cols-1 gap-2 pt-2 text-xs text-slate-400 sm:grid-cols-3">
              <div>
                Credential Source: <span className="font-mono text-slate-200">{conn.credential_source}</span>
              </div>
              <div>
                Principal: <span className="font-mono text-slate-200">{conn.caller_arn_type || "Unavailable"}</span>
              </div>
              <div>
                Account ID: <span className="font-mono text-slate-200">{conn.account_id_masked || "Unavailable"}</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <form onSubmit={handleSave} className="cp-card space-y-4 p-5">
        <h2 className="text-sm font-semibold text-slate-100">Platform Configuration</h2>
        {savedMsg && (
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/20 px-3 py-2 text-xs text-emerald-200">
            {savedMsg}
          </div>
        )}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-slate-400">Primary AWS Region</label>
            <select value={regionInput} onChange={(e) => setRegionInput(e.target.value)} className="cp-input font-mono">
              {REGIONS.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Monthly Budget Target (USD)</label>
            <input
              type="number"
              step="0.5"
              min="1"
              value={budgetInput}
              onChange={(e) => setBudgetInput(e.target.value)}
              className="cp-input font-mono"
            />
          </div>
        </div>
        <button type="submit" disabled={saving} className="cp-btn-primary">
          {saving ? "Saving..." : "Save Configuration"}
        </button>
      </form>

      <div className="cp-card flex items-start gap-3 p-5 text-xs text-slate-400">
        <Shield className="mt-0.5 h-5 w-5 shrink-0 text-sky-400" />
        <div className="space-y-1">
          <div className="font-medium text-slate-200">Security &amp; Caching Architecture</div>
          <p>
            AWS access keys are never accepted or stored by the frontend. In production, the backend authenticates via the EC2 IAM Role{" "}
            <span className="font-mono text-slate-200">CloudPulse-EC2-Role</span>. Cost Explorer responses are cached for{" "}
            {Math.round(settings.cost_explorer_cache_ttl_seconds / 3600)} hours to reduce Cost Explorer API costs ($0.01/request).
          </p>
        </div>
      </div>
    </div>
  );
}
