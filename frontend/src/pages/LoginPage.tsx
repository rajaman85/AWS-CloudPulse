import React, { useState } from "react";
import { Check, KeyRound, Lock, MailCheck, ShieldCheck, UserPlus } from "lucide-react";
import { api } from "../lib/api";
import { CloudPulseLogoIcon } from "../components/StatusPrimitives";

type AuthMode = "login" | "register" | "verify" | "forgot" | "reset" | "mfa";

export function LoginPage({
  onSuccess,
}: {
  onSuccess: (stsDraft?: { roleArn: string; externalId: string; region: string }) => void;
}) {
  const [mode, setMode] = useState<AuthMode>("login");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [mfaSession, setMfaSession] = useState("");
  const [mfaChallengeName, setMfaChallengeName] = useState("SOFTWARE_TOKEN_MFA");

  // Expandable AWS Cross-Account STS Block
  const [connectViaSts, setConnectViaSts] = useState(false);
  const [roleArn, setRoleArn] = useState("");
  const [externalId, setExternalId] = useState("");
  const [targetRegion, setTargetRegion] = useState("ap-south-1");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const resetMessages = () => {
    setError(null);
    setInfo(null);
  };

  const finishAuth = () => {
    if (connectViaSts && roleArn.trim()) {
      onSuccess({ roleArn: roleArn.trim(), externalId: externalId.trim(), region: targetRegion });
    } else {
      onSuccess();
    }
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    resetMessages();
    setLoading(true);
    try {
      const res = await api.login(identifier, password);
      if (res.mfa_required && res.session) {
        setMfaSession(res.session);
        setMfaChallengeName(res.challenge_name || "SOFTWARE_TOKEN_MFA");
        setMode("mfa");
        setInfo("Enter the 6-digit code from your Authenticator app.");
      } else {
        finishAuth();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleMfa = async (e: React.FormEvent) => {
    e.preventDefault();
    resetMessages();
    setLoading(true);
    try {
      await api.mfaChallenge(identifier, mfaSession, code, mfaChallengeName);
      finishAuth();
    } catch (err) {
      setError(err instanceof Error ? err.message : "MFA verification failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    resetMessages();
    setLoading(true);
    try {
      const res = await api.register(identifier, password);
      setInfo(res.message);
      setMode(res.verification_required ? "verify" : "login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    resetMessages();
    setLoading(true);
    try {
      const res = await api.verifyEmail(identifier, code);
      setInfo(res.message);
      setCode("");
      setMode("login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Email verification failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleForgot = async (e: React.FormEvent) => {
    e.preventDefault();
    resetMessages();
    setLoading(true);
    try {
      const res = await api.forgotPassword(identifier);
      setInfo(res.message);
      setMode("reset");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to initiate password reset.");
    } finally {
      setLoading(false);
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    resetMessages();
    setLoading(true);
    try {
      const res = await api.resetPassword(identifier, code, password);
      setInfo(res.message);
      setCode("");
      setPassword("");
      setMode("login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Password reset failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="nb-dots-charcoal flex min-h-screen items-center justify-center px-4 py-10">
      <div className="nb-card-lg w-full max-w-[480px] overflow-hidden">
        {/* Card Header: Yellow Banner */}
        <div className="nb-dots-yellow border-b-2 border-[#000000] p-5">
          <div className="flex items-center gap-3">
            <CloudPulseLogoIcon size={40} />
            <div>
              <div className="font-display text-2xl font-extrabold uppercase leading-none tracking-tighter text-[#000000]">
                CLOUDPULSE
              </div>
              <div className="mt-0.5 text-[11px] font-bold uppercase tracking-wider text-[#000000]">
                AWS RESOURCE INTELLIGENCE
              </div>
            </div>
          </div>
        </div>

        <div className="space-y-5 p-6">
          {/* Header Copy + Rectangular Badge */}
          <div className="space-y-2">
            <span className="nb-badge bg-[#ffe17c]">[SECURE AWS STS ASSUMED ROLE]</span>
            <h1 className="font-display text-2xl font-extrabold uppercase tracking-tighter text-[#000000]">
              CONNECT YOUR AWS INFRASTRUCTURE
            </h1>
          </div>

          {/* Auth Mode Switcher */}
          <div className="grid grid-cols-3 gap-2">
            <button
              type="button"
              onClick={() => {
                resetMessages();
                setMode("login");
              }}
              className={`nb-btn px-2 py-2 text-xs uppercase ${
                mode === "login" || mode === "mfa" ? "nb-btn-yellow" : "nb-btn-white"
              }`}
            >
              SIGN IN
            </button>
            <button
              type="button"
              onClick={() => {
                resetMessages();
                setMode("register");
              }}
              className={`nb-btn px-2 py-2 text-xs uppercase ${mode === "register" ? "nb-btn-yellow" : "nb-btn-white"}`}
            >
              REGISTER
            </button>
            <button
              type="button"
              onClick={() => {
                resetMessages();
                setMode("verify");
              }}
              className={`nb-btn px-2 py-2 text-xs uppercase ${mode === "verify" ? "nb-btn-yellow" : "nb-btn-white"}`}
            >
              VERIFY
            </button>
          </div>

          {error && (
            <div className="rounded-xl border-2 border-[#000000] bg-[#171e19] px-3.5 py-2.5 text-xs font-bold text-[#ffe17c] shadow-[4px_4px_0px_0px_#000000]">
              {error}
            </div>
          )}
          {info && (
            <div className="rounded-xl border-2 border-[#000000] bg-[#b7c6c2] px-3.5 py-2.5 text-xs font-bold text-[#000000] shadow-[4px_4px_0px_0px_#000000]">
              {info}
            </div>
          )}

          {mode === "login" && (
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="mb-1.5 block text-xs font-bold uppercase text-[#000000]">
                  Work Email (or Admin)
                </label>
                <input
                  type="text"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="engineer@company.com or admin"
                  className="nb-input"
                  required
                  autoFocus
                />
              </div>

              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <label className="text-xs font-bold uppercase text-[#000000]">Password</label>
                  <button
                    type="button"
                    onClick={() => {
                      resetMessages();
                      setMode("forgot");
                    }}
                    className="text-xs font-bold underline hover:bg-[#ffe17c]"
                  >
                    Forgot password?
                  </button>
                </div>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                  className="nb-input"
                  required
                />
              </div>

              {/* AWS Cross-Account STS Expandable Sub-Container */}
              <div className="nb-subcard p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-display text-xs font-extrabold uppercase tracking-tight text-[#000000]">
                    [CONNECT VIA AWS STS ROLE ARN]
                  </span>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={connectViaSts}
                    onClick={() => setConnectViaSts(!connectViaSts)}
                    className={`flex h-7 w-14 items-center rounded-xl border-2 border-[#000000] px-1 transition ${
                      connectViaSts ? "justify-end bg-[#ffe17c]" : "justify-start bg-[#ffffff]"
                    }`}
                  >
                    <span className="h-4 w-5 rounded border-2 border-[#000000] bg-[#000000]" />
                  </button>
                </div>

                {connectViaSts && (
                  <div className="mt-3 space-y-3 border-t-2 border-[#000000] pt-3">
                    <div>
                      <label className="mb-1 block text-[11px] font-bold uppercase">Role ARN</label>
                      <input
                        type="text"
                        value={roleArn}
                        onChange={(e) => setRoleArn(e.target.value)}
                        placeholder="arn:aws:iam::123456789012:role/CloudPulse-Read-Only"
                        className="nb-input font-mono text-xs"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-bold uppercase">External ID</label>
                      <input
                        type="text"
                        value={externalId}
                        onChange={(e) => setExternalId(e.target.value)}
                        placeholder="cloudpulse-ext-id"
                        className="nb-input font-mono text-xs"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-bold uppercase">Target Region</label>
                      <select
                        value={targetRegion}
                        onChange={(e) => setTargetRegion(e.target.value)}
                        className="nb-input font-mono text-xs"
                      >
                        <option value="ap-south-1">ap-south-1 (Mumbai)</option>
                        <option value="us-east-1">us-east-1 (N. Virginia)</option>
                        <option value="us-west-2">us-west-2 (Oregon)</option>
                        <option value="eu-west-1">eu-west-1 (Ireland)</option>
                        <option value="ap-southeast-1">ap-southeast-1 (Singapore)</option>
                      </select>
                    </div>
                  </div>
                )}
              </div>

              <button type="submit" disabled={loading} className="nb-btn nb-btn-primary w-full uppercase">
                <Lock className="h-4 w-4" />
                {loading ? "AUTHENTICATING..." : "CONNECT & PULSE AWS ACCOUNT →"}
              </button>
            </form>
          )}

          {mode === "mfa" && (
            <form onSubmit={handleMfa} className="space-y-4">
              <div className="flex items-center gap-2 font-display text-sm font-extrabold uppercase">
                <KeyRound className="h-4 w-4" />
                AUTHENTICATOR MFA VERIFICATION
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase">6-Digit TOTP Code</label>
                <input
                  type="text"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className="nb-input font-mono tracking-widest"
                  placeholder="123456"
                  required
                  autoFocus
                />
              </div>
              <button type="submit" disabled={loading} className="nb-btn nb-btn-primary w-full uppercase">
                {loading ? "VERIFYING..." : "VERIFY MFA & ENTER →"}
              </button>
            </form>
          )}

          {mode === "register" && (
            <form onSubmit={handleRegister} className="space-y-4">
              <div className="flex items-center gap-2 font-display text-sm font-extrabold uppercase">
                <UserPlus className="h-4 w-4" />
                CREATE COGNITO ACCOUNT
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase">Work Email</label>
                <input
                  type="email"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="engineer@company.com"
                  className="nb-input"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase">
                  Password (8+ chars, upper/lower/number/symbol)
                </label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="nb-input"
                  required
                />
              </div>
              <button type="submit" disabled={loading} className="nb-btn nb-btn-primary w-full uppercase">
                {loading ? "REGISTERING..." : "CREATE ACCOUNT →"}
              </button>
            </form>
          )}

          {mode === "verify" && (
            <form onSubmit={handleVerify} className="space-y-4">
              <div className="flex items-center gap-2 font-display text-sm font-extrabold uppercase">
                <MailCheck className="h-4 w-4" />
                VERIFY EMAIL CODE
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase">Email Address</label>
                <input
                  type="email"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  className="nb-input"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase">Confirmation Code</label>
                <input
                  type="text"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  placeholder="123456"
                  className="nb-input font-mono"
                  required
                />
              </div>
              <div className="flex gap-2">
                <button type="submit" disabled={loading} className="nb-btn nb-btn-primary flex-1 uppercase">
                  {loading ? "CONFIRMING..." : "CONFIRM EMAIL →"}
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    resetMessages();
                    try {
                      const res = await api.resendCode(identifier);
                      setInfo(res.message);
                    } catch (err) {
                      setError(err instanceof Error ? err.message : "Resend failed.");
                    }
                  }}
                  className="nb-btn nb-btn-white text-xs uppercase"
                >
                  RESEND
                </button>
              </div>
            </form>
          )}

          {mode === "forgot" && (
            <form onSubmit={handleForgot} className="space-y-4">
              <div className="font-display text-sm font-extrabold uppercase">RESET COGNITO PASSWORD</div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase">Registered Email</label>
                <input
                  type="email"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  className="nb-input"
                  required
                />
              </div>
              <button type="submit" disabled={loading} className="nb-btn nb-btn-primary w-full uppercase">
                {loading ? "SENDING..." : "SEND RESET CODE →"}
              </button>
            </form>
          )}

          {mode === "reset" && (
            <form onSubmit={handleReset} className="space-y-4">
              <div className="font-display text-sm font-extrabold uppercase">CONFIRM NEW PASSWORD</div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase">Email</label>
                <input
                  type="email"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  className="nb-input"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase">Reset Code</label>
                <input
                  type="text"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className="nb-input font-mono"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-bold uppercase">New Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="nb-input"
                  required
                />
              </div>
              <button type="submit" disabled={loading} className="nb-btn nb-btn-primary w-full uppercase">
                {loading ? "UPDATING..." : "UPDATE PASSWORD →"}
              </button>
            </form>
          )}

          {/* Trust Footer */}
          <div className="flex flex-wrap items-center gap-2 border-t-2 border-[#000000] pt-4">
            <span className="nb-badge bg-[#b7c6c2]">
              <Check className="h-3.5 w-3.5 stroke-[3]" /> READ-ONLY IAM POLICIES ONLY
            </span>
            <span className="nb-badge bg-[#b7c6c2]">
              <ShieldCheck className="h-3.5 w-3.5" /> AES-256 ENCRYPTED
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
