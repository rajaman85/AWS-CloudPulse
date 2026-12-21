import React, { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  Copy,
  Cpu,
  Database,
  DollarSign,
  FolderOpen,
  Globe,
  HardDrive,
  Layers,
  Lightbulb,
  Link2,
  Network,
  Plus,
  Save,
  Server,
  Trash2,
} from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import { useAppSession } from "../lib/demoContext";
import type {
  ArchCatalogResponse,
  ArchCompareResponse,
  ArchComponent,
  ArchConnection,
  ArchProjectDetail,
  ArchProjectSummary,
  ArchServiceTemplate,
  ArchServiceType,
  ArchitectureEstimate,
  ConnectionSummary,
  PlannedVsActualResponse,
} from "../types/api";
import { EmptyStateCard, LoadingState, OriginBadge, PageHeader, formatUsd } from "../components/StatusPrimitives";

const SERVICE_ICONS: Record<ArchServiceType, React.ReactNode> = {
  ec2: <Server className="h-4 w-4" />,
  s3: <HardDrive className="h-4 w-4" />,
  rds: <Database className="h-4 w-4" />,
  lambda: <Cpu className="h-4 w-4" />,
  ebs: <Layers className="h-4 w-4" />,
  alb: <Network className="h-4 w-4" />,
  cloudfront: <Globe className="h-4 w-4" />,
};

