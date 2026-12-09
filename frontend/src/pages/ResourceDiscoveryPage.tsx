import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Activity, Search } from "lucide-react";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type {
  EbsVolume,
  Ec2Instance,
  LambdaFunction,
  RdsInstance,
  ResourceEnvelope,
  S3Bucket,
} from "../types/api";
import {
  EmptyStateCard,
  LoadingState,
  PageHeader,
  ResourceStateBadge,
  StatusBanner,
  formatBytes,
  formatDate,
} from "../components/StatusPrimitives";

export type ResourceTab = "ec2" | "s3" | "ebs" | "rds" | "lambda";

const TABS: { key: ResourceTab; label: string }[] = [
  { key: "ec2", label: "EC2 INSTANCES" },
  { key: "s3", label: "S3 STORAGE" },
  { key: "ebs", label: "EBS VOLUMES" },
  { key: "rds", label: "RDS DATABASES" },
  { key: "lambda", label: "LAMBDA FUNCTIONS" },
];

export function ResourceDiscoveryPage({ initialTab }: { initialTab?: ResourceTab }) {
  const { isDemoMode, globalSearch } = useAppSession();
  const [searchParams, setSearchParams] = useSearchParams();
  const paramTab = searchParams.get("tab") as ResourceTab | null;
  const [activeTab, setActiveTab] = useState<ResourceTab>(initialTab || paramTab || "ec2");
  const [query, setQuery] = useState(searchParams.get("q") || globalSearch || "");

  const [ec2, setEc2] = useState<ResourceEnvelope<Ec2Instance> | null>(null);
  const [s3, setS3] = useState<ResourceEnvelope<S3Bucket> | null>(null);
  const [ebs, setEbs] = useState<ResourceEnvelope<EbsVolume> | null>(null);
  const [rds, setRds] = useState<ResourceEnvelope<RdsInstance> | null>(null);
  const [lam, setLam] = useState<ResourceEnvelope<LambdaFunction> | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    if (initialTab) setActiveTab(initialTab);
    else if (paramTab && TABS.some((t) => t.key === paramTab)) setActiveTab(paramTab);
  }, [initialTab, paramTab]);

  useEffect(() => {
    const qParam = searchParams.get("q");
    if (qParam !== null) setQuery(qParam);
  }, [searchParams]);

  const load = async (forceRefresh = false) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    try {
      const [r1, r2, r3, r4, r5] = await Promise.all([
        api.ec2(forceRefresh, isDemoMode),
        api.s3(forceRefresh, isDemoMode),
        api.ebs(forceRefresh, isDemoMode),
        api.rds(forceRefresh, isDemoMode),
        api.lambda(forceRefresh, isDemoMode),
      ]);
      setEc2(r1);
      setS3(r2);
      setEbs(r3);
      setRds(r4);
      setLam(r5);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoMode]);

  const switchTab = (tab: ResourceTab) => {
    setActiveTab(tab);
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set("tab", tab);
      return next;
    });
  };

  if (loading && !ec2) return <LoadingState label="DISCOVERING AWS RESOURCES..." />;

  const envelopes: Record<ResourceTab, ResourceEnvelope<unknown> | null> = {
    ec2,
    s3,
    ebs,
    rds,
    lambda: lam,
  };
  const currentEnv = envelopes[activeTab];
  const needle = query.trim().toLowerCase();

  return (
    <div className="space-y-6">
      <PageHeader
        title="RESOURCE DISCOVERY"
        subtitle="Multi-service inventory across your connected AWS account (EC2, S3, EBS, RDS, Lambda)."
        onRefresh={() => load(true)}
        refreshing={refreshing}
      />

      {/* Filter Bar with #ffe17c active service pills */}
      <div className="nb-card flex flex-col justify-between gap-4 p-4 lg:flex-row lg:items-center">
        <div className="flex flex-wrap gap-2">
          {TABS.map((t) => {
            const count = envelopes[t.key]?.count;
            return (
              <button
                key={t.key}
                type="button"
                onClick={() => switchTab(t.key)}
                className={`nb-btn px-3 py-1.5 text-xs uppercase ${
                  activeTab === t.key ? "nb-btn-yellow" : "nb-btn-white"
                }`}
              >
                <span>{t.label}</span>
                {count !== undefined && <span className="font-mono">({count})</span>}
              </button>
            );
          })}
        </div>

        <div className="relative w-full lg:w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#000000]" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by ID, name, region..."
            className="nb-input py-1.5 pl-9 pr-3 font-mono text-xs"
          />
        </div>
      </div>

      {currentEnv && (
        <StatusBanner
          status={currentEnv.status}
          message={currentEnv.message}
          errorCode={currentEnv.error_code}
          dataOrigin={currentEnv.data_origin}
        />
      )}

      {/* EC2 Table */}
      {activeTab === "ec2" && ec2 && (
        <Ec2Table
          items={ec2.items.filter(
            (i) =>
              !needle ||
              i.instance_id.toLowerCase().includes(needle) ||
              i.name.toLowerCase().includes(needle) ||
              i.instance_type.toLowerCase().includes(needle)
          )}
          emptyMsg={ec2.message}
        />
      )}

      {/* S3 Table */}
      {activeTab === "s3" && s3 && (
        <S3Table
          items={s3.items.filter(
            (b) => !needle || b.bucket_name.toLowerCase().includes(needle) || b.region.toLowerCase().includes(needle)
          )}
          emptyMsg={s3.message}
        />
      )}

      {/* EBS Table */}
      {activeTab === "ebs" && ebs && (
        <EbsTable
          items={ebs.items.filter(
            (v) =>
              !needle ||
              v.volume_id.toLowerCase().includes(needle) ||
              v.volume_type.toLowerCase().includes(needle) ||
              (v.attached_instance_id || "").toLowerCase().includes(needle)
          )}
          emptyMsg={ebs.message}
        />
      )}

      {/* RDS Table */}
      {activeTab === "rds" && rds && (
        <RdsTable
          items={rds.items.filter(
            (d) =>
              !needle ||
              d.db_identifier.toLowerCase().includes(needle) ||
              d.engine.toLowerCase().includes(needle)
          )}
          emptyMsg={rds.message}
        />
      )}

      {/* Lambda Table */}
      {activeTab === "lambda" && lam && (
        <LambdaTable
          items={lam.items.filter(
            (f) =>
              !needle ||
              f.function_name.toLowerCase().includes(needle) ||
              (f.runtime || "").toLowerCase().includes(needle)
          )}
          emptyMsg={lam.message}
        />
      )}
    </div>
  );
}

