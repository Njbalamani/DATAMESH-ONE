import { useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Database,
  Gauge,
  HardDrive,
  ShieldAlert,
  Workflow,
} from "lucide-react";
import { useApi } from "../hooks/useApi";
import type { AnalyticsOverview, QualityTrendPoint } from "../api/types";
import { PageHeader, StatCard } from "../components/UI";
import { PlotlyChart } from "../components/PlotlyChart";
import { ErrorBox, Loading, EmptyState } from "../components/Feedback";
import { StatusBadge } from "../components/StatusBadge";
import { formatCompact, formatDateTime, formatDuration, formatNumber, titleCase } from "../utils/format";

interface StorageResponse {
  by_source: Array<{ source_id: number; source_name: string; source_type: string; datasets: number; rows: number; columns: number }>;
  top_datasets: Array<{ id: number; name: string; row_count: number; column_count: number }>;
}
interface PiiResponse {
  total_columns: number;
  pii_columns: number;
  datasets_with_pii: number;
  by_dataset: Array<{ dataset_id: number; dataset_name: string; pii_columns: number }>;
  by_sensitivity: Record<string, number>;
}
interface PipelineResponse {
  total: number;
  last_30d: number;
  by_status: Record<string, number>;
  avg_duration_ms: number;
  rows_written_30d: number;
}
interface ActivityResponse {
  by_day: Array<{ date: string; count: number }>;
  latest: Array<{ id: number; user: string; action: string; path: string; status_code: number; created_at: string }>;
}
interface SourceHealthResponse {
  by_status: Record<string, number>;
  results: Array<{ id: number; name: string; type: string; status: string; last_tested_at: string | null; message: string }>;
}

