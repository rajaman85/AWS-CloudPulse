import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, CloudOff, KeyRound, Link2, RefreshCw, Shield, Trash2, User } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { AccountConnectionStatus, AppSettings, ConnectionSummary } from "../types/api";
import { LoadingState, PageHeader, ResourceStateBadge, formatDate } from "../components/StatusPrimitives";

const REGIONS = ["ap-south-1", "us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"];

export function SettingsPage({ onAccountDeleted }: { onAccountDeleted: () => void }) {
  const { user, refreshUser, refreshConnectionStatus } = useAppSession();
  const [conn, setConn] = useState<AccountConnectionStatus | null>(null);
  const [connections, setConnections] = useState<ConnectionSummary[]>([]);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [regionInput, setRegionInput] = useState("ap-south-1");
  const [budgetInput, setBudgetInput] = useState("5.00");
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [revocationSteps, setRevocationSteps] = useState<string[] | null>(null);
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
    await refreshConnectionStatus();
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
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

  if (!conn || !settings) return <LoadingState label="LOADING AWS STS SETTINGS..." />;

  const activeConn = connections.find((c) => c.connection_status === "connected");

  return (
    <div className="space-y-6">
      <PageHeader
        title="AWS STS SETTINGS"
        subtitle="Manage your CloudPulse profile, optional TOTP MFA, and connected AWS IAM Role."
        onRefresh={load}
      />

      {msg && (
        <div className="nb-card bg-[#b7c6c2] px-4 py-3 text-xs font-extrabold uppercase text-[#000000]">{msg}</div>
      )}
      {errMsg && (
        <div className="nb-card bg-[#171e19] px-4 py-3 text-xs font-bold text-[#ffe17c]">{errMsg}</div>
      )}

      {/* Profile & TOTP MFA */}
      <div className="nb-card-lg space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border-2 border-[#000000] bg-[#ffe17c]">
              <User className="h-5 w-5" />
            </div>
            <div>
              <h2 className="font-display text-base font-extrabold uppercase">{user.email || user.username}</h2>
              <div className="font-mono text-xs font-bold text-[#000000]/75">
                ROLE: {user.role} &middot; AUTH: {user.auth_provider} &middot; STATUS: {user.account_status}
              </div>
            </div>
          </div>
          {user.auth_provider === "cognito" && (
            <div>
              {user.mfa_enabled ? (
                <button onClick={handleDisableMfa} className="nb-btn nb-btn-yellow text-xs uppercase">
                  <KeyRound className="h-3.5 w-3.5" />
                  DISABLE TOTP MFA
                </button>
              ) : (
                <button onClick={handleSetupMfa} className="nb-btn nb-btn-sage text-xs uppercase">
                  <KeyRound className="h-3.5 w-3.5" />
                  ENABLE TOTP MFA
                </button>
              )}
            </div>
          )}
        </div>

        {totpSecret && (
          <form onSubmit={handleVerifyMfa} className="nb-subcard space-y-3 p-4">
            <div className="text-xs font-bold">
              Add this secret key manually in Google Authenticator / Authy, then enter the 6-digit code:
            </div>
            <div className="font-mono text-sm font-bold">{totpSecret}</div>
            <div className="flex flex-wrap gap-2">
              <input
                type="text"
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                placeholder="123456"
                className="nb-input max-w-[180px] font-mono"
                required
              />
              <button type="submit" className="nb-btn nb-btn-primary text-xs uppercase">
                VERIFY &amp; ENABLE
              </button>
            </div>
          </form>
        )}
      </div>

      {/* Connected AWS Account */}
      <div className="nb-card-lg space-y-4 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            {conn.connected ? (
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#000000]" />
            ) : (
              <CloudOff className="mt-0.5 h-5 w-5 shrink-0 text-[#000000]" />
            )}
            <div className="space-y-1">
              <div className="font-display text-base font-extrabold uppercase">
                {conn.connected ? `CONNECTED AWS (${conn.account_id_masked})` : "NO ACTIVE AWS ACCOUNT CONNECTED"}
              </div>
              <p className="text-xs font-medium">{conn.message}</p>
              <div className="grid grid-cols-1 gap-2 pt-2 font-mono text-xs font-bold sm:grid-cols-3">
                <div>VERIFIED: {formatDate(conn.last_verified_at)}</div>
                <div>SYNCED: {formatDate(conn.last_synced_at)}</div>
                <div>REGION: {conn.region}</div>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            {activeConn ? (
              <>
                <button onClick={() => handleVerify(activeConn.id)} className="nb-btn nb-btn-sage text-xs uppercase">
                  VERIFY STS
                </button>
                <button onClick={handleRefreshData} className="nb-btn nb-btn-yellow text-xs uppercase">
                  <RefreshCw className="h-3.5 w-3.5" />
                  REFRESH DATA
                </button>
                <button onClick={() => handleDisconnect(activeConn.id)} className="nb-btn nb-btn-charcoal text-xs uppercase">
                  DISCONNECT
                </button>
              </>
            ) : (
              <Link to="/connect-aws" className="nb-btn nb-btn-primary text-xs uppercase">
                <Link2 className="h-3.5 w-3.5" />
                CONNECT AWS ACCOUNT &rarr;
              </Link>
            )}
          </div>
        </div>

        {revocationSteps && (
          <div className="nb-subcard bg-[#ffe17c] p-4 text-xs font-bold">
            <div className="uppercase">Optional Cleanup in Your AWS Account:</div>
            <ul className="mt-1 list-disc space-y-1 pl-4 font-medium">
              {revocationSteps.map((step, idx) => (
                <li key={idx}>{step}</li>
              ))}
            </ul>
          </div>
        )}

        {connections.length > 0 && (
          <div className="border-t-2 border-[#000000] pt-3">
            <div className="mb-2 text-xs font-bold uppercase">All Your Connections</div>
            <div className="space-y-2 text-xs">
              {connections.map((c) => (
                <div key={c.id} className="nb-subcard flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5">
                  <span className="font-mono font-bold">
                    {c.aws_account_id_masked} ({c.region})
                  </span>
                  <div className="flex items-center gap-2">
                    <ResourceStateBadge state={c.connection_status} />
                    {c.connection_status !== "connected" && (
                      <Link to="/connect-aws" className="font-bold underline">
                        RECONNECT
                      </Link>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {activeConn && (
        <form onSubmit={handleSave} className="nb-card space-y-4 p-5">
          <h2 className="font-display text-base font-extrabold uppercase">CONNECTED ACCOUNT PREFERENCES</h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-bold uppercase">Active AWS Region</label>
              <select value={regionInput} onChange={(e) => setRegionInput(e.target.value)} className="nb-input font-mono">
                {REGIONS.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-bold uppercase">Monthly Budget Target (USD)</label>
              <input
                type="number"
                step="0.5"
                min="1"
                value={budgetInput}
                onChange={(e) => setBudgetInput(e.target.value)}
                className="nb-input font-mono"
              />
            </div>
          </div>
          <button type="submit" disabled={saving} className="nb-btn nb-btn-primary text-xs uppercase">
            {saving ? "SAVING..." : "SAVE CONFIGURATION"}
          </button>
        </form>
      )}

      <div className="nb-card flex items-start gap-3 bg-[#b7c6c2] p-4 text-xs font-bold">
        <Shield className="mt-0.5 h-5 w-5 shrink-0" />
        <p>
          Tenant Isolation: Every API query validates your session on the backend, assumes only your verified IAM role using your unique ExternalId, and isolates all cached resources, metrics, costs, and recommendations strictly to your user account.
        </p>
      </div>

      {user.role !== "admin" && (
        <div className="nb-card space-y-3 bg-[#ffffff] p-5">
          <h3 className="font-display text-base font-extrabold uppercase">DANGER ZONE: DELETE ACCOUNT</h3>
          <p className="text-xs font-medium">
            Permanently deletes your CloudPulse user profile, Cognito user, and all saved AWS connections and cached data.
          </p>
          {!confirmDelete ? (
            <button onClick={() => setConfirmDelete(true)} className="nb-btn nb-btn-charcoal text-xs uppercase">
              <Trash2 className="h-3.5 w-3.5" />
              DELETE MY ACCOUNT
            </button>
          ) : (
            <div className="flex flex-wrap gap-2">
              <button onClick={handleDeleteAccount} className="nb-btn nb-btn-charcoal text-xs uppercase">
                CONFIRM PERMANENT DELETION
              </button>
              <button onClick={() => setConfirmDelete(false)} className="nb-btn nb-btn-white text-xs uppercase">
                CANCEL
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
