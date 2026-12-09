import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, CloudOff, KeyRound, Link2, RefreshCw, Shield, Trash2, User } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { AccountConnectionStatus, AppSettings, ConnectionSummary } from "../types/api";
import { LoadingState, PageHeader, ResourceStateBadge, formatDate } from "../components/StatusPrimitives";

const REGIONS = ["ap-south-1", "us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"];

export function SettingsPage({ onAccountDeleted }: { onAccountDeleted: () => void }) {
  const { user, refreshUser } = useAppSession();
  const [conn, setConn] = useState<AccountConnectionStatus | null>(null);
  const [connections, setConnections] = useState<ConnectionSummary[]>([]);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [regionInput, setRegionInput] = useState("ap-south-1");
  const [budgetInput, setBudgetInput] = useState("5.00");
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [revocationSteps, setRevocationSteps] = useState<string[] | null>(null);

  // TOTP MFA state
  const [totpSecret, setTotpSecret] = useState<string | null>(null);
  const [totpCode, setTotpCode] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  const load = async () => {
    const [c, list, s] = await Promise.all([api.accountStatus(), api.connections(), api.getSettings()]);
    setConn(c);
    setConnections(list);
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
    setMsg(null);
    setErrMsg(null);
    try {
      const updated = await api.updateSettings({
        aws_region: regionInput,
        monthly_budget_usd: Number(budgetInput),
      });
      setSettings(updated);
      await load();
      setMsg("Connection preferences saved and discovery cache cleared.");
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  };

  const handleVerify = async (connId: number) => {
    setErrMsg(null);
    setMsg(null);
    try {
      await api.verifyConnection(connId);
      await load();
      setMsg("Cross-account STS AssumeRole verified successfully.");
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Connection verification failed.");
    }
  };

  const handleRefreshData = async () => {
    setErrMsg(null);
    setMsg(null);
    try {
      await api.refreshAll();
      await load();
      setMsg("Refreshed AWS resources from your connected account.");
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Refresh failed.");
    }
  };

  const handleDisconnect = async (connId: number) => {
    setErrMsg(null);
    setMsg(null);
    try {
      const res = await api.disconnectConnection(connId);
      setRevocationSteps(res.revocation_instructions);
      await load();
      setMsg(`Disconnected AWS account ${res.aws_account_id_masked} and purged cached data.`);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Disconnect failed.");
    }
  };

  const handleSetupMfa = async () => {
    setErrMsg(null);
    try {
      const res = await api.setupMfa();
      setTotpSecret(res.secret_code);
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Unable to initiate MFA setup.");
    }
  };

  const handleVerifyMfa = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    try {
      await api.verifyMfa(totpCode);
      setTotpSecret(null);
      setTotpCode("");
      await refreshUser();
      setMsg("Authenticator App (TOTP) MFA enabled.");
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Invalid TOTP code.");
    }
  };

  const handleDisableMfa = async () => {
    setErrMsg(null);
    try {
      await api.disableMfa();
      await refreshUser();
      setMsg("TOTP MFA disabled.");
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Failed to disable MFA.");
    }
  };

  const handleDeleteAccount = async () => {
    setErrMsg(null);
    try {
      await api.deleteAccount();
      onAccountDeleted();
    } catch (err) {
      setErrMsg(err instanceof Error ? err.message : "Account deletion failed.");
    }
  };

  if (!conn || !settings) return <LoadingState label="Loading profile and AWS connections..." />;

  const activeConn = connections.find((c) => c.connection_status === "connected");

  return (
    <div className="space-y-6">
      <PageHeader
        title="Profile & AWS Connection Management"
        subtitle="Manage your CloudPulse account, optional MFA, connected AWS account, and synchronization preferences."
        onRefresh={load}
      />

      {msg && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/20 px-4 py-2.5 text-xs text-emerald-200">
          {msg}
        </div>
      )}
      {errMsg && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-950/25 px-4 py-2.5 text-xs text-rose-200">
          {errMsg}
        </div>
      )}

      {/* User Profile & TOTP MFA */}
      <div className="cp-card space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <User className="h-5 w-5 text-sky-400" />
            <div>
              <h2 className="text-sm font-semibold text-slate-100">{user.email || user.username}</h2>
              <div className="text-xs text-slate-400">
                Role: <span className="font-mono text-slate-200">{user.role}</span> &middot; Auth:{" "}
                <span className="font-mono text-slate-200">{user.auth_provider}</span> &middot; Status:{" "}
                <span className="font-mono text-emerald-300">{user.account_status}</span>
              </div>
            </div>
          </div>
          {user.auth_provider === "cognito" && (
            <div className="flex items-center gap-2">
              {user.mfa_enabled ? (
                <button onClick={handleDisableMfa} className="cp-btn-secondary text-xs">
                  <KeyRound className="h-3.5 w-3.5 text-amber-400" />
                  Disable TOTP MFA
                </button>
              ) : (
                <button onClick={handleSetupMfa} className="cp-btn-secondary text-xs">
                  <KeyRound className="h-3.5 w-3.5 text-sky-400" />
                  Enable Authenticator MFA
                </button>
              )}
            </div>
          )}
        </div>

        {totpSecret && (
          <form onSubmit={handleVerifyMfa} className="space-y-3 rounded-lg border border-sky-500/30 bg-[#0d111a] p-4">
            <div className="text-xs text-slate-300">
              Add this secret key manually in Google Authenticator / Authy, then enter the 6-digit code:
            </div>
            <div className="font-mono text-sm font-semibold text-sky-300">{totpSecret}</div>
            <div className="flex gap-2">
              <input
                type="text"
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                placeholder="123456"
                className="cp-input max-w-[180px] font-mono"
                required
              />
              <button type="submit" className="cp-btn-primary text-xs">
                Verify &amp; Enable MFA
              </button>
            </div>
          </form>
        )}
      </div>

      {/* Active AWS Connection */}
      <div className="cp-card space-y-4 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            {conn.connected ? (
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
            ) : (
              <CloudOff className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
            )}
            <div className="space-y-1">
              <div className="text-sm font-semibold text-slate-100">
                {conn.connected ? `Connected AWS Account (${conn.account_id_masked})` : "No Active AWS Account Connected"}
              </div>
              <p className="text-xs text-slate-300">{conn.message}</p>
              <div className="grid grid-cols-1 gap-2 pt-2 text-xs text-slate-400 sm:grid-cols-3">
                <div>Last Verified: {formatDate(conn.last_verified_at)}</div>
                <div>Last Synced: {formatDate(conn.last_synced_at)}</div>
                <div>Region: <span className="font-mono text-slate-200">{conn.region}</span></div>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            {activeConn ? (
              <>
                <button onClick={() => handleVerify(activeConn.id)} className="cp-btn-secondary text-xs">
                  Verify Connection
                </button>
                <button onClick={handleRefreshData} className="cp-btn-secondary text-xs">
                  <RefreshCw className="h-3.5 w-3.5" />
                  Refresh Data
                </button>
                <button
                  onClick={() => handleDisconnect(activeConn.id)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-950/30 px-3 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-900/40"
                >
                  Disconnect
                </button>
              </>
            ) : (
              <Link to="/connect-aws" className="cp-btn-primary text-xs">
                <Link2 className="h-3.5 w-3.5" />
                Connect / Reconnect AWS Account
              </Link>
            )}
          </div>
        </div>

        {revocationSteps && (
          <div className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-4 text-xs text-amber-200">
            <div className="font-semibold">Optional Cleanup in Your AWS Account:</div>
            <ul className="mt-1 list-disc space-y-1 pl-4">
              {revocationSteps.map((step, idx) => (
                <li key={idx}>{step}</li>
              ))}
            </ul>
          </div>
        )}

        {connections.length > 0 && (
          <div className="border-t border-[#1e2637] pt-3">
            <div className="mb-2 text-xs font-medium text-slate-400">All Your Connections</div>
            <div className="space-y-2 text-xs">
              {connections.map((c) => (
                <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[#0d111a] px-3 py-2">
                  <span className="font-mono text-slate-200">
                    {c.aws_account_id_masked} ({c.region})
                  </span>
                  <div className="flex items-center gap-2">
                    <ResourceStateBadge state={c.connection_status} />
                    {c.connection_status !== "connected" && (
                      <Link to="/connect-aws" className="text-sky-400 hover:text-sky-300">
                        Reconnect
                      </Link>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Preferences */}
      {activeConn && (
        <form onSubmit={handleSave} className="cp-card space-y-4 p-5">
          <h2 className="text-sm font-semibold text-slate-100">Connected Account Preferences</h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-slate-400">Active AWS Region</label>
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
      )}

      <div className="cp-card flex items-start gap-3 p-5 text-xs text-slate-400">
        <Shield className="mt-0.5 h-5 w-5 shrink-0 text-sky-400" />
        <p>
          Tenant Isolation: Every API query validates your session on the backend, assumes only your verified IAM role using your unique ExternalId, and isolates all cached resources, metrics, costs, and recommendations strictly to your user account.
        </p>
      </div>

      {user.role !== "admin" && (
        <div className="cp-card border-rose-500/20 p-5">
          <h3 className="text-sm font-semibold text-rose-300">Danger Zone: Delete Account</h3>
          <p className="mt-1 text-xs text-slate-400">
            Permanently deletes your CloudPulse user profile, Cognito user, and all saved AWS connections and cached data.
          </p>
          {!confirmDelete ? (
            <button
              onClick={() => setConfirmDelete(true)}
              className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-950/30 px-3 py-1.5 text-xs text-rose-200 hover:bg-rose-900/40"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Delete My Account
            </button>
          ) : (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button
                onClick={handleDeleteAccount}
                className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
              >
                Confirm Permanent Deletion
              </button>
              <button onClick={() => setConfirmDelete(false)} className="cp-btn-secondary text-xs">
                Cancel
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
