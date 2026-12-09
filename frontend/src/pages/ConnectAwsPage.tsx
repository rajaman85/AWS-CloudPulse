import React, { useEffect, useState } from "react";
import { CheckCircle2, Copy, ExternalLink, Lock, ShieldCheck, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import type { ConnectionSummary, OnboardingStartResponse } from "../types/api";
import { PageHeader, ResourceStateBadge, formatDate } from "../components/StatusPrimitives";

const REGIONS = ["ap-south-1", "us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"];

export function ConnectAwsPage() {
  const [accountId, setAccountId] = useState("");
  const [region, setRegion] = useState("ap-south-1");
  const [onboarding, setOnboarding] = useState<OnboardingStartResponse | null>(null);
  const [roleArn, setRoleArn] = useState("");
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
      if (active) setVerifiedConn(active);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadConnections();
  }, []);

  const handleStart = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.startOnboarding(accountId.trim(), region);
      setOnboarding(res);
      setRoleArn(`arn:aws:iam::${accountId.trim()}:role/${res.recommended_role_name}`);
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
    setCopiedMsg(`${label} copied`);
    setTimeout(() => setCopiedMsg(null), 2000);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Connect AWS Account"
        subtitle="Connect your personal or organization AWS account using a read-only cross-account IAM Role + unique ExternalId."
      />

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-950/30 px-4 py-3 text-sm text-rose-200">
          {error}
        </div>
      )}
      {copiedMsg && (
        <div className="rounded-lg border border-sky-500/30 bg-sky-950/30 px-4 py-2 text-xs text-sky-200">
          {copiedMsg}
        </div>
      )}

      {/* STEP 1: Security Explanation */}
      <div className="cp-card p-5">
        <div className="flex items-start gap-3">
          <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
          <div className="space-y-1">
            <h2 className="text-sm font-semibold text-slate-100">Step 1: Zero-Key Cross-Account Security Model</h2>
            <p className="text-xs leading-relaxed text-slate-300">
              CloudPulse <strong>never</strong> asks for your AWS root password, MFA codes, or permanent IAM access/secret keys.
              Instead, you deploy a transparent CloudFormation stack in your own AWS account creating{" "}
              <span className="font-mono text-sky-300">CloudPulseCustomerRole</span> with strictly read-only permissions and a unique{" "}
              <span className="font-mono text-sky-300">sts:ExternalId</span> condition trusting only CloudPulse&apos;s EC2 IAM role.
            </p>
          </div>
        </div>
      </div>

      {/* STEP 8: Active Verified Connection Card */}
      {verifiedConn && (
        <div className="cp-card border-emerald-500/30 p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <h2 className="text-sm font-semibold text-slate-100">Step 8: Connected AWS Account</h2>
                  <ResourceStateBadge state={verifiedConn.connection_status} />
                </div>
                <div className="grid grid-cols-1 gap-x-6 gap-y-1 pt-1 text-xs text-slate-300 sm:grid-cols-2">
                  <div>
                    AWS Account ID: <span className="font-mono text-slate-100">{verifiedConn.aws_account_id_masked}</span>
                  </div>
                  <div>
                    Region: <span className="font-mono text-sky-300">{verifiedConn.region}</span>
                  </div>
                  <div>Connected Date: {formatDate(verifiedConn.connected_at)}</div>
                  <div>Last Verified: {formatDate(verifiedConn.last_verified_at)}</div>
                </div>
              </div>
            </div>
            <button
              onClick={() => handleDisconnect(verifiedConn.id)}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-950/30 px-3 py-2 text-xs font-medium text-rose-200 hover:bg-rose-900/40"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Disconnect AWS Account
            </button>
          </div>
        </div>
      )}

      {/* STEP 2: Generate Unique ExternalId */}
      <form onSubmit={handleStart} className="cp-card space-y-4 p-5">
        <h2 className="text-sm font-semibold text-slate-100">
          Step 2: Enter Your AWS Account ID &amp; Generate Unique ExternalId
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs text-slate-400">12-Digit AWS Account ID</label>
            <input
              type="text"
              pattern="\d{12}"
              maxLength={12}
              value={accountId}
              onChange={(e) => setAccountId(e.target.value)}
              placeholder="123456789012"
              className="cp-input font-mono"
              required
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Primary Region</label>
            <select value={region} onChange={(e) => setRegion(e.target.value)} className="cp-input font-mono">
              {REGIONS.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end">
            <button type="submit" disabled={loading} className="cp-btn-primary w-full">
              {loading ? "Generating..." : "Generate ExternalId & Template"}
            </button>
          </div>
        </div>
      </form>

      {/* STEPS 3-7: CloudFormation Deploy & Role ARN Verification */}
      {onboarding && (
        <div className="space-y-5">
          <div className="cp-card space-y-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-100">
                Steps 3 &amp; 4: Inspect Template &amp; Deploy Stack in Your AWS Console
              </h2>
              <a
                href={onboarding.cloudformation_quick_create_url}
                target="_blank"
                rel="noreferrer"
                className="cp-btn-secondary text-xs"
              >
                <ExternalLink className="h-3.5 w-3.5 text-sky-400" />
                Open AWS CloudFormation Console
              </a>
            </div>

            <div className="grid grid-cols-1 gap-3 rounded-lg bg-[#0d111a] p-4 text-xs sm:grid-cols-2">
              <div>
                <div className="text-slate-400">CloudPulse Platform Role ARN (Trusted Principal)</div>
                <div className="mt-1 flex items-center justify-between gap-2 font-mono text-slate-200">
                  <span className="truncate">{onboarding.platform_role_arn}</span>
                  <button
                    type="button"
                    onClick={() => copyText(onboarding.platform_role_arn, "Platform Role ARN")}
                    className="shrink-0 text-sky-400 hover:text-sky-300"
                  >
                    <Copy className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
              <div>
                <div className="text-slate-400">Generated Unique ExternalId (Keep Private)</div>
                <div className="mt-1 flex items-center justify-between gap-2 font-mono text-emerald-300">
                  <span className="truncate">{onboarding.external_id}</span>
                  <button
                    type="button"
                    onClick={() => copyText(onboarding.external_id, "ExternalId")}
                    className="shrink-0 text-sky-400 hover:text-sky-300"
                  >
                    <Copy className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </div>

            <p className="text-xs text-slate-300">
              Sign in to your own AWS Management Console (your login &amp; MFA stay completely under your control), go to{" "}
              <strong>CloudFormation &rarr; Create stack &rarr; With new resources</strong>, upload or paste the template below,
              and pass the <strong>Platform Role ARN</strong> and <strong>ExternalId</strong> parameters shown above.
            </p>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs text-slate-400">
                <span>Inspectable CloudFormation YAML (`cloudpulse-customer-role.yaml`)</span>
                <button
                  type="button"
                  onClick={() => copyText(onboarding.cloudformation_template_yaml, "CloudFormation YAML")}
                  className="inline-flex items-center gap-1 text-sky-400 hover:text-sky-300"
                >
                  <Copy className="h-3.5 w-3.5" /> Copy YAML
                </button>
              </div>
              <pre className="max-h-64 overflow-auto rounded-lg border border-[#232c3f] bg-[#0a0d13] p-3 font-mono text-[11px] text-slate-300">
                {onboarding.cloudformation_template_yaml}
              </pre>
            </div>
          </div>

          <form onSubmit={handleVerify} className="cp-card space-y-4 p-5">
            <h2 className="text-sm font-semibold text-slate-100">
              Steps 5, 6 &amp; 7: Paste Generated Role ARN &amp; Verify via STS AssumeRole
            </h2>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Customer IAM Role ARN (from CloudFormation Outputs)</label>
              <input
                type="text"
                value={roleArn}
                onChange={(e) => setRoleArn(e.target.value)}
                placeholder="arn:aws:iam::123456789012:role/CloudPulseCustomerRole"
                className="cp-input font-mono"
                required
              />
            </div>
            <button type="submit" disabled={loading} className="cp-btn-primary">
              <Lock className="h-4 w-4" />
              {loading ? "Assuming Role & Verifying Identity..." : "Verify & Connect AWS Account"}
            </button>
          </form>
        </div>
      )}

      {/* Connection History */}
      {connections.length > 0 && (
        <div className="cp-card p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-100">Your AWS Connection History</h3>
          <div className="divide-y divide-[#1e2637] text-xs">
            {connections.map((c) => (
              <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div className="space-y-0.5">
                  <div className="font-mono text-slate-200">
                    Account {c.aws_account_id_masked} &middot; {c.region}
                  </div>
                  <div className="text-slate-500">
                    Last verified: {formatDate(c.last_verified_at)} &middot; Last synced: {formatDate(c.last_synced_at)}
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
