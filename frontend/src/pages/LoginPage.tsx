import React, { useState } from "react";
import { Activity, Lock, ShieldCheck } from "lucide-react";
import { api, setStoredToken } from "../lib/api";

export function LoginPage({ onSuccess }: { onSuccess: (username: string) => void }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.login(username, password);
      setStoredToken(res.access_token);
      onSuccess(res.username);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#0b0e14] px-4">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center justify-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-sky-400 to-indigo-500 text-slate-950 shadow-lg shadow-sky-500/20">
            <Activity className="h-6 w-6 stroke-[2.5]" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-100">CloudPulse</h1>
            <p className="text-xs text-slate-400">AWS Resource Intelligence &amp; Cost Optimization</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="cp-card space-y-5 p-6 sm:p-7">
          <div className="flex items-center gap-2 border-b border-[#232c3f] pb-3">
            <Lock className="h-4 w-4 text-sky-400" />
            <h2 className="text-base font-semibold text-slate-100">Dashboard Sign In</h2>
          </div>

          {error && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-950/30 px-3 py-2 text-xs text-rose-200">
              {error}
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Username</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="cp-input"
              required
              autoFocus
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="cp-input"
              placeholder="Enter dashboard password"
              required
            />
          </div>

          <button type="submit" disabled={loading} className="cp-btn-primary w-full py-2.5">
            {loading ? "Authenticating..." : "Sign In to CloudPulse"}
          </button>

          <div className="flex items-start gap-2 rounded-lg bg-[#0d111a] p-3 text-[11px] text-slate-400">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
            <span>
              AWS credentials are never stored in the browser. Production access uses an EC2 IAM instance role on the backend.
            </span>
          </div>
        </form>
      </div>
    </div>
  );
}
