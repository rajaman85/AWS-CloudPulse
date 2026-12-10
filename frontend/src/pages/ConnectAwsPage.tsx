import React, { useEffect, useState } from "react";
import { Check, CheckCircle2, Copy, Download, ExternalLink, Lock, ShieldCheck, Trash2, X } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type { ConnectionSummary, OnboardingStartResponse } from "../types/api";
import { PageHeader, ResourceStateBadge, formatDate } from "../components/StatusPrimitives";

const REGIONS = ["ap-south-1", "us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"];

async function copyTextReliably(text: string): Promise<boolean> {
  if (window.isSecureContext && navigator.clipboard && navigator.clipboard.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fallback below for HTTP origins
    }
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.top = "-9999px";
  textarea.style.left = "-9999px";
  document.body.appendChild(textarea);
  textarea.focus();
  textarea.select();
  textarea.setSelectionRange(0, textarea.value.length);
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  document.body.removeChild(textarea);
  return ok;
}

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
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [toastPopup, setToastPopup] = useState<{ title: string; detail: string } | null>(null);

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

  const showToast = (title: string, detail: string) => {
    setToastPopup({ title, detail });
    setTimeout(() => {
      setToastPopup((prev) => (prev?.title === title && prev?.detail === detail ? null : prev));
    }, 3200);
  };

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
      showToast("AWS ACCOUNT CONNECTED", `Verified IAM role for account ${res.aws_account_id_masked}.`);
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

  const handleCopy = async (text: string, key: string, label: string) => {
    const ok = await copyTextReliably(text);
    if (ok) {
      setCopiedKey(key);
      showToast("COPIED TO CLIPBOARD", `${label} copied successfully.`);
      setTimeout(() => {
        setCopiedKey((prev) => (prev === key ? null : prev));
      }, 2200);
    } else {
      setError(`Browser blocked clipboard copy for ${label}. Please select and copy manually.`);
    }
  };

  const handleSaveYaml = () => {
    if (!onboarding) return;
    const blob = new Blob([onboarding.cloudformation_template_yaml], { type: "application/x-yaml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "cloudpulse-customer-role.yaml";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
    showToast("YAML FILE SAVED", "Downloaded cloudpulse-customer-role.yaml for CloudFormation upload.");
  };

  return (
    <div className="space-y-6">
      {/* Floating Neo-Brutalist Verification Popup Toast */}
      {toastPopup && (
        <div
          role="status"
          aria-live="polite"
          className="fixed bottom-6 right-6 z-50 flex max-w-sm items-start gap-3 rounded-2xl border-2 border-[#000000] bg-[#ffe17c] p-4 text-[#000000] shadow-[8px_8px_0px_0px_#000000]"
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border-2 border-[#000000] bg-[#000000] text-[#ffe17c]">
            <Check className="h-4 w-4 stroke-[3]" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="font-display text-sm font-extrabold uppercase tracking-tight">{toastPopup.title}</div>
            <div className="mt-0.5 text-xs font-bold">{toastPopup.detail}</div>
          </div>
          <button
            type="button"
            onClick={() => setToastPopup(null)}
            className="rounded-lg border-2 border-[#000000] bg-[#ffffff] p-1 text-[#000000]"
            aria-label="Dismiss notification"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      <PageHeader
        title="CONNECT AWS ACCOUNT"
        subtitle="Zero-key Cross-Account IAM Role onboarding via AWS STS AssumeRole + unique ExternalId."
      />

      {error && (
        <div className="nb-card bg-[#171e19] px-4 py-3 text-sm font-bold text-[#ffe17c]">{error}</div>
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
                    onClick={() => handleCopy(onboarding.platform_role_arn, "platform-arn", "CloudPulse Platform Role ARN")}
                    className={`nb-btn shrink-0 px-2.5 py-1 text-[11px] uppercase ${
                      copiedKey === "platform-arn" ? "nb-btn-yellow" : "nb-btn-white"
                    }`}
                    title="Copy Platform Role ARN"
                  >
                    {copiedKey === "platform-arn" ? (
                      <>
                        <Check className="h-3 w-3 stroke-[3]" /> COPIED
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" /> COPY
                      </>
                    )}
                  </button>
                </div>
              </div>
              <div className="nb-subcard bg-[#ffe17c] p-3.5">
                <div className="text-[11px] font-bold uppercase">Unique ExternalId (Private)</div>
                <div className="mt-1 flex items-center justify-between gap-2 font-mono text-xs font-bold">
                  <span className="truncate">{onboarding.external_id}</span>
                  <button
                    type="button"
                    onClick={() => handleCopy(onboarding.external_id, "external-id", "Unique ExternalId")}
                    className={`nb-btn shrink-0 px-2.5 py-1 text-[11px] uppercase ${
                      copiedKey === "external-id" ? "nb-btn-sage" : "nb-btn-white"
                    }`}
                    title="Copy ExternalId"
                  >
                    {copiedKey === "external-id" ? (
                      <>
                        <Check className="h-3 w-3 stroke-[3]" /> COPIED
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" /> COPY
                      </>
                    )}
                  </button>
                </div>
              </div>
            </div>

            <div>
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs font-bold uppercase">
                <span>Inspectable CloudFormation YAML (cloudpulse-customer-role.yaml)</span>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleCopy(onboarding.cloudformation_template_yaml, "cfn-yaml", "CloudFormation YAML")}
                    className={`nb-btn px-3 py-1.5 text-[11px] uppercase ${
                      copiedKey === "cfn-yaml" ? "nb-btn-yellow" : "nb-btn-sage"
                    }`}
                  >
                    {copiedKey === "cfn-yaml" ? (
                      <>
                        <Check className="h-3.5 w-3.5 stroke-[3]" /> COPIED YAML
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5" /> COPY YAML
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={handleSaveYaml}
                    className="nb-btn nb-btn-yellow px-3 py-1.5 text-[11px] uppercase"
                  >
                    <Download className="h-3.5 w-3.5" />
                    SAVE YAML FILE
                  </button>
                </div>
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