function Ec2Table({ items, emptyMsg }: { items: Ec2Instance[]; emptyMsg: string }) {
  if (items.length === 0) return <EmptyStateCard title="NO EC2 INSTANCES DISPLAYED" description={emptyMsg} />;
  return (
    <div className="nb-card-lg overflow-x-auto">
      <table className="w-full min-w-[820px] border-collapse text-left text-sm">
        <thead className="border-b-2 border-[#000000] bg-[#171e19] text-xs font-bold uppercase text-[#ffe17c]">
          <tr>
            <th className="px-4 py-3.5">INSTANCE</th>
            <th className="px-4 py-3.5">TYPE</th>
            <th className="px-4 py-3.5">STATUS</th>
            <th className="px-4 py-3.5">AZ</th>
            <th className="px-4 py-3.5">PUBLIC / PRIVATE IP</th>
            <th className="px-4 py-3.5">CPU (1H AVG)</th>
            <th className="px-4 py-3.5">METRICS</th>
          </tr>
        </thead>
        <tbody className="divide-y-2 divide-[#000000]">
          {items.map((inst, idx) => (
            <tr key={inst.instance_id} className={idx % 2 === 0 ? "bg-[#ffffff]" : "bg-[#f4f4f5]"}>
              <td className="px-4 py-3">
                <div className="font-bold text-[#000000]">{inst.name || "Unnamed"}</div>
                <div className="font-mono text-xs">{inst.instance_id}</div>
              </td>
              <td className="px-4 py-3 font-mono text-xs font-bold">{inst.instance_type}</td>
              <td className="px-4 py-3">
                <ResourceStateBadge state={inst.state} />
              </td>
              <td className="px-4 py-3 font-mono text-xs">{inst.availability_zone}</td>
              <td className="px-4 py-3 font-mono text-xs">
                <div>{inst.public_ip || "—"}</div>
                <div className="text-[#000000]/65">{inst.private_ip || "—"}</div>
              </td>
              <td className="px-4 py-3 font-mono text-xs font-bold">
                {inst.cpu_utilization_avg !== null && inst.cpu_utilization_avg !== undefined ? (
                  <span className="nb-badge bg-[#ffe17c]">{inst.cpu_utilization_avg.toFixed(2)}%</span>
                ) : (
                  "UNAVAILABLE"
                )}
              </td>
              <td className="px-4 py-3">
                <Link
                  to={`/utilization?type=ec2&id=${encodeURIComponent(inst.instance_id)}`}
                  className="nb-btn nb-btn-sage px-3 py-1 text-xs uppercase"
                >
                  <Activity className="h-3.5 w-3.5" />
                  CHARTS
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function S3Table({ items, emptyMsg }: { items: S3Bucket[]; emptyMsg: string }) {
  if (items.length === 0) return <EmptyStateCard title="NO S3 BUCKETS DISPLAYED" description={emptyMsg} />;
  return (
    <div className="nb-card-lg overflow-x-auto">
      <table className="w-full min-w-[760px] border-collapse text-left text-sm">
        <thead className="border-b-2 border-[#000000] bg-[#171e19] text-xs font-bold uppercase text-[#ffe17c]">
          <tr>
            <th className="px-4 py-3.5">BUCKET NAME</th>
            <th className="px-4 py-3.5">REGION</th>
            <th className="px-4 py-3.5">STORAGE</th>
            <th className="px-4 py-3.5">OBJECTS</th>
            <th className="px-4 py-3.5">PUBLIC ACCESS</th>
            <th className="px-4 py-3.5">CREATED</th>
          </tr>
        </thead>
        <tbody className="divide-y-2 divide-[#000000]">
          {items.map((b, idx) => (
            <tr key={b.bucket_name} className={idx % 2 === 0 ? "bg-[#ffffff]" : "bg-[#f4f4f5]"}>
              <td className="px-4 py-3 font-mono text-xs font-bold">{b.bucket_name}</td>
              <td className="px-4 py-3 font-mono text-xs">{b.region}</td>
              <td className="px-4 py-3 font-mono text-xs">{formatBytes(b.storage_bytes)}</td>
              <td className="px-4 py-3 font-mono text-xs">
                {b.object_count !== null && b.object_count !== undefined ? b.object_count.toLocaleString() : "UNAVAILABLE"}
              </td>
              <td className="px-4 py-3">
                <ResourceStateBadge
                  state={b.public_access_blocked === true ? "PRIVATE" : b.public_access_blocked === false ? "REVIEW" : "UNKNOWN"}
                />
              </td>
              <td className="px-4 py-3 text-xs">{formatDate(b.creation_date)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function EbsTable({ items, emptyMsg }: { items: EbsVolume[]; emptyMsg: string }) {
  if (items.length === 0) return <EmptyStateCard title="NO EBS VOLUMES DISPLAYED" description={emptyMsg} />;
  return (
    <div className="nb-card-lg overflow-x-auto">
      <table className="w-full min-w-[760px] border-collapse text-left text-sm">
        <thead className="border-b-2 border-[#000000] bg-[#171e19] text-xs font-bold uppercase text-[#ffe17c]">
          <tr>
            <th className="px-4 py-3.5">VOLUME ID</th>
            <th className="px-4 py-3.5">TYPE / SIZE</th>
            <th className="px-4 py-3.5">STATUS</th>
            <th className="px-4 py-3.5">AZ</th>
            <th className="px-4 py-3.5">ATTACHMENT</th>
            <th className="px-4 py-3.5">ENCRYPTION</th>
          </tr>
        </thead>
        <tbody className="divide-y-2 divide-[#000000]">
          {items.map((v, idx) => (
            <tr key={v.volume_id} className={idx % 2 === 0 ? "bg-[#ffffff]" : "bg-[#f4f4f5]"}>
              <td className="px-4 py-3 font-mono text-xs font-bold">{v.volume_id}</td>
              <td className="px-4 py-3 font-mono text-xs">
                {v.volume_type} &middot; {v.size_gb} GiB
              </td>
              <td className="px-4 py-3">
                <ResourceStateBadge state={v.attached_instance_id ? v.state : "UNATTACHED"} />
              </td>
              <td className="px-4 py-3 font-mono text-xs">{v.availability_zone}</td>
              <td className="px-4 py-3 font-mono text-xs">{v.attached_instance_id || "Unattached"}</td>
              <td className="px-4 py-3">
                <ResourceStateBadge state={v.encrypted ? "ENCRYPTED" : "UNENCRYPTED"} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RdsTable({ items, emptyMsg }: { items: RdsInstance[]; emptyMsg: string }) {
  if (items.length === 0) return <EmptyStateCard title="NO RDS DATABASES DISPLAYED" description={emptyMsg} />;
  return (
    <div className="nb-card-lg overflow-x-auto">
      <table className="w-full min-w-[760px] border-collapse text-left text-sm">
        <thead className="border-b-2 border-[#000000] bg-[#171e19] text-xs font-bold uppercase text-[#ffe17c]">
          <tr>
            <th className="px-4 py-3.5">DB IDENTIFIER</th>
            <th className="px-4 py-3.5">ENGINE</th>
            <th className="px-4 py-3.5">CLASS</th>
            <th className="px-4 py-3.5">STATUS</th>
            <th className="px-4 py-3.5">STORAGE</th>
            <th className="px-4 py-3.5">METRICS</th>
          </tr>
        </thead>
        <tbody className="divide-y-2 divide-[#000000]">
          {items.map((db, idx) => (
            <tr key={db.db_identifier} className={idx % 2 === 0 ? "bg-[#ffffff]" : "bg-[#f4f4f5]"}>
              <td className="px-4 py-3 font-mono text-xs font-bold">{db.db_identifier}</td>
              <td className="px-4 py-3 text-xs font-bold">
                {db.engine} {db.engine_version || ""}
              </td>
              <td className="px-4 py-3 font-mono text-xs">{db.instance_class}</td>
              <td className="px-4 py-3">
                <ResourceStateBadge state={db.status} />
              </td>
              <td className="px-4 py-3 font-mono text-xs">{db.allocated_storage_gb ?? "—"} GiB</td>
              <td className="px-4 py-3">
                <Link
                  to={`/utilization?type=rds&id=${encodeURIComponent(db.db_identifier)}`}
                  className="nb-btn nb-btn-sage px-3 py-1 text-xs uppercase"
                >
                  <Activity className="h-3.5 w-3.5" />
                  CHARTS
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LambdaTable({ items, emptyMsg }: { items: LambdaFunction[]; emptyMsg: string }) {
  if (items.length === 0) return <EmptyStateCard title="NO LAMBDA FUNCTIONS DISPLAYED" description={emptyMsg} />;
  return (
    <div className="nb-card-lg overflow-x-auto">
      <table className="w-full min-w-[760px] border-collapse text-left text-sm">
        <thead className="border-b-2 border-[#000000] bg-[#171e19] text-xs font-bold uppercase text-[#ffe17c]">
          <tr>
            <th className="px-4 py-3.5">FUNCTION NAME</th>
            <th className="px-4 py-3.5">RUNTIME</th>
            <th className="px-4 py-3.5">MEMORY</th>
            <th className="px-4 py-3.5">TIMEOUT</th>
            <th className="px-4 py-3.5">LAST MODIFIED</th>
            <th className="px-4 py-3.5">METRICS</th>
          </tr>
        </thead>
        <tbody className="divide-y-2 divide-[#000000]">
          {items.map((fn, idx) => (
            <tr key={fn.function_name} className={idx % 2 === 0 ? "bg-[#ffffff]" : "bg-[#f4f4f5]"}>
              <td className="px-4 py-3 font-mono text-xs font-bold">{fn.function_name}</td>
              <td className="px-4 py-3 font-mono text-xs">{fn.runtime || "Custom"}</td>
              <td className="px-4 py-3 font-mono text-xs">{fn.memory_mb ?? "—"} MB</td>
              <td className="px-4 py-3 font-mono text-xs">{fn.timeout_seconds ?? "—"} s</td>
              <td className="px-4 py-3 text-xs">{formatDate(fn.last_modified)}</td>
              <td className="px-4 py-3">
                <Link
                  to={`/utilization?type=lambda&id=${encodeURIComponent(fn.function_name)}`}
                  className="nb-btn nb-btn-sage px-3 py-1 text-xs uppercase"
                >
                  <Activity className="h-3.5 w-3.5" />
                  CHARTS
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
