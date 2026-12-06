import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { GitBranch, RefreshCw, Share2 } from "lucide-react";
import { api, errorMessage } from "../api/client";
import { useApi } from "../hooks/useApi";
import type { LineageGraph, LineageNode } from "../api/types";
import { PageHeader } from "../components/UI";
import { DatasetSelect } from "../components/DatasetSelect";
import { ErrorBox, Loading, EmptyState, SuccessBanner } from "../components/Feedback";
import { StatusBadge } from "../components/StatusBadge";

const WIDTH = 1100;
const HEIGHT = 620;
const NODE_W = 190;
const NODE_H = 46;

function computeLayout(graph: LineageGraph) {
  const nodes = graph.nodes;
  const edges = graph.edges;
  const incoming = new Map<number, number[]>();
  const outgoing = new Map<number, number[]>();
  nodes.forEach((node) => {
    incoming.set(node.id, []);
    outgoing.set(node.id, []);
  });
  edges.forEach((edge) => {
    outgoing.get(edge.source)?.push(edge.target);
    incoming.get(edge.target)?.push(edge.source);
  });
  const indegree = new Map<number, number>();
  nodes.forEach((node) => indegree.set(node.id, (incoming.get(node.id) || []).length));
  const queue = nodes.filter((node) => (indegree.get(node.id) || 0) === 0).map((node) => node.id);
  const rank = new Map<number, number>();
  queue.forEach((id) => rank.set(id, 0));
  while (queue.length) {
    const id = queue.shift()!;
    const current = rank.get(id) || 0;
    for (const target of outgoing.get(id) || []) {
      rank.set(target, Math.max(rank.get(target) || 0, current + 1));
      indegree.set(target, (indegree.get(target) || 0) - 1);
      if ((indegree.get(target) || 0) === 0) queue.push(target);
    }
  }
  const unassigned = nodes.filter((node) => !rank.has(node.id));
  unassigned.forEach((node) => rank.set(node.id, 0));
  const levels = new Map<number, number[]>();
  nodes.forEach((node) => {
    const level = rank.get(node.id) || 0;
    if (!levels.has(level)) levels.set(level, []);
    levels.get(level)!.push(node.id);
  });
  const maxLevel = Math.max(0, ...Array.from(levels.keys()));
  const positions = new Map<number, { x: number; y: number }>();
  levels.forEach((ids, level) => {
    const count = ids.length;
    ids.forEach((id, index) => {
      const x = 60 + (level * (WIDTH - 220)) / Math.max(maxLevel, 1);
      const y = ((index + 1) * HEIGHT) / (count + 1);
      positions.set(id, { x, y });
    });
  });
  return { positions, maxLevel };
}

function LineageCanvas({
  graph,
  onSelect,
}: {
  graph: LineageGraph;
  onSelect: (node: LineageNode) => void;
}) {
  const { positions } = useMemo(() => computeLayout(graph), [graph]);
  const nodeMap = useMemo(() => new Map(graph.nodes.map((node) => [node.id, node])), [graph]);
  return (
    <div className="overflow-auto rounded-xl border border-slate-200 bg-white">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="h-[620px] w-full min-w-[760px]">
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" fill="#94a3b8" />
          </marker>
        </defs>
        {graph.edges.map((edge) => {
          const source = positions.get(edge.source);
          const target = positions.get(edge.target);
          if (!source || !target) return null;
          const x1 = source.x + NODE_W;
          const y1 = source.y + NODE_H / 2;
          const x2 = target.x;
          const y2 = target.y + NODE_H / 2;
          const midX = (x1 + x2) / 2;
          return (
            <g key={edge.id}>
              <path
                d={`M ${x1} ${y1} C ${midX} ${y1}, ${midX} ${y2}, ${x2} ${y2}`}
                fill="none"
                stroke="#cbd5e1"
                strokeWidth={2}
                markerEnd="url(#arrow)"
              />
              <title>{edge.label}</title>
            </g>
          );
        })}
        {graph.nodes.map((node) => {
          const position = positions.get(node.id);
          if (!position) return null;
          const isPipeline = node.type === "PIPELINE";
          return (
            <g
              key={node.id}
              transform={`translate(${position.x}, ${position.y})`}
              className={node.dataset_id ? "cursor-pointer" : ""}
              onClick={() => onSelect(node)}
            >
              <rect
                width={NODE_W}
                height={NODE_H}
                rx={10}
                fill={isPipeline ? "#fffbeb" : "#eef2ff"}
                stroke={isPipeline ? "#f59e0b" : "#6366f1"}
                strokeWidth={1.5}
              />
              <text x={12} y={19} className="fill-slate-500" style={{ fontSize: 9, fontWeight: 700, letterSpacing: 0.6 }}>
                {isPipeline ? "PIPELINE" : String(node.type || "DATASET")}
              </text>
              <text x={12} y={35} className="fill-slate-800" style={{ fontSize: 12, fontWeight: 600 }}>
                {node.label.length > 26 ? `${node.label.slice(0, 25)}…` : node.label}
              </text>
            </g>
          );
        })}
        {graph.nodes.length === 0 && (
          <text x={WIDTH / 2} y={HEIGHT / 2} textAnchor="middle" className="fill-slate-400" style={{ fontSize: 14 }}>
            No lineage recorded for this dataset yet. Run a sync to load foreign-key relationships.
          </text>
        )}
      </svg>
    </div>
  );
}

