import React, { useState } from "react";
import { Activity, KeyRound, Lock, MailCheck, ShieldCheck, UserPlus } from "lucide-react";
import { api } from "../lib/api";

type AuthMode = "login" | "register" | "verify" | "forgot" | "reset" | "mfa";

export function LoginPage({ onSuccess }: { onSuccess: () => void }) {
  const [mode, setMode] = useState<AuthMode>("login");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [mfaSession, setMfaSession] = useState("");
  const [mfaChallengeName, setMfaChallengeName] = useState("SOFTWARE_TOKEN_MFA");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const resetMessages = () => {
    setError(null);
    setInfo(null);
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
        onSuccess();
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
      onSuccess();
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
    <div className="flex min-h-screen items-center justify-center bg-[#0b0e14] px-4 py-8">
      <div className="w-full max-w-md space-y-5">
        <div className="flex items-center justify-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-sky-400 to-indigo-500 text-slate-950 shadow-lg shadow-sky-500/20">
            <Activity className="h-6 w-6 stroke-[2.5]" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-100">CloudPulse V2</h1>
            <p className="text-xs text-slate-400">Multi-Tenant AWS Resource &amp; FinOps Platform</p>
          </div>
        </div>

        <div className="cp-card space-y-5 p-6 sm:p-7">
          {/* Top mode switcher */}
          <div className="grid grid-cols-3 gap-1 rounded-lg bg-[#0d111a] p-1 text-xs">
            <button
              type="button"
              onClick={() => {
                resetMessages();
                setMode("login");
              }}
              className={`rounded-md py-1.5 font-medium transition ${
                mode === "login" || mode === "mfa" ? "bg-sky-500/20 text-sky-300" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                resetMessages();
                setMode("register");
              }}
              className={`rounded-md py-1.5 font-medium transition ${
                mode === "register" ? "bg-sky-500/20 text-sky-300" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Create Account
            </button>
            <button
              type="button"
              onClick={() => {
                resetMessages();
                setMode("verify");
              }}
              className={`rounded-md py-1.5 font-medium transition ${
                mode === "verify" ? "bg-sky-500/20 text-sky-300" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Verify Email
            </button>
          </div>

          {error && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-950/30 px-3 py-2 text-xs text-rose-200">
              {error}
            </div>
          )}
          {info && (
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/25 px-3 py-2 text-xs text-emerald-200">
              {info}
            </div>
          )}

          {mode === "login" && (
            <form onSubmit={handleLogin} className="space-y-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <Lock className="h-4 w-4 text-sky-400" />
                Sign in with Email or Admin
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Email (or Admin Username)</label>
                <input
                  type="text"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="you@example.com or admin"
                  className="cp-input"
                  required
                  autoFocus
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="cp-input"
                  placeholder="Enter your password"
                  required
                />
              </div>
              <button type="submit" disabled={loading} className="cp-btn-primary w-full py-2.5">
                {loading ? "Authenticating..." : "Sign In"}
              </button>
              <div className="text-right">
                <button
                  type="button"
                  onClick={() => {
                    resetMessages();
                    setMode("forgot");
                  }}
                  className="text-xs text-sky-400 hover:text-sky-300"
                >
                  Forgot password?
                </button>
              </div>
            </form>
          )}

          {mode === "mfa" && (
            <form onSubmit={handleMfa} className="space-y-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <KeyRound className="h-4 w-4 text-sky-400" />
                Authenticator MFA Verification
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">6-digit TOTP Code</label>
                <input
                  type="text"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className="cp-input font-mono tracking-widest"
                  placeholder="123456"
                  required
                  autoFocus
                />
              </div>
              <button type="submit" disabled={loading} className="cp-btn-primary w-full">
                {loading ? "Verifying..." : "Verify MFA & Sign In"}
              </button>
            </form>
          )}

          {mode === "register" && (
            <form onSubmit={handleRegister} className="space-y-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <UserPlus className="h-4 w-4 text-sky-400" />
                Create CloudPulse Account (Amazon Cognito)
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Email Address</label>
                <input
                  type="email"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="you@example.com"
                  className="cp-input"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Password (8+ chars, upper/lower/number/symbol)</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="cp-input"
                  required
                />
              </div>
              <button type="submit" disabled={loading} className="cp-btn-primary w-full">
                {loading ? "Creating account..." : "Register Account"}
              </button>
            </form>
          )}

          {mode === "verify" && (
            <form onSubmit={handleVerify} className="space-y-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                <MailCheck className="h-4 w-4 text-sky-400" />
                Verify Your Email
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Email Address</label>
                <input
                  type="email"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  className="cp-input"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Verification Code</label>
                <input
                  type="text"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className="cp-input font-mono"
                  placeholder="6-digit code from email"
                  required
                />
              </div>
              <div className="flex gap-2">
                <button type="submit" disabled={loading} className="cp-btn-primary flex-1">
                  {loading ? "Verifying..." : "Confirm Email"}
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
                  className="cp-btn-secondary"
                >
                  Resend
                </button>
              </div>
            </form>
          )}

          {mode === "forgot" && (
            <form onSubmit={handleForgot} className="space-y-4">
              <div className="text-sm font-semibold text-slate-100">Reset Password</div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Registered Email</label>
                <input
                  type="email"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  className="cp-input"
                  required
                />
              </div>
              <button type="submit" disabled={loading} className="cp-btn-primary w-full">
                {loading ? "Sending code..." : "Send Reset Code"}
              </button>
            </form>
          )}

          {mode === "reset" && (
            <form onSubmit={handleReset} className="space-y-4">
              <div className="text-sm font-semibold text-slate-100">Enter Reset Code &amp; New Password</div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Email</label>
                <input
                  type="email"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  className="cp-input"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Verification Code</label>
                <input
                  type="text"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className="cp-input font-mono"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">New Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="cp-input"
                  required
                />
              </div>
              <button type="submit" disabled={loading} className="cp-btn-primary w-full">
                {loading ? "Updating..." : "Update Password"}
              </button>
            </form>
          )}

          <div className="flex items-start gap-2 rounded-lg bg-[#0d111a] p-3 text-[11px] text-slate-400">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
            <span>
              Secured with Amazon Cognito &amp; HTTP-only session cookies. CloudPulse never asks for your AWS root password, MFA codes, or permanent IAM access keys.
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
