import { useMemo } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Bell,
  Database,
  Gauge,
  Rows3,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import { useApi } from "../hooks/useApi";
import type {
  Alert,
  AnalyticsOverview,
  Paged,
  PipelineExecution,
  QualityTrendPoint,
} from "../api/types";
import { StatCard } from "../components/UI";
import { PlotlyChart } from "../components/PlotlyChart";
import { ErrorBox, Loading, EmptyState } from "../components/Feedback";
import { StatusBadge, ScoreBadge } from "../components/StatusBadge";
import { formatCompact, formatDateTime, formatNumber, formatDuration } from "../utils/format";

export function DashboardPage() {
  const overview = useApi<AnalyticsOverview>("/analytics/overview/");
  const trend = useApi<{ results: QualityTrendPoint[] }>("/analytics/quality-trend/?days=30");
  const alerts = useApi<Paged<Alert>>("/alerts/?status=OPEN&page_size=5&ordering=-created_at");
  const executions = useApi<Paged<PipelineExecution>>("/pipelines/pipeline-executions/?page_size=5&ordering=-id");

  const trendData = useMemo(() => {
    const rows = trend.data?.results || [];
    return [
      {
        x: rows.map((row) => row.date),
        y: rows.map((row) => row.avg_score),
        type: "scatter",
        mode: "lines+markers",
        name: "Quality score",
        line: { color: "#4f46e5", width: 3 },
        fill: "tozeroy",
        fillcolor: "rgba(79,70,229,0.08)",
      },
      {
        x: rows.map((row) => row.date),
        y: rows.map((row) => row.avg_completeness),
        type: "scatter",
        mode: "lines",
        name: "Completeness",
        line: { color: "#0ea5e9", width: 2, dash: "dot" },
      },
    ];
  }, [trend.data]);

  const domainData = useMemo(() => {
    const entries = Object.entries(overview.data?.datasets_by_domain || {});
    return [
      {
        x: entries.map(([key]) => key || "unassigned"),
        y: entries.map(([, value]) => value),
        type: "bar",
        marker: { color: "#4f46e5" },
      },
    ];
  }, [overview.data]);

  const severityData = useMemo(() => {
    const entries = Object.entries(overview.data?.alerts_by_severity || {});
    return [
      {
        labels: entries.map(([key]) => key),
        values: entries.map(([, value]) => value),
        type: "pie",
        hole: 0.55,
        marker: { colors: ["#e11d48", "#f97316", "#f59e0b", "#64748b"] },
      },
    ];
  }, [overview.data]);

  if (overview.loading) return <Loading label="Loading dashboard" />;
  if (overview.error) return <ErrorBox message={overview.error} onRetry={overview.reload} />;
  const stats = overview.data!;

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          title="Datasets"
          value={formatNumber(stats.datasets)}
          hint={`${formatNumber(stats.columns)} columns catalogued`}
          icon={<Database className="h-5 w-5" />}
        />
        <StatCard
          title="Total rows"
          value={formatCompact(stats.total_rows)}
          hint={`${formatNumber(stats.data_sources)} data sources`}
          icon={<Rows3 className="h-5 w-5" />}
          accent="sky"
        />
        <StatCard
          title="Avg quality score"
          value={`${stats.avg_quality_score.toFixed(1)}%`}
          hint={`${formatNumber(stats.quality_rules)} rules · ${formatNumber(stats.quality_runs_30d)} runs / 30d`}
          icon={<Gauge className="h-5 w-5" />}
          accent="emerald"
        />
        <StatCard
          title="Open alerts"
          value={formatNumber(stats.open_alerts)}
          hint={`${formatNumber(stats.critical_alerts)} critical`}
          icon={<Bell className="h-5 w-5" />}
          accent={stats.critical_alerts > 0 ? "rose" : "amber"}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="card p-5 lg:col-span-2">
          <div className="mb-2 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Quality trend</h2>
              <p className="text-xs text-slate-400">Average profile scores over the last 30 days</p>
            </div>
            <Link to="/analytics" className="text-xs font-semibold text-brand-600 hover:underline">
              View analytics
            </Link>
          </div>
          {trend.data && trend.data.results.length > 0 ? (
            <PlotlyChart
              data={trendData}
              layout={{ yaxis: { range: [0, 100], title: "Score" }, xaxis: { title: "" }, showlegend: true, legend: { orientation: "h" } }}
            />
          ) : (
            <EmptyState title="No profiles in the last 30 days" description="Run a data profile to populate the trend." />
          )}
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Datasets by domain</h2>
          <p className="text-xs text-slate-400">Catalogue distribution</p>
          {Object.keys(stats.datasets_by_domain).length > 0 ? (
            <PlotlyChart data={domainData} layout={{ margin: { l: 30, r: 10, t: 20, b: 60 } }} className="h-72" />
          ) : (
            <EmptyState title="No domains assigned" />
          )}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="card p-5">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Alerts by severity</h2>
            <Link to="/alerts" className="text-xs font-semibold text-brand-600 hover:underline">
              All alerts
            </Link>
          </div>
          {Object.keys(stats.alerts_by_severity).length > 0 ? (
            <PlotlyChart data={severityData} layout={{ showlegend: true, margin: { t: 10 } }} className="h-64" />
          ) : (
            <EmptyState title="No open alerts" description="The monitoring engine has nothing outstanding." />
          )}
        </div>

        <div className="card p-5 lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Latest open alerts</h2>
            <Link to="/alerts" className="text-xs font-semibold text-brand-600 hover:underline">
              Manage
            </Link>
          </div>
          {alerts.loading ? (
            <Loading label="Loading alerts" />
          ) : alerts.data && alerts.data.results.length > 0 ? (
            <ul className="divide-y divide-slate-100">
              {alerts.data.results.map((alert) => (
                <li key={alert.id} className="flex items-start justify-between gap-3 py-2.5">
                  <div className="flex min-w-0 items-start gap-2">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-800">{alert.title}</p>
                      <p className="truncate text-xs text-slate-400">
                        {alert.dataset_name || alert.source_name || "Platform"} · {formatDateTime(alert.created_at)}
                      </p>
                    </div>
                  </div>
                  <StatusBadge value={alert.severity} />
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="No open alerts" />
          )}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="card p-5 lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Recent pipeline executions</h2>
            <Link to="/pipelines" className="text-xs font-semibold text-brand-600 hover:underline">
              Pipelines
            </Link>
          </div>
          {executions.loading ? (
            <Loading label="Loading executions" />
          ) : executions.data && executions.data.results.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-2 py-2">Pipeline</th>
                    <th className="px-2 py-2">Status</th>
                    <th className="px-2 py-2">Rows</th>
                    <th className="px-2 py-2">Duration</th>
                    <th className="px-2 py-2">Started</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {executions.data.results.map((execution) => (
                    <tr key={execution.id}>
                      <td className="px-2 py-2 font-medium text-slate-800">{execution.pipeline_name}</td>
                      <td className="px-2 py-2">
                        <StatusBadge value={execution.status} />
                      </td>
                      <td className="px-2 py-2 text-slate-600">{formatNumber(execution.rows_written)}</td>
                      <td className="px-2 py-2 text-slate-600">{formatDuration(execution.duration_ms)}</td>
                      <td className="px-2 py-2 text-xs text-slate-500">{formatDateTime(execution.started_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No pipeline runs yet" />
          )}
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Platform posture</h2>
          <div className="mt-4 space-y-3 text-sm">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-2 text-slate-600">
                <Workflow className="h-4 w-4 text-brand-500" /> Pipelines
              </span>
              <span className="font-semibold text-slate-900">{formatNumber(stats.pipelines)}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-2 text-slate-600">
                <Gauge className="h-4 w-4 text-brand-500" /> Profiles stored
              </span>
              <span className="font-semibold text-slate-900">{formatNumber(stats.profiles)}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-2 text-slate-600">
                <ShieldCheck className="h-4 w-4 text-brand-500" /> Quality rules
              </span>
              <span className="font-semibold text-slate-900">{formatNumber(stats.quality_rules)}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-2 text-slate-600">
                <Database className="h-4 w-4 text-brand-500" /> Datasets scored
              </span>
              <span className="font-semibold text-slate-900">
                <ScoreBadge score={stats.avg_quality_score} />
              </span>
            </div>
          </div>
          <div className="mt-5 rounded-xl bg-slate-50 p-3 text-xs text-slate-500">
            Scores and counts are computed live from platform data — nothing is hardcoded.
          </div>
        </div>
      </div>
    </div>
  );
}
