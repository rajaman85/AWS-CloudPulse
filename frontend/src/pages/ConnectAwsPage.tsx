import React, { useEffect, useState } from "react";
import { CheckCircle2, Copy, ExternalLink, Lock, ShieldCheck, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { ConnectionSummary, OnboardingStartResponse } from "../types/api";
import { PageHeader, ResourceStateBadge, formatDate } from "../components/StatusPrimitives";

const REGIONS = ["ap-south-1", "us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"];

export function ConnectAwsPage({
  initialDraft,
}: {
  initialDraft?: { roleArn: string; externalId: string; region: string } | null;
}) {
  const { refreshConnectionStatus } = useAppSession();
  const [accountId, setAccountId] = useState(() => {
    const match = initialDraft?.roleArn.match(/^arn:aws:iam::(\d{12}):role\//);
    return match ? match[1] : "";
  });
  const [region, setRegion] = useState(initialDraft?.region || "ap-south-1");
  const [onboarding, setOnboarding] = useState<OnboardingStartResponse | null>(null);
  const [roleArn, setRoleArn] = useState(initialDraft?.roleArn || "");
  const [connections, setConnections] = useState<ConnectionSummary[]>([]);
  const [verifiedConn, setVerifiedConn] = useState<ConnectionSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedMsg, setCopiedMsg] = useState<string | null>(null);

  const loadConnections = async () => {
    try {
      const list = await api.connections();
      setConnections(list);
      const active = list.find((c) => c.connection_status === "connected") || null;
      setVerifiedConn(active);
      await refreshConnectionStatus();
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadConnections();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleStart = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.startOnboarding(accountId.trim(), region);
      setOnboarding(res);
      if (!roleArn.trim()) {
        setRoleArn(`arn:aws:iam::${accountId.trim()}:role/${res.recommended_role_name}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate onboarding parameters.");
    } finally {
      setLoading(false);
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!onboarding) return;
    setError(null);
    setLoading(true);
    try {
      const res = await api.verifyOnboarding({
        connection_id: onboarding.connection_id,
        aws_account_id: accountId.trim(),
        role_arn: roleArn.trim(),
        region,
      });
      setVerifiedConn(res);
      setOnboarding(null);
      await loadConnections();
    } catch (err) {
      setError(err instanceof Error ? err.message : "STS AssumeRole verification failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleDisconnect = async (connId: number) => {
    setError(null);
    setLoading(true);
    try {
      await api.disconnectConnection(connId);
      setVerifiedConn(null);
      await loadConnections();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to disconnect.");
    } finally {
      setLoading(false);
    }
  };

  const copyText = (text: string, label: string) => {
    navigator.clipboard.writeText(text);
    setCopiedMsg(`${label.toUpperCase()} COPIED`);
    setTimeout(() => setCopiedMsg(null), 2000);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="CONNECT AWS ACCOUNT"
        subtitle="Zero-key Cross-Account IAM Role onboarding via AWS STS AssumeRole + unique ExternalId."
      />

      {error && (
        <div className="nb-card bg-[#171e19] px-4 py-3 text-sm font-bold text-[#ffe17c]">{error}</div>
      )}
      {copiedMsg && (
        <div className="nb-card bg-[#b7c6c2] px-4 py-2 text-xs font-extrabold uppercase text-[#000000]">
          {copiedMsg}
        </div>
      )}

      {/* Step 1: Explanation */}
      <div className="nb-card bg-[#ffe17c] p-5">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border-2 border-[#000000] bg-[#000000] text-[#ffe17c]">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <span className="nb-badge bg-[#ffffff]">[STEP 1 · READ-ONLY IAM ROLE]</span>
            <h2 className="mt-2 font-display text-lg font-extrabold uppercase">
              NEVER SHARE ROOT PASSWORDS OR ACCESS KEYS
            </h2>
            <p className="mt-1 text-xs font-medium leading-relaxed text-[#000000]">
              Deploy our inspectable CloudFormation stack in your own AWS Console to create{" "}
              <span className="font-mono font-bold">CloudPulseCustomerRole</span> with strictly read-only permissions and a unique{" "}
              <span className="font-mono font-bold">sts:ExternalId</span> condition trusting only CloudPulse&apos;s EC2 IAM role.
            </p>
          </div>
        </div>
      </div>

      {/* Step 8: Active Verified Connection */}
      {verifiedConn && (
        <div className="nb-card-lg bg-[#b7c6c2] p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="mt-0.5 h-6 w-6 shrink-0 text-[#000000]" />
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="font-display text-lg font-extrabold uppercase">STEP 8: CONNECTED AWS ACCOUNT</h2>
                  <ResourceStateBadge state={verifiedConn.connection_status} />
                </div>
                <div className="grid grid-cols-1 gap-x-6 gap-y-1 text-xs font-bold sm:grid-cols-2">
                  <div>
                    ACCOUNT ID: <span className="font-mono">{verifiedConn.aws_account_id_masked}</span>
                  </div>
                  <div>
                    REGION: <span className="font-mono">{verifiedConn.region}</span>
                  </div>
                  <div>CONNECTED: {formatDate(verifiedConn.connected_at)}</div>
                  <div>LAST VERIFIED: {formatDate(verifiedConn.last_verified_at)}</div>
                </div>
              </div>
            </div>
            <button
              onClick={() => handleDisconnect(verifiedConn.id)}
              disabled={loading}
              className="nb-btn nb-btn-charcoal text-xs uppercase"
            >
              <Trash2 className="h-3.5 w-3.5" />
              DISCONNECT AWS
            </button>
          </div>
        </div>
      )}

      {/* Step 2: Generate ExternalId */}
      <form onSubmit={handleStart} className="nb-card-lg space-y-4 p-5">
        <div className="flex items-center justify-between">
          <h2 className="font-display text-base font-extrabold uppercase">
            STEP 2: GENERATE UNIQUE EXTERNAL ID &amp; TEMPLATE
          </h2>
          <span className="nb-badge bg-[#b7c6c2]">CRYPTOGRAPHICALLY RANDOM</span>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase">12-Digit AWS Account ID</label>
            <input
              type="text"
              pattern="\d{12}"
              maxLength={12}
              value={accountId}
              onChange={(e) => setAccountId(e.target.value)}
              placeholder="123456789012"
              className="nb-input font-mono"
              required
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase">Target Region</label>
            <select value={region} onChange={(e) => setRegion(e.target.value)} className="nb-input font-mono">
              {REGIONS.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end">
            <button type="submit" disabled={loading} className="nb-btn nb-btn-primary w-full text-xs uppercase">
              {loading ? "GENERATING..." : "GENERATE EXTERNAL ID →"}
            </button>
          </div>
        </div>
      </form>

      {/* Steps 3-7 */}
      {onboarding && (
        <div className="space-y-5">
          <div className="nb-card-lg space-y-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-base font-extrabold uppercase">
                STEPS 3 &amp; 4: DEPLOY CLOUDFORMATION IN YOUR AWS CONSOLE
              </h2>
              <a
                href={onboarding.cloudformation_quick_create_url}
                target="_blank"
                rel="noreferrer"
                className="nb-btn nb-btn-yellow text-xs uppercase"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                OPEN AWS CLOUDFORMATION →
              </a>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="nb-subcard p-3.5">
                <div className="text-[11px] font-bold uppercase">CloudPulse Platform Role ARN</div>
                <div className="mt-1 flex items-center justify-between gap-2 font-mono text-xs">
                  <span className="truncate">{onboarding.platform_role_arn}</span>
                  <button
                    type="button"
                    onClick={() => copyText(onboarding.platform_role_arn, "Platform Role ARN")}
                    className="nb-btn nb-btn-white px-2 py-1 text-[11px]"
                  >
                    <Copy className="h-3 w-3" />
                  </button>
                </div>
              </div>
              <div className="nb-subcard bg-[#ffe17c] p-3.5">
                <div className="text-[11px] font-bold uppercase">Unique ExternalId (Private)</div>
                <div className="mt-1 flex items-center justify-between gap-2 font-mono text-xs font-bold">
                  <span className="truncate">{onboarding.external_id}</span>
                  <button
                    type="button"
                    onClick={() => copyText(onboarding.external_id, "ExternalId")}
                    className="nb-btn nb-btn-white px-2 py-1 text-[11px]"
                  >
                    <Copy className="h-3 w-3" />
                  </button>
                </div>
              </div>
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs font-bold uppercase">
                <span>Inspectable CloudFormation YAML (`cloudpulse-customer-role.yaml`)</span>
                <button
                  type="button"
                  onClick={() => copyText(onboarding.cloudformation_template_yaml, "CloudFormation YAML")}
                  className="nb-btn nb-btn-sage px-2.5 py-1 text-[11px]"
                >
                  <Copy className="h-3 w-3" /> COPY YAML
                </button>
              </div>
              <pre className="max-h-64 overflow-auto rounded-xl border-2 border-[#000000] bg-[#171e19] p-4 font-mono text-[11px] text-[#ffe17c]">
                {onboarding.cloudformation_template_yaml}
              </pre>
            </div>
          </div>

          <form onSubmit={handleVerify} className="nb-card-lg space-y-4 p-5">
            <h2 className="font-display text-base font-extrabold uppercase">
              STEPS 5, 6 &amp; 7: ENTER ROLE ARN &amp; VERIFY VIA STS ASSUMEROLE
            </h2>
            <div>
              <label className="mb-1.5 block text-xs font-bold uppercase">Customer IAM Role ARN</label>
              <input
                type="text"
                value={roleArn}
                onChange={(e) => setRoleArn(e.target.value)}
                placeholder="arn:aws:iam::123456789012:role/CloudPulseCustomerRole"
                className="nb-input font-mono"
                required
              />
            </div>
            <button type="submit" disabled={loading} className="nb-btn nb-btn-primary uppercase">
              <Lock className="h-4 w-4" />
              {loading ? "VERIFYING STS IDENTITY..." : "VERIFY & CONNECT AWS ACCOUNT →"}
            </button>
          </form>
        </div>
      )}

      {connections.length > 0 && (
        <div className="nb-card p-5">
          <h3 className="mb-3 font-display text-base font-extrabold uppercase">YOUR AWS CONNECTION HISTORY</h3>
          <div className="space-y-2">
            {connections.map((c) => (
              <div key={c.id} className="nb-subcard flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs">
                <div>
                  <div className="font-mono font-bold">
                    ACCOUNT {c.aws_account_id_masked} &middot; {c.region}
                  </div>
                  <div className="mt-0.5 text-[#000000]/70">
                    VERIFIED: {formatDate(c.last_verified_at)} &middot; SYNCED: {formatDate(c.last_synced_at)}
                  </div>
                </div>
                <ResourceStateBadge state={c.connection_status} />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
