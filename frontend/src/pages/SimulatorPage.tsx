import React, { useEffect, useState } from "react";
import { Calculator } from "lucide-react";
import { api } from "../lib/api";
import type { SimulationRequest, SimulationResponse, SimulatorCatalog } from "../types/api";
import { OriginBadge, PageHeader, formatUsd } from "../components/StatusPrimitives";

export function SimulatorPage() {
  const [catalog, setCatalog] = useState<SimulatorCatalog | null>(null);
  const [form, setForm] = useState<SimulationRequest>({
    service: "ec2",
    region: "ap-south-1",
    current_instance_type: "t3.small",
    proposed_instance_type: "t3.micro",
    current_storage_gb: 20,
    proposed_storage_gb: 20,
    current_storage_type: "gp3",
    proposed_storage_type: "gp3",
    current_count: 1,
    proposed_count: 1,
    current_hours_per_month: 730,
    proposed_hours_per_month: 730,
    monthly_requests: 1_000_000,
    avg_duration_ms: 200,
    current_memory_mb: 512,
    proposed_memory_mb: 256,
  });
  const [result, setResult] = useState<SimulationResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.simulatorCatalog().then(setCatalog).catch(() => {});
  }, []);

  const handleCalculate = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      setResult(await api.simulate(form));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="What-If Cost Simulator"
        subtitle="Model configuration changes before applying them. Simulated estimates are separate from actual AWS billing."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        <form onSubmit={handleCalculate} className="cp-card space-y-4 p-5 lg:col-span-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-slate-400">AWS Service</label>
              <select
                value={form.service}
                onChange={(e) => setForm({ ...form, service: e.target.value as SimulationRequest["service"] })}
                className="cp-input"
              >
                <option value="ec2">EC2 + EBS</option>
                <option value="ebs">EBS Storage</option>
                <option value="rds">RDS Database</option>
                <option value="s3">S3 Storage</option>
                <option value="lambda">AWS Lambda</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Region</label>
              <select
                value={form.region}
                onChange={(e) => setForm({ ...form, region: e.target.value })}
                className="cp-input"
              >
                {(catalog?.regions || ["ap-south-1"]).map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {form.service === "ec2" || form.service === "rds" ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Current Instance Type</label>
                <select
                  value={form.current_instance_type}
                  onChange={(e) => setForm({ ...form, current_instance_type: e.target.value })}
                  className="cp-input font-mono"
                >
                  {((form.service === "ec2" ? catalog?.ec2_instance_types : catalog?.rds_instance_classes) || ["t3.small", "t3.micro"]).map(
                    (t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    )
                  )}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Proposed Instance Type</label>
                <select
                  value={form.proposed_instance_type}
                  onChange={(e) => setForm({ ...form, proposed_instance_type: e.target.value })}
                  className="cp-input font-mono"
                >
                  {((form.service === "ec2" ? catalog?.ec2_instance_types : catalog?.rds_instance_classes) || ["t3.micro", "t3.small"]).map(
                    (t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    )
                  )}
                </select>
              </div>
            </div>
          ) : null}

          {form.service !== "lambda" ? (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Current Count</label>
                <input
                  type="number"
                  min={0}
                  value={form.current_count}
                  onChange={(e) => setForm({ ...form, current_count: Number(e.target.value) })}
                  className="cp-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Proposed Count</label>
                <input
                  type="number"
                  min={0}
                  value={form.proposed_count}
                  onChange={(e) => setForm({ ...form, proposed_count: Number(e.target.value) })}
                  className="cp-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Current Hours/Mo</label>
                <input
                  type="number"
                  min={0}
                  max={744}
                  value={form.current_hours_per_month}
                  onChange={(e) => setForm({ ...form, current_hours_per_month: Number(e.target.value) })}
                  className="cp-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Proposed Hours/Mo</label>
                <input
                  type="number"
                  min={0}
                  max={744}
                  value={form.proposed_hours_per_month}
                  onChange={(e) => setForm({ ...form, proposed_hours_per_month: Number(e.target.value) })}
                  className="cp-input"
                />
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Monthly Requests</label>
                <input
                  type="number"
                  min={0}
                  value={form.monthly_requests}
                  onChange={(e) => setForm({ ...form, monthly_requests: Number(e.target.value) })}
                  className="cp-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Avg Duration (ms)</label>
                <input
                  type="number"
                  min={1}
                  value={form.avg_duration_ms}
                  onChange={(e) => setForm({ ...form, avg_duration_ms: Number(e.target.value) })}
                  className="cp-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Current Memory (MB)</label>
                <input
                  type="number"
                  min={128}
                  step={64}
                  value={form.current_memory_mb}
                  onChange={(e) => setForm({ ...form, current_memory_mb: Number(e.target.value) })}
                  className="cp-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Proposed Memory (MB)</label>
                <input
                  type="number"
                  min={128}
                  step={64}
                  value={form.proposed_memory_mb}
                  onChange={(e) => setForm({ ...form, proposed_memory_mb: Number(e.target.value) })}
                  className="cp-input"
                />
              </div>
            </div>
          )}

          {form.service !== "lambda" && (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Current Storage (GB)</label>
                <input
                  type="number"
                  min={0}
                  value={form.current_storage_gb}
                  onChange={(e) => setForm({ ...form, current_storage_gb: Number(e.target.value) })}
                  className="cp-input"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Proposed Storage (GB)</label>
                <input
                  type="number"
                  min={0}
                  value={form.proposed_storage_gb}
                  onChange={(e) => setForm({ ...form, proposed_storage_gb: Number(e.target.value) })}
                  className="cp-input"
                />
              </div>
            </div>
          )}

          <button type="submit" disabled={loading} className="cp-btn-primary w-full">
            <Calculator className="h-4 w-4" />
            {loading ? "Calculating..." : "Run Cost Simulation"}
          </button>
        </form>

        <div className="cp-card space-y-4 p-5 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-100">Simulation Result</h2>
            <OriginBadge
              origin="simulated"
              label={result?.pricing_source === "aws_pricing_api" ? "AWS Price API" : "Simulated Approx."}
            />
          </div>

          {result ? (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-lg bg-[#0d111a] p-3">
                  <div className="text-[11px] text-slate-400">Current Est. / Mo</div>
                  <div className="mt-1 font-mono text-xl font-semibold text-slate-100">
                    {formatUsd(result.current_estimated_monthly_usd)}
                  </div>
                </div>
                <div className="rounded-lg bg-[#0d111a] p-3">
                  <div className="text-[11px] text-slate-400">Proposed Est. / Mo</div>
                  <div className="mt-1 font-mono text-xl font-semibold text-sky-300">
                    {formatUsd(result.proposed_estimated_monthly_usd)}
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-emerald-500/20 bg-emerald-950/20 p-4">
                <div className="text-xs text-emerald-200">Estimated Monthly Savings</div>
                <div className="mt-1 flex items-baseline gap-2 font-mono">
                  <span className="text-2xl font-bold text-emerald-400">
                    {formatUsd(result.monthly_difference_usd)}
                  </span>
                  <span className="text-sm text-emerald-300">({result.estimated_savings_pct}%)</span>
                </div>
              </div>

              <div>
                <div className="mb-1.5 text-xs font-medium text-slate-300">Assumptions &amp; Scope</div>
                <ul className="list-disc space-y-1 pl-4 text-xs text-slate-400">
                  {result.assumptions.map((a, i) => (
                    <li key={i}>{a}</li>
                  ))}
                </ul>
              </div>
            </div>
          ) : (
            <p className="text-sm text-slate-400">
              Configure a scenario on the left and click <span className="text-slate-200">Run Cost Simulation</span> to compare monthly estimates.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