export function ArchitectureTwinPage() {
  const { isDemoMode } = useAppSession();
  const [catalog, setCatalog] = useState<ArchCatalogResponse | null>(null);
  const [projects, setProjects] = useState<ArchProjectSummary[]>([]);
  const [connections, setConnections] = useState<ConnectionSummary[]>([]);
  const [activeProject, setActiveProject] = useState<ArchProjectDetail | null>(null);

  const [projectName, setProjectName] = useState("New CloudPulse Architecture");
  const [projectDesc, setProjectDesc] = useState("Multi-tier AWS workload plan");
  const [projectRegion, setProjectRegion] = useState("ap-south-1");
  const [linkedConnId, setLinkedConnId] = useState<number | "">("");

  const [components, setComponents] = useState<ArchComponent[]>([]);
  const [edges, setEdges] = useState<ArchConnection[]>([]);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [connectSourceKey, setConnectSourceKey] = useState<string | null>(null);

  const [estimate, setEstimate] = useState<ArchitectureEstimate | null>(null);
  const [baselineSnapshot, setBaselineSnapshot] = useState<{ name: string; components: ArchComponent[] } | null>(null);
  const [compareResult, setCompareResult] = useState<ArchCompareResponse | null>(null);
  const [pvaResult, setPvaResult] = useState<PlannedVsActualResponse | null>(null);
  const [periodStart, setPeriodStart] = useState(() => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-01`;
  });
  const [periodEnd, setPeriodEnd] = useState(() => {
    const d = new Date(Date.now() + 86400000);
    return d.toISOString().slice(0, 10);
  });

  const [activeTab, setActiveTab] = useState<"breakdown" | "suggestions" | "pva">("breakdown");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);

  const recalculate = async (comps: ArchComponent[], reg = projectRegion) => {
    try {
      const est = await api.archEstimate(reg, comps);
      setEstimate(est);
    } catch {
      // ignore transient errors
    }
  };

  const loadInitial = async () => {
    setLoading(true);
    try {
      const [cat, projList, connList] = await Promise.all([
        api.archCatalog(),
        api.archProjects(),
        api.connections().catch(() => []),
      ]);
      setCatalog(cat);
      setProjects(projList);
      setConnections(connList.filter((c) => c.connection_status === "connected"));
      if (projList.length > 0) {
        const detail = await api.archGetProject(projList[0].id);
        applyProjectDetail(detail);
      } else {
        // Start clean draft with 2 connected starter blocks so canvas is intuitive immediately
        const starter: ArchComponent[] = [
          {
            node_key: "alb-1",
            service_type: "alb",
            label: "Public ALB",
            region: "ap-south-1",
            pos_x: 60,
            pos_y: 85,
            config: { count: 1, hours_per_month: 730, avg_lcu: 1.0, data_processed_gb: 50 },
          },
          {
            node_key: "ec2-1",
            service_type: "ec2",
            label: "Web App EC2",
            region: "ap-south-1",
            pos_x: 310,
            pos_y: 85,
            config: {
              instance_type: "t3.small",
              count: 1,
              operating_system: "Linux",
              hours_per_month: 730,
              storage_gb: 20,
              storage_type: "gp3",
              pricing_model: "On-Demand",
              data_transfer_out_gb: 10,
            },
          },
        ];
        const starterEdges: ArchConnection[] = [
          { source_node_key: "alb-1", target_node_key: "ec2-1", relationship_label: "routes_to" },
        ];
        setComponents(starter);
        setEdges(starterEdges);
        setSelectedKey("ec2-1");
        await recalculate(starter, "ap-south-1");
      }
    } finally {
      setLoading(false);
    }
  };

  const applyProjectDetail = (d: ArchProjectDetail) => {
    setActiveProject(d);
    setProjectName(d.name);
    setProjectDesc(d.description);
    setProjectRegion(d.region);
    setLinkedConnId(d.aws_connection_id ?? "");
    setComponents(d.components);
    setEdges(d.connections);
    setSelectedKey(d.components[0]?.node_key ?? null);
    setEstimate(d.latest_estimate ?? null);
    setPvaResult(null);
  };

  useEffect(() => {
    loadInitial();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const addServiceNode = async (tpl: ArchServiceTemplate) => {
    const idx = components.length;
    const col = idx % 3;
    const row = Math.floor(idx / 3);
    const key = `${tpl.service_type}-${Date.now().toString(36).slice(-4)}`;
    const nextComp: ArchComponent = {
      node_key: key,
      service_type: tpl.service_type,
      label: `${tpl.display_name} ${idx + 1}`,
      region: projectRegion,
      pos_x: 50 + col * 240,
      pos_y: 50 + row * 145,
      config: { ...tpl.default_config },
    };
    const nextComps = [...components, nextComp];
    setComponents(nextComps);
    setSelectedKey(key);
    await recalculate(nextComps);
  };

  const duplicateSelected = async () => {
    const target = components.find((c) => c.node_key === selectedKey);
    if (!target) return;
    const key = `${target.service_type}-${Date.now().toString(36).slice(-4)}`;
    const copyComp: ArchComponent = {
      ...target,
      id: undefined,
      node_key: key,
      label: `${target.label} (Copy)`,
      pos_x: Math.min(target.pos_x + 40, 620),
      pos_y: Math.min(target.pos_y + 40, 380),
      config: { ...target.config },
    };
    const next = [...components, copyComp];
    setComponents(next);
    setSelectedKey(key);
    await recalculate(next);
  };

  const removeComponent = async (key: string) => {
    const nextComps = components.filter((c) => c.node_key !== key);
    const nextEdges = edges.filter((e) => e.source_node_key !== key && e.target_node_key !== key);
    setComponents(nextComps);
    setEdges(nextEdges);
    if (selectedKey === key) setSelectedKey(nextComps[0]?.node_key ?? null);
    await recalculate(nextComps);
  };

  const updateSelectedConfig = async (field: string, value: unknown) => {
    const next = components.map((c) =>
      c.node_key === selectedKey ? { ...c, config: { ...c.config, [field]: value } } : c
    );
    setComponents(next);
    await recalculate(next);
  };

  const updateSelectedMeta = async (patch: Partial<ArchComponent>) => {
    const next = components.map((c) => (c.node_key === selectedKey ? { ...c, ...patch } : c));
    setComponents(next);
    await recalculate(next);
  };

  const handleNodeClick = (key: string) => {
    if (connectSourceKey) {
      if (connectSourceKey !== key && !edges.some((e) => e.source_node_key === connectSourceKey && e.target_node_key === key)) {
        setEdges([...edges, { source_node_key: connectSourceKey, target_node_key: key, relationship_label: "connects_to" }]);
      }
      setConnectSourceKey(null);
      return;
    }
    setSelectedKey(key);
  };

  const nudgeNode = (dx: number, dy: number) => {
    if (!selectedKey) return;
    setComponents((prev) =>
      prev.map((c) =>
        c.node_key === selectedKey
          ? { ...c, pos_x: Math.max(20, Math.min(680, c.pos_x + dx)), pos_y: Math.max(20, Math.min(420, c.pos_y + dy)) }
          : c
      )
    );
  };

  const handleSaveProject = async () => {
    setBusy(true);
    setBanner(null);
    try {
      const payload = {
        name: projectName.trim() || "Untitled Architecture",
        description: projectDesc.trim(),
        region: projectRegion,
        aws_connection_id: linkedConnId === "" ? null : Number(linkedConnId),
        components,
        connections: edges,
      };
      const saved = activeProject
        ? await api.archUpdateProject(activeProject.id, payload)
        : await api.archCreateProject(payload);
      applyProjectDetail(saved);
      setProjects(await api.archProjects());
      setBanner(`Saved architecture "${saved.name}" with ${saved.components.length} component(s).`);
    } catch (err) {
      setBanner(err instanceof Error ? err.message : "Failed to save architecture.");
    } finally {
      setBusy(false);
    }
  };

  const handleNewProject = async () => {
    setActiveProject(null);
    setProjectName("New CloudPulse Design");
    setProjectDesc("Custom AWS workload design");
    setComponents([]);
    setEdges([]);
    setSelectedKey(null);
    setPvaResult(null);
    await recalculate([]);
  };

  const handleDeleteProject = async () => {
    if (!activeProject) return;
    setBusy(true);
    try {
      await api.archDeleteProject(activeProject.id);
      const list = await api.archProjects();
      setProjects(list);
      if (list.length > 0) {
        applyProjectDetail(await api.archGetProject(list[0].id));
      } else {
        await handleNewProject();
      }
      setBanner("Architecture project deleted.");
    } finally {
      setBusy(false);
    }
  };

  const handleCompareWithSnapshot = async () => {
    if (!baselineSnapshot) {
      setBaselineSnapshot({ name: `${projectName} (Baseline)`, components: JSON.parse(JSON.stringify(components)) });
      setBanner("Saved Configuration A baseline. Now adjust components and click COMPARE CONFIGS.");
      return;
    }
    setBusy(true);
    try {
      const res = await api.archCompare({
        baseline_name: baselineSnapshot.name,
        baseline_components: baselineSnapshot.components,
        candidate_name: `${projectName} (Modified)`,
        candidate_components: components,
      });
      setCompareResult(res);
    } finally {
      setBusy(false);
    }
  };

  const handlePlannedVsActual = async () => {
    setBusy(true);
    setBanner(null);
    try {
      let projId = activeProject?.id;
      if (!projId) {
        const saved = await api.archCreateProject({
          name: projectName,
          description: projectDesc,
          region: projectRegion,
          aws_connection_id: linkedConnId === "" ? null : Number(linkedConnId),
          components,
          connections: edges,
        });
        applyProjectDetail(saved);
        projId = saved.id;
      } else {
        await api.archUpdateProject(projId, {
          name: projectName,
          description: projectDesc,
          region: projectRegion,
          aws_connection_id: linkedConnId === "" ? null : Number(linkedConnId),
          components,
          connections: edges,
        });
      }
      const pva = await api.archPlannedVsActual(projId, {
        connection_id: linkedConnId === "" ? null : Number(linkedConnId),
        billing_period_start: periodStart,
        billing_period_end: periodEnd,
        demo: isDemoMode,
      });
      setPvaResult(pva);
      setActiveTab("pva");
    } catch (err) {
      setBanner(err instanceof Error ? err.message : "Failed to run Planned vs Actual tracking.");
    } finally {
      setBusy(false);
    }
  };

  if (loading || !catalog) return <LoadingState label="LOADING ARCHITECTURE COST TWIN..." />;

  const selectedComp = components.find((c) => c.node_key === selectedKey) || null;
  const selectedTemplate = selectedComp
    ? catalog.services.find((s) => s.service_type === selectedComp.service_type) || null
    : null;
  const costByKey = new Map((estimate?.breakdown || []).map((b) => [b.node_key, b]));

  return (
    <div className="space-y-6">
      <PageHeader
        title="ARCHITECTURE COST TWIN"
        subtitle="Design it. Price it. Deploy it. Track it. Optimize it."
      />

      {banner && (
        <div className="nb-card flex items-center justify-between bg-[#ffe17c] px-4 py-3 text-xs font-bold">
          <span>{banner}</span>
          <button type="button" onClick={() => setBanner(null)} className="underline">
            DISMISS
          </button>
        </div>
      )}

      {/* Project Toolbar */}
      <div className="nb-card-lg space-y-3 p-4">
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
          <div className="lg:col-span-3">
            <label className="mb-1 block text-[11px] font-bold uppercase">Saved Architecture</label>
            <div className="flex gap-2">
              <select
                value={activeProject?.id ?? ""}
                onChange={async (e) => {
                  const id = Number(e.target.value);
                  if (id) applyProjectDetail(await api.archGetProject(id));
                }}
                className="nb-input py-1.5 text-xs"
              >
                <option value="">-- Unsaved Draft --</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} (${p.last_estimated_monthly_usd?.toFixed(2) ?? "0.00"}/mo)
                  </option>
                ))}
              </select>
              <button type="button" onClick={handleNewProject} className="nb-btn nb-btn-white px-2.5 py-1.5 text-xs" title="New Project">
                <FolderOpen className="h-3.5 w-3.5" /> NEW
              </button>
            </div>
          </div>

          <div className="lg:col-span-3">
            <label className="mb-1 block text-[11px] font-bold uppercase">Project Name</label>
            <input
              type="text"
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
              className="nb-input py-1.5 text-xs font-bold"
            />
          </div>

          <div className="lg:col-span-2">
            <label className="mb-1 block text-[11px] font-bold uppercase">Default Region</label>
            <select value={projectRegion} onChange={(e) => setProjectRegion(e.target.value)} className="nb-input py-1.5 font-mono text-xs">
              {catalog.regions.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2">
            <label className="mb-1 block text-[11px] font-bold uppercase">Linked AWS Account</label>
            <select
              value={linkedConnId}
              onChange={(e) => setLinkedConnId(e.target.value ? Number(e.target.value) : "")}
              className="nb-input py-1.5 font-mono text-xs"
            >
              <option value="">Primary / None</option>
              {connections.map((c) => (
                <option key={c.id} value={c.id}>
                  AWS {c.aws_account_id_masked} ({c.region})
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-end gap-2 lg:col-span-2">
            <button type="button" onClick={handleSaveProject} disabled={busy} className="nb-btn nb-btn-primary flex-1 py-1.5 text-xs uppercase">
              <Save className="h-3.5 w-3.5" /> SAVE
            </button>
            {activeProject && (
              <button type="button" onClick={handleDeleteProject} disabled={busy} className="nb-btn nb-btn-charcoal px-2.5 py-1.5 text-xs" title="Delete Project">
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Main 3-Column Builder */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Left: Component Library */}
        <div className="nb-card-lg space-y-3 p-4 xl:col-span-3">
          <div className="flex items-center justify-between border-b-2 border-[#000000] pb-2">
            <h2 className="font-display text-sm font-extrabold uppercase">AWS COMPONENTS</h2>
            <span className="nb-badge bg-[#ffe17c]">{catalog.services.length} SERVICES</span>
          </div>
          <div className="space-y-2">
            {catalog.services.map((svc) => (
              <button
                key={svc.service_type}
                type="button"
                onClick={() => addServiceNode(svc)}
                className="nb-subcard flex w-full items-center justify-between p-2.5 text-left transition hover:bg-[#ffe17c]"
              >
                <div className="flex items-center gap-2.5">
                  <div className="flex h-8 w-8 items-center justify-center rounded-lg border-2 border-[#000000] bg-[#171e19] text-[#ffe17c]">
                    {SERVICE_ICONS[svc.service_type]}
                  </div>
                  <div>
                    <div className="text-xs font-bold">{svc.display_name}</div>
                    <div className="text-[10px] font-bold uppercase text-[#000000]/65">{svc.category}</div>
                  </div>
                </div>
                <Plus className="h-4 w-4" />
              </button>
            ))}
          </div>
        </div>

        {/* Center: Visual Canvas */}
        <div className="nb-card-lg flex flex-col p-4 xl:col-span-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b-2 border-[#000000] pb-2">
            <div>
              <h2 className="font-display text-sm font-extrabold uppercase">ARCHITECTURE CANVAS</h2>
              <div className="text-[11px] font-medium text-[#000000]/70">
                {connectSourceKey
                  ? `Select target node to connect from "${connectSourceKey}"`
                  : "Click a component to inspect & configure, or connect edges."}
              </div>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                onClick={() => {
                  if (!selectedKey) return;
                  setConnectSourceKey(connectSourceKey ? null : selectedKey);
                }}
                disabled={!selectedKey}
                className={`nb-btn px-2.5 py-1 text-[11px] uppercase ${connectSourceKey ? "nb-btn-yellow" : "nb-btn-white"}`}
              >
                <Link2 className="h-3 w-3" /> {connectSourceKey ? "CANCEL LINK" : "CONNECT NODE"}
              </button>
              <button
                type="button"
                onClick={duplicateSelected}
                disabled={!selectedKey}
                className="nb-btn nb-btn-sage px-2.5 py-1 text-[11px] uppercase"
              >
                <Copy className="h-3 w-3" /> DUPLICATE
              </button>
            </div>
          </div>

          {/* Interactive SVG + HTML Node Workspace */}
          <div className="nb-dots-yellow relative min-h-[380px] flex-1 overflow-auto rounded-xl border-2 border-[#000000] bg-[#f4f4f5] p-3">
            {components.length === 0 ? (
              <div className="flex h-full min-h-[340px] flex-col items-center justify-center text-center">
                <p className="font-display text-base font-extrabold uppercase">CANVAS IS EMPTY</p>
                <p className="mt-1 text-xs font-medium">Add EC2, S3, RDS, Lambda, EBS, ALB, or CloudFront from the left palette.</p>
              </div>
            ) : (
              <div className="relative h-[460px] min-w-[700px]">
                <svg className="pointer-events-none absolute inset-0 h-full w-full">
                  <defs>
                    <marker id="nb-arrow" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto">
                      <path d="M0,0 L6,3 L0,6 Z" fill="#000000" />
                    </marker>
                  </defs>
                  {edges.map((e, i) => {
                    const src = components.find((c) => c.node_key === e.source_node_key);
                    const dst = components.find((c) => c.node_key === e.target_node_key);
                    if (!src || !dst) return null;
                    return (
                      <line
                        key={i}
                        x1={src.pos_x + 95}
                        y1={src.pos_y + 42}
                        x2={dst.pos_x + 95}
                        y2={dst.pos_y + 42}
                        stroke="#000000"
                        strokeWidth={2.5}
                        strokeDasharray="6 3"
                        markerEnd="url(#nb-arrow)"
                      />
                    );
                  })}
                </svg>

                {components.map((comp) => {
                  const line = costByKey.get(comp.node_key);
                  const isSel = comp.node_key === selectedKey;
                  const isSrc = comp.node_key === connectSourceKey;
                  return (
                    <div
                      key={comp.node_key}
                      onClick={() => handleNodeClick(comp.node_key)}
                      style={{ left: `${comp.pos_x}px`, top: `${comp.pos_y}px`, width: "190px" }}
                      className={`absolute cursor-pointer rounded-xl border-2 border-[#000000] p-2.5 transition ${
                        isSrc
                          ? "bg-[#ffe17c] shadow-[6px_6px_0px_0px_#000000]"
                          : isSel
                          ? "bg-[#b7c6c2] shadow-[6px_6px_0px_0px_#000000]"
                          : "bg-[#ffffff] shadow-[4px_4px_0px_0px_#000000]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="inline-flex items-center gap-1 rounded border-2 border-[#000000] bg-[#171e19] px-1.5 py-0.5 text-[10px] font-bold uppercase text-[#ffe17c]">
                          {SERVICE_ICONS[comp.service_type]} {comp.service_type}
                        </span>
                        <span className="font-mono text-[11px] font-bold">
                          {formatUsd(line?.monthly_total_usd ?? 0)}
                        </span>
                      </div>
                      <div className="mt-1.5 truncate text-xs font-extrabold">{comp.label}</div>
                      <div className="truncate font-mono text-[10px] font-medium text-[#000000]/70">{comp.region}</div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Edge list & node positioning */}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap gap-1.5">
              {edges.map((e, i) => (
                <span key={i} className="nb-badge bg-[#ffffff] text-[10px]">
                  {e.source_node_key} <ArrowRight className="h-3 w-3" /> {e.target_node_key}
                  <button
                    type="button"
                    onClick={() => setEdges(edges.filter((_, idx) => idx !== i))}
                    className="ml-1 font-bold text-[#000000] underline"
                  >
                    x
                  </button>
                </span>
              ))}
            </div>
            {selectedKey && (
              <div className="flex items-center gap-1 font-mono text-[10px] font-bold">
                <span>MOVE:</span>
                <button type="button" onClick={() => nudgeNode(-30, 0)} className="nb-btn nb-btn-white px-2 py-0.5">←</button>
                <button type="button" onClick={() => nudgeNode(0, -25)} className="nb-btn nb-btn-white px-2 py-0.5">↑</button>
                <button type="button" onClick={() => nudgeNode(0, 25)} className="nb-btn nb-btn-white px-2 py-0.5">↓</button>
                <button type="button" onClick={() => nudgeNode(30, 0)} className="nb-btn nb-btn-white px-2 py-0.5">→</button>
              </div>
            )}
          </div>
        </div>

        {/* Right: Component Config Inspector */}
        <div className="nb-card-lg space-y-4 p-4 xl:col-span-4">
          <div className="flex items-center justify-between border-b-2 border-[#000000] pb-2">
            <h2 className="font-display text-sm font-extrabold uppercase">CONFIGURATION</h2>
            {selectedComp && (
              <button
                type="button"
                onClick={() => removeComponent(selectedComp.node_key)}
                className="nb-btn nb-btn-charcoal px-2.5 py-1 text-[11px] uppercase"
              >
                <Trash2 className="h-3 w-3" /> REMOVE
              </button>
            )}
          </div>

          {!selectedComp || !selectedTemplate ? (
            <EmptyStateCard title="NO NODE SELECTED" description="Click any service block on the canvas to configure specifications." />
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="mb-1 block text-[11px] font-bold uppercase">Label</label>
                  <input
                    type="text"
                    value={selectedComp.label}
                    onChange={(e) => updateSelectedMeta({ label: e.target.value })}
                    className="nb-input py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-bold uppercase">Region</label>
                  <select
                    value={selectedComp.region}
                    onChange={(e) => updateSelectedMeta({ region: e.target.value })}
                    className="nb-input py-1.5 font-mono text-xs"
                  >
                    {catalog.regions.map((r) => (
                      <option key={r} value={r}>
                        {r}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                {selectedTemplate.fields.map((f) => {
                  const val = selectedComp.config[f.key];
                  if (f.type === "boolean") {
                    return (
                      <label key={f.key} className="nb-subcard flex cursor-pointer items-center justify-between px-3 py-2 text-xs font-bold sm:col-span-2">
                        <span>{f.label}</span>
                        <input
                          type="checkbox"
                          checked={Boolean(val)}
                          onChange={(e) => updateSelectedConfig(f.key, e.target.checked)}
                          className="h-4 w-4 accent-[#000000]"
                        />
                      </label>
                    );
                  }
                  if (f.type === "select") {
                    return (
                      <div key={f.key}>
                        <label className="mb-1 block text-[11px] font-bold uppercase">{f.label}</label>
                        <select
                          value={String(val ?? f.options?.[0] ?? "")}
                          onChange={(e) => {
                            const raw = e.target.value;
                            const parsed = typeof f.options?.[0] === "number" ? Number(raw) : raw;
                            updateSelectedConfig(f.key, parsed);
                          }}
                          className="nb-input py-1.5 font-mono text-xs"
                        >
                          {f.options?.map((opt) => (
                            <option key={String(opt)} value={String(opt)}>
                              {String(opt)}
                            </option>
                          ))}
                        </select>
                      </div>
                    );
                  }
                  return (
                    <div key={f.key}>
                      <label className="mb-1 block text-[11px] font-bold uppercase">{f.label}</label>
                      <input
                        type="number"
                        min={f.min ?? 0}
                        max={f.max ?? 999999999}
                        step="any"
                        value={Number(val ?? 0)}
                        onChange={(e) => updateSelectedConfig(f.key, Number(e.target.value))}
                        className="nb-input py-1.5 font-mono text-xs"
                      />
                    </div>
                  );
                })}
              </div>

              {/* Selected Component Summary */}
              {costByKey.get(selectedComp.node_key) && (
                <div className="nb-subcard bg-[#ffe17c] p-3 text-xs">
                  <div className="flex items-center justify-between font-bold uppercase">
                    <span>NODE ESTIMATE</span>
                    <span className="font-mono text-sm">
                      {formatUsd(costByKey.get(selectedComp.node_key)!.monthly_total_usd)} /MO
                    </span>
                  </div>
                  <div className="mt-1 font-mono text-[11px]">
                    Source: {costByKey.get(selectedComp.node_key)!.pricing_source} (updated{" "}
                    {costByKey.get(selectedComp.node_key)!.pricing_last_updated})
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Cost KPI Bar */}
      {estimate && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div className="nb-card bg-[#ffe17c] p-5">
            <div className="flex items-center justify-between text-xs font-bold uppercase">
              <span>ESTIMATED PLANNED MONTHLY</span>
              <DollarSign className="h-4 w-4" />
            </div>
            <div className="mt-2 font-display text-3xl font-extrabold">{formatUsd(estimate.total_estimated_monthly_usd)}</div>
            <div className="mt-1 font-mono text-[11px] font-bold">{estimate.cost_classification}</div>
          </div>
          <div className="nb-card p-5">
            <div className="text-xs font-bold uppercase">ANNUALIZED ESTIMATE</div>
            <div className="mt-2 font-display text-3xl font-extrabold">{formatUsd(estimate.total_estimated_annual_usd)}</div>
            <div className="mt-1 font-mono text-[11px] font-bold">
              Pricing Source: {estimate.pricing_source} ({estimate.pricing_last_updated})
            </div>
          </div>
          <div className="nb-card bg-[#171e19] p-5 text-[#ffe17c]">
            <div className="text-xs font-bold uppercase text-[#b7c6c2]">OPTIMIZATION POTENTIAL</div>
            <div className="mt-2 font-display text-3xl font-extrabold">
              {estimate.suggestions.length} SUGGESTION{estimate.suggestions.length === 1 ? "" : "S"}
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              <button type="button" onClick={handleCompareWithSnapshot} className="nb-btn nb-btn-yellow px-2.5 py-1 text-[11px] uppercase">
                {baselineSnapshot ? "COMPARE CONFIGS" : "PIN BASELINE"}
              </button>
              <button type="button" onClick={handlePlannedVsActual} disabled={busy} className="nb-btn nb-btn-white px-2.5 py-1 text-[11px] uppercase">
                <Activity className="h-3.5 w-3.5" /> TRACK ACTUALS →
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Config A vs B Comparison Result */}
      {compareResult && (
        <div className="nb-card-lg space-y-3 bg-[#b7c6c2] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-display text-base font-extrabold uppercase">CONFIGURATION COMPARISON</h3>
            <button type="button" onClick={() => setCompareResult(null)} className="text-xs font-bold underline">
              CLEAR
            </button>
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="nb-subcard bg-[#ffffff] p-3">
              <div className="text-[11px] font-bold uppercase">{compareResult.baseline_name}</div>
              <div className="mt-1 font-display text-xl font-extrabold">{formatUsd(compareResult.baseline_monthly_usd)}/mo</div>
            </div>
            <div className="nb-subcard bg-[#ffffff] p-3">
              <div className="text-[11px] font-bold uppercase">{compareResult.candidate_name}</div>
              <div className="mt-1 font-display text-xl font-extrabold">{formatUsd(compareResult.candidate_monthly_usd)}/mo</div>
            </div>
            <div className="nb-subcard bg-[#ffe17c] p-3">
              <div className="text-[11px] font-bold uppercase">MONTHLY DIFFERENCE</div>
              <div className="mt-1 font-display text-xl font-extrabold">
                {compareResult.monthly_difference_usd >= 0 ? "+" : ""}
                {formatUsd(compareResult.monthly_difference_usd)} ({compareResult.percentage_change}%)
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tabbed Breakdown / Suggestions / Planned vs Actual */}
      <div className="nb-card-lg space-y-4 p-5">
        <div className="flex flex-wrap gap-2 border-b-2 border-[#000000] pb-3">
          <button
            type="button"
            onClick={() => setActiveTab("breakdown")}
            className={`nb-btn text-xs uppercase ${activeTab === "breakdown" ? "nb-btn-yellow" : "nb-btn-white"}`}
          >
            COST BREAKDOWN &amp; ASSUMPTIONS
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("suggestions")}
            className={`nb-btn text-xs uppercase ${activeTab === "suggestions" ? "nb-btn-yellow" : "nb-btn-white"}`}
          >
            <Lightbulb className="h-3.5 w-3.5" /> OPTIMIZATION SUGGESTIONS ({estimate?.suggestions.length ?? 0})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("pva")}
            className={`nb-btn text-xs uppercase ${activeTab === "pva" ? "nb-btn-yellow" : "nb-btn-white"}`}
          >
            <Activity className="h-3.5 w-3.5" /> PLANNED VS ACTUAL TRACKER
          </button>
        </div>

        {activeTab === "breakdown" && estimate && (
          <div className="space-y-4">
            <div className="overflow-x-auto rounded-xl border-2 border-[#000000]">
              <table className="min-w-full divide-y-2 divide-[#000000] text-left text-xs">
                <thead className="bg-[#171e19] text-[#ffe17c]">
                  <tr>
                    <th className="px-3 py-2.5 font-bold uppercase">Component</th>
                    <th className="px-3 py-2.5 font-bold uppercase">Region</th>
                    <th className="px-3 py-2.5 font-bold uppercase">Compute</th>
                    <th className="px-3 py-2.5 font-bold uppercase">Storage</th>
                    <th className="px-3 py-2.5 font-bold uppercase">Req / Net</th>
                    <th className="px-3 py-2.5 font-bold uppercase">Monthly Est.</th>
                    <th className="px-3 py-2.5 font-bold uppercase">Pricing Source</th>
                  </tr>
                </thead>
                <tbody className="divide-y-2 divide-[#000000] bg-[#ffffff]">
                  {estimate.breakdown.map((b) => (
                    <tr key={b.node_key} className="even:bg-[#f4f4f5]">
                      <td className="px-3 py-2.5 font-bold">
                        {b.label} <span className="font-mono text-[10px] uppercase">({b.service_type})</span>
                      </td>
                      <td className="px-3 py-2.5 font-mono">{b.region}</td>
                      <td className="px-3 py-2.5 font-mono">{formatUsd(b.compute_usd)}</td>
                      <td className="px-3 py-2.5 font-mono">{formatUsd(b.storage_usd)}</td>
                      <td className="px-3 py-2.5 font-mono">{formatUsd(b.requests_usd + b.data_transfer_usd)}</td>
                      <td className="px-3 py-2.5 font-mono font-bold">{formatUsd(b.monthly_total_usd)}</td>
                      <td className="px-3 py-2.5">
                        <span className={`nb-badge ${b.pricing_source === "aws_pricing_api" ? "bg-[#b7c6c2]" : "bg-[#ffe17c]"}`}>
                          {b.pricing_source}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="nb-subcard p-4">
              <div className="text-xs font-bold uppercase">ESTIMATION ASSUMPTIONS &amp; PRICING TRANSPARENCY</div>
              <p className="mt-1 text-xs font-medium">{catalog.pricing_note}</p>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs font-medium">
                {estimate.assumptions.map((a, idx) => (
                  <li key={idx}>{a}</li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {activeTab === "suggestions" && estimate && (
          <div className="space-y-3">
            {estimate.suggestions.length === 0 ? (
              <EmptyStateCard
                title="NO ARCHITECTURE ALTERNATIVES FLAGGED"
                description="Your current component specifications already match CloudPulse's baseline efficiency checks."
              />
            ) : (
              estimate.suggestions.map((s) => (
                <div key={s.suggestion_id} className="nb-subcard space-y-2 bg-[#ffffff] p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="nb-badge bg-[#ffe17c] uppercase">{s.service_type}</span>
                      <span className="font-display text-sm font-extrabold uppercase">{s.title}</span>
                    </div>
                    <span className="nb-badge bg-[#b7c6c2] font-mono">
                      EST. DELTA: {formatUsd(s.estimated_monthly_delta_usd)}/MO ({s.potential_savings_pct}% SAVINGS)
                    </span>
                  </div>
                  <div className="grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
                    <div>
                      <strong>CURRENT:</strong> <span className="font-mono">{s.current_config}</span>
                    </div>
                    <div>
                      <strong>SUGGESTED:</strong> <span className="font-mono">{s.suggested_config}</span>
                    </div>
                  </div>
                  <div className="text-xs font-medium">
                    <strong>TRADE-OFFS:</strong> {s.trade_offs} &middot; <strong>CONFIDENCE:</strong> {s.confidence}
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === "pva" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-end gap-3">
              <div>
                <label className="mb-1 block text-[11px] font-bold uppercase">Period Start</label>
                <input type="date" value={periodStart} onChange={(e) => setPeriodStart(e.target.value)} className="nb-input py-1.5 font-mono text-xs" />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-bold uppercase">Period End</label>
                <input type="date" value={periodEnd} onChange={(e) => setPeriodEnd(e.target.value)} className="nb-input py-1.5 font-mono text-xs" />
              </div>
              <button type="button" onClick={handlePlannedVsActual} disabled={busy} className="nb-btn nb-btn-primary py-2 text-xs uppercase">
                {busy ? "COMPARING..." : "RUN PLANNED VS ACTUAL →"}
              </button>
            </div>

            {!pvaResult ? (
              <EmptyStateCard
                title="NO COMPARISON RUN YET"
                description="Select a billing window and click RUN PLANNED VS ACTUAL to compare this design against your connected AWS account's Cost Explorer data."
              />
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border-2 border-[#000000] bg-[#ffe17c] px-4 py-3 text-xs font-bold">
                  <span>{pvaResult.cost_scope_notice}</span>
                  <OriginBadge origin={pvaResult.data_origin as "aws_live" | "aws_cached" | "demo" | "unavailable"} />
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
                  <div className="nb-subcard bg-[#ffffff] p-3">
                    <div className="text-[11px] font-bold uppercase">PLANNED MONTHLY</div>
                    <div className="mt-1 font-display text-2xl font-extrabold">{formatUsd(pvaResult.planned_monthly_usd)}</div>
                  </div>
                  <div className="nb-subcard bg-[#ffffff] p-3">
                    <div className="text-[11px] font-bold uppercase">ACTUAL COST EXPLORER</div>
                    <div className="mt-1 font-display text-2xl font-extrabold">
                      {pvaResult.actual_billed_usd !== null && pvaResult.actual_billed_usd !== undefined
                        ? formatUsd(pvaResult.actual_billed_usd)
                        : "UNAVAILABLE"}
                    </div>
                  </div>
                  <div className="nb-subcard bg-[#ffffff] p-3">
                    <div className="text-[11px] font-bold uppercase">AWS FORECAST</div>
                    <div className="mt-1 font-display text-2xl font-extrabold">
                      {pvaResult.forecast_monthly_usd !== null && pvaResult.forecast_monthly_usd !== undefined
                        ? formatUsd(pvaResult.forecast_monthly_usd)
                        : "UNAVAILABLE"}
                    </div>
                  </div>
                  <div className="nb-subcard bg-[#b7c6c2] p-3">
                    <div className="text-[11px] font-bold uppercase">VARIANCE / DEVIATION</div>
                    <div className="mt-1 font-display text-2xl font-extrabold">
                      {pvaResult.difference_usd !== null && pvaResult.difference_usd !== undefined
                        ? `${pvaResult.difference_usd >= 0 ? "+" : ""}${formatUsd(pvaResult.difference_usd)}`
                        : "—"}
                    </div>
                  </div>
                </div>

                <div className="nb-subcard bg-[#171e19] p-4 text-xs font-medium text-[#ffe17c]">
                  <strong className="uppercase">VARIANCE EXPLANATION:</strong> {pvaResult.explanation}
                </div>

                {pvaResult.service_comparisons.length > 0 && (
                  <div className="h-64 rounded-xl border-2 border-[#000000] bg-[#ffffff] p-3">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={pvaResult.service_comparisons}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#00000022" />
                        <XAxis dataKey="service_group" tick={{ fontSize: 11, fill: "#000000" }} />
                        <YAxis tick={{ fontSize: 11, fill: "#000000" }} />
                        <Tooltip />
                        <Bar dataKey="planned_monthly_usd" name="Planned ($)" fill="#b7c6c2" stroke="#000000" strokeWidth={2} />
                        <Bar dataKey="actual_billed_usd" name="Actual ($)" fill="#ffe17c" stroke="#000000" strokeWidth={2} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
