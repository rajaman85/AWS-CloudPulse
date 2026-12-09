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

  const annualSavings = result ? result.monthly_difference_usd * 12 : null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="SAVINGS SIMULATOR"
        subtitle="Simulate EC2 rightsizing, EBS storage migration, RDS downsizing, S3 tiering, and Lambda memory tuning."
      />

      {/* Split Interactive Screen */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Panel: Controls & Custom Neo-Brutalist Sliders */}
        <form onSubmit={handleCalculate} className="nb-card-lg space-y-5 p-6 lg:col-span-7">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-bold uppercase">AWS Service</label>
              <select
                value={form.service}
                onChange={(e) => setForm({ ...form, service: e.target.value as SimulationRequest["service"] })}
                className="nb-input text-xs font-bold uppercase"
              >
                <option value="ec2">EC2 Rightsizing + EBS</option>
                <option value="ebs">EBS Storage</option>
                <option value="rds">RDS Database</option>
                <option value="s3">S3 Tiering</option>
                <option value="lambda">AWS Lambda</option>
              </select>
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-bold uppercase">Region</label>
              <select
                value={form.region}
                onChange={(e) => setForm({ ...form, region: e.target.value })}
                className="nb-input font-mono text-xs"
              >
                {(catalog?.regions || ["ap-south-1"]).map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {(form.service === "ec2" || form.service === "rds") && (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-xs font-bold uppercase">Current Instance Type</label>
                <select
                  value={form.current_instance_type}
                  onChange={(e) => setForm({ ...form, current_instance_type: e.target.value })}
                  className="nb-input font-mono text-xs"
                >
                  {((form.service === "ec2" ? catalog?.ec2_instance_types : catalog?.rds_instance_classes) || [
                    "t3.small",
                    "t3.micro",
                  ]).map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-bold uppercase">Proposed Instance Type</label>
                <select
                  value={form.proposed_instance_type}
                  onChange={(e) => setForm({ ...form, proposed_instance_type: e.target.value })}
                  className="nb-input font-mono text-xs"
                >
                  {((form.service === "ec2" ? catalog?.ec2_instance_types : catalog?.rds_instance_classes) || [
                    "t3.micro",
                    "t3.small",
                  ]).map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          {form.service !== "lambda" ? (
            <div className="space-y-4">
              <div className="nb-subcard space-y-3 p-4">
                <div className="flex items-center justify-between text-xs font-bold uppercase">
                  <span>Current Monthly Runtime Hours</span>
                  <span className="font-mono">{form.current_hours_per_month} HRS</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={744}
                  step={10}
                  value={form.current_hours_per_month}
                  onChange={(e) => setForm({ ...form, current_hours_per_month: Number(e.target.value) })}
                  className="nb-slider"
                />

                <div className="flex items-center justify-between text-xs font-bold uppercase">
                  <span>Proposed Monthly Runtime Hours</span>
                  <span className="font-mono">{form.proposed_hours_per_month} HRS</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={744}
                  step={10}
                  value={form.proposed_hours_per_month}
                  onChange={(e) => setForm({ ...form, proposed_hours_per_month: Number(e.target.value) })}
                  className="nb-slider"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="mb-1.5 block text-xs font-bold uppercase">Current Count</label>
                  <input
                    type="number"
                    min={0}
                    value={form.current_count}
                    onChange={(e) => setForm({ ...form, current_count: Number(e.target.value) })}
                    className="nb-input font-mono"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-xs font-bold uppercase">Proposed Count</label>
                  <input
                    type="number"
                    min={0}
                    value={form.proposed_count}
                    onChange={(e) => setForm({ ...form, proposed_count: Number(e.target.value) })}
                    className="nb-input font-mono"
                  />
                </div>
              </div>

              <div className="nb-subcard space-y-3 p-4">
                <div className="flex items-center justify-between text-xs font-bold uppercase">
                  <span>Proposed Storage Allocation</span>
                  <span className="font-mono">{form.proposed_storage_gb} GB</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={500}
                  step={5}
                  value={form.proposed_storage_gb}
                  onChange={(e) => setForm({ ...form, proposed_storage_gb: Number(e.target.value) })}
                  className="nb-slider"
                />
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="mb-1.5 block text-xs font-bold uppercase">Monthly Requests</label>
                <input
                  type="number"
                  min={0}
                  value={form.monthly_requests}
                  onChange={(e) => setForm({ ...form, monthly_requests: Number(e.target.value) })}
                  className="nb-input font-mono"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-bold uppercase">Avg Duration (ms)</label>
                <input
                  type="number"
                  min={1}
                  value={form.avg_duration_ms}
                  onChange={(e) => setForm({ ...form, avg_duration_ms: Number(e.target.value) })}
                  className="nb-input font-mono"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-bold uppercase">Current Memory (MB)</label>
                <input
                  type="number"
                  min={128}
                  step={64}
                  value={form.current_memory_mb}
                  onChange={(e) => setForm({ ...form, current_memory_mb: Number(e.target.value) })}
                  className="nb-input font-mono"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-bold uppercase">Proposed Memory (MB)</label>
                <input
                  type="number"
                  min={128}
                  step={64}
                  value={form.proposed_memory_mb}
                  onChange={(e) => setForm({ ...form, proposed_memory_mb: Number(e.target.value) })}
                  className="nb-input font-mono"
                />
              </div>
            </div>
          )}

          <button type="submit" disabled={loading} className="nb-btn nb-btn-primary w-full uppercase">
            <Calculator className="h-4 w-4" />
            {loading ? "SIMULATING..." : "RUN COST SIMULATION →"}
          </button>
        </form>

        {/* Right Panel: Deep Charcoal #171e19 Projected Annual Savings */}
        <div className="nb-card-lg flex flex-col justify-between bg-[#171e19] p-6 text-[#ffffff] lg:col-span-5">
          <div className="space-y-5">
            <div className="flex items-center justify-between border-b-2 border-[#000000] pb-3">
              <h2 className="font-display text-lg font-extrabold uppercase text-[#ffe17c]">
                PROJECTED SAVINGS
              </h2>
              <OriginBadge
                origin="simulated"
                label={result?.pricing_source === "aws_pricing_api" ? "AWS PRICE API" : "SIMULATED EST."}
              />
            </div>

            {result ? (
              <div className="space-y-5">
                <div>
                  <div className="text-xs font-bold uppercase text-[#b7c6c2]">PROJECTED ANNUAL SAVINGS</div>
                  <div className="mt-1 font-display text-5xl font-extrabold tracking-tighter text-[#ffe17c]">
                    {formatUsd(annualSavings)}
                  </div>
                  <div className="mt-2">
                    <span className="nb-badge bg-[#ffe17c]">
                      {formatUsd(result.monthly_difference_usd)}/MO ({result.estimated_savings_pct}%)
                    </span>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-xl border-2 border-[#000000] bg-[#ffffff] p-3.5 text-[#000000]">
                    <div className="text-[11px] font-bold uppercase">CURRENT / MO</div>
                    <div className="mt-1 font-mono text-xl font-bold">
                      {formatUsd(result.current_estimated_monthly_usd)}
                    </div>
                  </div>
                  <div className="rounded-xl border-2 border-[#000000] bg-[#b7c6c2] p-3.5 text-[#000000]">
                    <div className="text-[11px] font-bold uppercase">PROPOSED / MO</div>
                    <div className="mt-1 font-mono text-xl font-bold">
                      {formatUsd(result.proposed_estimated_monthly_usd)}
                    </div>
                  </div>
                </div>

                <div className="rounded-xl border-2 border-[#000000] bg-[#000000] p-4 text-xs text-[#b7c6c2]">
                  <div className="mb-1.5 font-bold uppercase text-[#ffe17c]">Assumptions &amp; Scope</div>
                  <ul className="list-disc space-y-1 pl-4">
                    {result.assumptions.map((a, i) => (
                      <li key={i}>{a}</li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : (
              <div className="rounded-xl border-2 border-[#000000] bg-[#000000] p-6 text-sm text-[#b7c6c2]">
                Adjust the configuration sliders on the left and click{" "}
                <strong className="text-[#ffe17c]">RUN COST SIMULATION</strong> to calculate monthly and annual savings.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