export function AnalyticsPage() {
  const [days, setDays] = useState("30");
  const overview = useApi<AnalyticsOverview>("/analytics/overview/");
  const trend = useApi<{ results: QualityTrendPoint[] }>(`/analytics/quality-trend/?days=${days}`);
  const storage = useApi<StorageResponse>("/analytics/storage/");
  const pii = useApi<PiiResponse>("/analytics/pii/");
  const pipelines = useApi<PipelineResponse>("/analytics/pipelines/");
  const activity = useApi<ActivityResponse>("/analytics/activity/");
  const health = useApi<SourceHealthResponse>("/analytics/source-health/");

  const trendData = useMemo(() => {
    const rows = trend.data?.results || [];
    return [
      { x: rows.map((row) => row.date), y: rows.map((row) => row.avg_score), type: "scatter", mode: "lines+markers", name: "Quality", line: { color: "#4f46e5", width: 3 } },
      { x: rows.map((row) => row.date), y: rows.map((row) => row.avg_completeness), type: "scatter", mode: "lines", name: "Completeness", line: { color: "#0ea5e9", width: 2, dash: "dot" } },
    ];
  }, [trend.data]);

  const storageData = useMemo(() => {
    const rows = storage.data?.by_source || [];
    return [{ x: rows.map((row) => row.source_name), y: rows.map((row) => row.rows), type: "bar", marker: { color: "#4f46e5" } }];
  }, [storage.data]);

  const piiData = useMemo(() => {
    const rows = (pii.data?.by_dataset || []).slice(0, 10);
    return [{ x: rows.map((row) => row.pii_columns), y: rows.map((row) => row.dataset_name), type: "bar", orientation: "h", marker: { color: "#e11d48" } }];
  }, [pii.data]);

  const activityData = useMemo(() => {
    const rows = activity.data?.by_day || [];
    return [{ x: rows.map((row) => row.date), y: rows.map((row) => row.count), type: "bar", marker: { color: "#0ea5e9" } }];
  }, [activity.data]);

  const domainData = useMemo(() => {
    const entries = Object.entries(overview.data?.datasets_by_domain || {});
    return [{ labels: entries.map(([key]) => key || "unassigned"), values: entries.map(([, value]) => value), type: "pie", hole: 0.5 }];
  }, [overview.data]);

  if (overview.loading) return <Loading label="Aggregating analytics" />;
  if (overview.error) return <ErrorBox message={overview.error} onRetry={overview.reload} />;
  const stats = overview.data!;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Analytics"
        subtitle="Live aggregates across the catalog, profiling, quality, lineage and governance domains."
        actions={
          <select className="input w-40" value={days} onChange={(e) => setDays(e.target.value)}>
            <option value="7">Last 7 days</option>
            <option value="30">Last 30 days</option>
            <option value="90">Last 90 days</option>
            <option value="365">Last year</option>
          </select>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Catalog coverage" value={`${formatNumber(stats.datasets)} datasets`} hint={`${formatNumber(stats.columns)} columns · ${formatCompact(stats.total_rows)} rows`} icon={<Database className="h-5 w-5" />} />
        <StatCard title="Quality score" value={`${stats.avg_quality_score.toFixed(1)}%`} hint={`${formatNumber(stats.quality_runs_30d)} rule runs in 30 days`} icon={<Gauge className="h-5 w-5" />} accent="emerald" />
        <StatCard title="Open alerts" value={formatNumber(stats.open_alerts)} hint={`${formatNumber(stats.critical_alerts)} critical`} icon={<AlertTriangle className="h-5 w-5" />} accent="rose" />
        <StatCard title="Pipelines" value={formatNumber(stats.pipelines)} hint={`${formatNumber(pipelines.data?.last_30d || 0)} executions in 30 days`} icon={<Workflow className="h-5 w-5" />} accent="sky" />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="card p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-slate-900">Quality & completeness trend</h2>
          <p className="text-xs text-slate-400">Average profile metrics per day</p>
          {trend.data && trend.data.results.length > 0 ? (
            <PlotlyChart data={trendData} layout={{ yaxis: { range: [0, 100] }, showlegend: true, legend: { orientation: "h" } }} />
          ) : (
            <EmptyState title="No profiles in range" />
          )}
        </div>
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Datasets by domain</h2>
          {Object.keys(stats.datasets_by_domain).length > 0 ? (
            <PlotlyChart data={domainData} className="h-80" />
          ) : (
            <EmptyState title="No domains assigned" />
          )}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Rows by data source</h2>
          <p className="text-xs text-slate-400">Catalogued row counts per source</p>
          {storage.data && storage.data.by_source.length > 0 ? (
            <PlotlyChart data={storageData} layout={{ xaxis: { tickangle: -20 }, margin: { b: 80 } }} />
          ) : (
            <EmptyState title="No storage data" />
          )}
        </div>
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Activity volume</h2>
          <p className="text-xs text-slate-400">Audited API events over the last 7 days</p>
          {activity.data && activity.data.by_day.length > 0 ? (
            <PlotlyChart data={activityData} />
          ) : (
            <EmptyState title="No recent activity" />
          )}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">PII exposure</h2>
          <div className="mt-3 space-y-2 text-sm">
            <div className="flex justify-between"><span className="text-slate-500">Total columns</span><span className="font-semibold text-slate-800">{formatNumber(pii.data?.total_columns || 0)}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">PII columns</span><span className="font-semibold text-rose-600">{formatNumber(pii.data?.pii_columns || 0)}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Datasets with PII</span><span className="font-semibold text-slate-800">{formatNumber(pii.data?.datasets_with_pii || 0)}</span></div>
          </div>
          {pii.data && pii.data.by_dataset.length > 0 && (
            <PlotlyChart data={piiData} layout={{ margin: { l: 120, t: 20, b: 30 } }} className="mt-3 h-56" />
          )}
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Pipeline throughput</h2>
          <div className="mt-3 space-y-2 text-sm">
            <div className="flex justify-between"><span className="text-slate-500">Executions (30d)</span><span className="font-semibold text-slate-800">{formatNumber(pipelines.data?.last_30d || 0)}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Rows written (30d)</span><span className="font-semibold text-slate-800">{formatCompact(pipelines.data?.rows_written_30d || 0)}</span></div>
            <div className="flex justify-between"><span className="text-slate-500">Avg duration</span><span className="font-semibold text-slate-800">{formatDuration(pipelines.data?.avg_duration_ms || 0)}</span></div>
          </div>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {Object.entries(pipelines.data?.by_status || {}).map(([key, value]) => (
              <span key={key} className="badge bg-slate-100 text-slate-600">{titleCase(key)}: {value}</span>
            ))}
          </div>
        </div>

        <div className="card p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900"><ShieldAlert className="h-4 w-4 text-brand-500" /> Source health</h2>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {Object.entries(health.data?.by_status || {}).map(([key, value]) => (
              <span key={key} className="badge bg-slate-100 text-slate-600">{titleCase(key)}: {value}</span>
            ))}
          </div>
          <div className="mt-3 max-h-56 space-y-2 overflow-y-auto">
            {(health.data?.results || []).map((source) => (
              <div key={source.id} className="flex items-center justify-between rounded-lg border border-slate-200 p-2 text-xs">
                <div>
                  <p className="font-medium text-slate-700">{source.name}</p>
                  <p className="text-slate-400">{formatDateTime(source.last_tested_at)}</p>
                </div>
                <StatusBadge value={source.status} />
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900"><HardDrive className="h-4 w-4 text-brand-500" /> Largest datasets</h2>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="table-head">
                <tr><th className="px-2 py-2">Dataset</th><th className="px-2 py-2 text-right">Rows</th><th className="px-2 py-2 text-right">Columns</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(storage.data?.top_datasets || []).map((dataset) => (
                  <tr key={dataset.id}>
                    <td className="px-2 py-2 text-slate-700">{dataset.name}</td>
                    <td className="px-2 py-2 text-right text-slate-600">{formatNumber(dataset.row_count)}</td>
                    <td className="px-2 py-2 text-right text-slate-600">{dataset.column_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900"><Activity className="h-4 w-4 text-brand-500" /> Latest activity</h2>
          <div className="mt-3 space-y-2">
            {(activity.data?.latest || []).slice(0, 10).map((event) => (
              <div key={event.id} className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 p-2 text-xs">
                <div className="min-w-0">
                  <p className="truncate font-medium text-slate-700">{event.user} · {titleCase(event.action)}</p>
                  <p className="truncate text-slate-400">{event.path}</p>
                </div>
                <StatusBadge value={String(event.status_code)} tone={event.status_code < 400 ? "green" : "red"} />
              </div>
            ))}
            {(!activity.data || activity.data.latest.length === 0) && <EmptyState title="No activity yet" />}
          </div>
        </div>
      </div>

      <div className="card p-5">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900"><BarChart3 className="h-4 w-4 text-brand-500" /> Quality outcomes by status</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          {Object.entries(stats.quality_by_status).map(([key, value]) => (
            <div key={key} className="rounded-xl border border-slate-200 px-3 py-2">
              <p className="text-xs uppercase tracking-wide text-slate-400">{titleCase(key)}</p>
              <p className="text-lg font-bold text-slate-800">{value}</p>
            </div>
          ))}
          {Object.keys(stats.quality_by_status).length === 0 && <p className="text-sm text-slate-400">No quality runs in the last 30 days.</p>}
        </div>
      </div>
    </div>
  );
}