export function LineagePage() {
  const [params, setParams] = useSearchParams();
  const datasetId = params.get("dataset") || "";
  const [depth, setDepth] = useState("3");
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const graph = useApi<LineageGraph>(
    datasetId ? `/lineage/graph/?dataset=${datasetId}&depth=${depth}` : null,
    [datasetId, depth]
  );

  useEffect(() => {
    setNotice(null);
    setError(null);
  }, [datasetId]);

  const selectNode = (node: LineageNode) => {
    if (node.dataset_id) {
      setParams({ dataset: String(node.dataset_id) });
    }
  };

  const sync = async () => {
    if (!datasetId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const { data } = await api.post("/lineage/sync/", { dataset: Number(datasetId) });
      setNotice(`Lineage synced — ${data.created_edges ?? 0} new edge(s) discovered.`);
      graph.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const upstream = useMemo(() => {
    if (!graph.data) return new Set<number>();
    const set = new Set<number>();
    const target = graph.data.nodes.find((node) => String(node.dataset_id) === datasetId);
    if (!target) return set;
    const stack = [target.id];
    while (stack.length) {
      const id = stack.pop()!;
      graph.data.edges
        .filter((edge) => edge.target === id)
        .forEach((edge) => {
          if (!set.has(edge.source)) {
            set.add(edge.source);
            stack.push(edge.source);
          }
        });
    }
    return set;
  }, [graph.data, datasetId]);

  const downstream = useMemo(() => {
    if (!graph.data) return new Set<number>();
    const set = new Set<number>();
    const source = graph.data.nodes.find((node) => String(node.dataset_id) === datasetId);
    if (!source) return set;
    const stack = [source.id];
    while (stack.length) {
      const id = stack.pop()!;
      graph.data.edges
        .filter((edge) => edge.source === id)
        .forEach((edge) => {
          if (!set.has(edge.target)) {
            set.add(edge.target);
            stack.push(edge.target);
          }
        });
    }
    return set;
  }, [graph.data, datasetId]);

  return (
    <div>
      <PageHeader
        title="Lineage"
        subtitle="Real foreign-key and pipeline transformation edges, traversed breadth-first from the selected dataset."
        actions={
          datasetId ? (
            <button className="btn-secondary" onClick={sync} disabled={busy}>
              <RefreshCw className={`h-4 w-4 ${busy ? "animate-spin" : ""}`} /> Sync lineage
            </button>
          ) : undefined
        }
      />

      {notice && <div className="mb-4"><SuccessBanner message={notice} onClose={() => setNotice(null)} /></div>}
      {error && <div className="mb-4"><ErrorBox message={error} /></div>}

      <div className="card mb-5 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[280px] flex-1">
            <span className="label">Dataset</span>
            <DatasetSelect value={datasetId} onChange={(value) => setParams(value ? { dataset: value } : {})} />
          </div>
          <div>
            <span className="label">Depth</span>
            <select className="input w-32" value={depth} onChange={(e) => setDepth(e.target.value)}>
              {[1, 2, 3, 4, 5].map((value) => (
                <option key={value} value={value}>{value}</option>
              ))}
            </select>
          </div>
          <div className="flex items-center gap-4 text-xs text-slate-500">
            <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded bg-brand-100 ring-1 ring-brand-400" /> Dataset</span>
            <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded bg-amber-50 ring-1 ring-amber-400" /> Pipeline</span>
          </div>
        </div>
      </div>

      {!datasetId ? (
        <EmptyState title="Choose a dataset" description="Select a dataset to trace its upstream and downstream lineage." />
      ) : graph.loading ? (
        <Loading label="Traversing lineage graph" />
      ) : graph.error ? (
        <ErrorBox message={graph.error} onRetry={graph.reload} />
      ) : graph.data ? (
        <div className="grid gap-4 xl:grid-cols-4">
          <div className="xl:col-span-3">
            <LineageCanvas graph={graph.data} onSelect={selectNode} />
          </div>
          <div className="space-y-4">
            <div className="card p-4">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <Share2 className="h-4 w-4 text-brand-500" /> Graph summary
              </h3>
              <dl className="mt-3 space-y-2 text-sm">
                <div className="flex justify-between">
                  <dt className="text-slate-500">Nodes</dt>
                  <dd className="font-semibold text-slate-800">{graph.data.nodes.length}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Edges</dt>
                  <dd className="font-semibold text-slate-800">{graph.data.edges.length}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Upstream</dt>
                  <dd className="font-semibold text-slate-800">{upstream.size}</dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Downstream</dt>
                  <dd className="font-semibold text-slate-800">{downstream.size}</dd>
                </div>
              </dl>
            </div>
            <div className="card p-4">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <GitBranch className="h-4 w-4 text-brand-500" /> Relationships
              </h3>
              <div className="mt-3 max-h-72 space-y-2 overflow-y-auto text-xs">
                {graph.data.edges.length === 0 && <p className="text-slate-400">No edges recorded. Try syncing lineage.</p>}
                {graph.data.edges.map((edge) => {
                  const source = graph.data!.nodes.find((node) => node.id === edge.source);
                  const target = graph.data!.nodes.find((node) => node.id === edge.target);
                  return (
                    <div key={edge.id} className="rounded-lg border border-slate-200 p-2">
                      <p className="font-medium text-slate-700">
                        {source?.label || edge.source} → {target?.label || edge.target}
                      </p>
                      <p className="mt-0.5 flex items-center gap-1 text-slate-400">
                        <StatusBadge value={edge.type} label={edge.label} tone="slate" />
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
