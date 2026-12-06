import { AlertTriangle, Database, Download, GitBranch, ShieldAlert } from "lucide-react";
import { useApi } from "../hooks/useApi";
import type { AnalyticsOverview, QualityTrendPoint } from "../api/types";
import { PageHeader, StatCard } from "../components/UI";
import { EmptyState, ErrorBox, Loading } from "../components/Feedback";
import { formatDateTime, formatNumber, titleCase } from "../utils/format";

interface FreshnessReport {
  configured: number;
  stale: number;
  fresh: number;
  unknown: number;
  results: Array<{
    dataset_id: number;
    dataset_name: string;
    freshness_column: string;
    threshold_hours: number;
    last_data_at: string | null;
    freshness_status: string;
    age_hours: number | null;
  }>;
}

interface SchemaChangeRow {
  dataset_id: number;
  dataset_name: string;
  version: number;
  previous_version: number | null;
  created_at: string;
  created_by: string | null;
  added: string[];
  removed: string[];
  type_changed: string[];
}

interface SchemaChangesReport {
  days: number;
  total: number;
  datasets_changed: number;
  results: SchemaChangeRow[];
}

interface PiiReport {
  total_columns: number;
  pii_columns: number;
  datasets_with_pii: number;
  by_sensitivity: Record<string, number>;
}

interface LineageReport {
  nodes: number;
  edges: number;
  by_edge_type: Record<string, number>;
}

function downloadCsv(rows: SchemaChangeRow[]) {
  const header = ["dataset", "version", "previous_version", "created_at", "added", "removed", "type_changed"];
  const lines = rows.map((row) =>
    [
      row.dataset_name,
      row.version,
      row.previous_version ?? "",
      row.created_at,
      row.added.join("|"),
      row.removed.join("|"),
      row.type_changed.join("|"),
    ]
      .map((value) => `"${String(value).replace(/"/g, '""')}"`)
      .join(",")
  );
  const blob = new Blob([[header.join(","), ...lines].join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "schema-changes.csv";
  link.click();
  URL.revokeObjectURL(url);
}

export function ReportsPage() {
  const overview = useApi<AnalyticsOverview>("/analytics/overview/");
  const freshness = useApi<FreshnessReport>("/analytics/freshness/");
  const changes = useApi<SchemaChangesReport>("/analytics/schema-changes/?days=30");
  const pii = useApi<PiiReport>("/analytics/pii/");
  const lineage = useApi<LineageReport>("/analytics/lineage/");
  const trend = useApi<{ results: QualityTrendPoint[] }>("/analytics/quality-trend/?days=30");

  if (overview.loading) return <Loading label="Compiling platform report" />;
  if (overview.error) return <ErrorBox message={overview.error} onRetry={overview.reload} />;
  const stats = overview.data!;
  const recentTrend = (trend.data?.results || []).slice(-7).reverse();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports"
        subtitle="Live governance, quality, freshness and lineage reporting generated from platform data."
        actions={
          <>
            <button className="btn-secondary" onClick={() => window.print()}>
              Print report
            </button>
            <button
              className="btn-primary"
              disabled={!changes.data?.results.length}
              onClick={() => downloadCsv(changes.data?.results || [])}
            >
              <Download className="h-4 w-4" /> Export schema changes
            </button>
          </>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          title="Catalog"
          value={`${formatNumber(stats.datasets)} datasets`}
          hint={`${formatNumber(stats.columns)} columns across ${formatNumber(stats.data_sources)} sources`}
          icon={<Database className="h-5 w-5" />}
        />
        <StatCard
          title="Quality"
          value={`${stats.avg_quality_score.toFixed(1)}%`}
          hint={`${formatNumber(stats.quality_runs_30d)} rule runs in 30 days`}
          icon={<ShieldAlert className="h-5 w-5" />}
          accent="emerald"
        />
        <StatCard
          title="Freshness"
          value={`${formatNumber(freshness.data?.stale ?? 0)} stale`}
          hint={`${formatNumber(freshness.data?.configured ?? 0)} datasets with freshness policies`}
          icon={<AlertTriangle className="h-5 w-5" />}
          accent="amber"
        />
        <StatCard
          title="Lineage"
          value={`${formatNumber(lineage.data?.edges ?? 0)} edges`}
          hint={`${formatNumber(lineage.data?.nodes ?? 0)} nodes tracked`}
          icon={<GitBranch className="h-5 w-5" />}
          accent="sky"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Freshness posture</h2>
          <p className="text-xs text-slate-400">Datasets with a configured timestamp column.</p>
          {freshness.loading ? (
            <Loading label="Checking freshness" />
          ) : freshness.error ? (
            <ErrorBox message={freshness.error} onRetry={freshness.reload} />
          ) : !freshness.data?.results.length ? (
            <EmptyState title="No freshness policies configured" />
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="table">
                <thead>
                  <tr>
                    <th>Dataset</th>
                    <th>Column</th>
                    <th>Age</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {freshness.data.results.map((row) => (
                    <tr key={row.dataset_id}>
                      <td className="font-medium text-slate-800">{row.dataset_name}</td>
                      <td>{row.freshness_column}</td>
                      <td>{row.age_hours === null ? "n/a" : `${row.age_hours.toFixed(1)}h`}</td>
                      <td>{titleCase(row.freshness_status)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Quality trend</h2>
          <p className="text-xs text-slate-400">Latest seven days of profile scoring.</p>
          {!recentTrend.length ? (
            <EmptyState title="No profile data in range" />
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Avg score</th>
                    <th>Completeness</th>
                    <th>Profiles</th>
                  </tr>
                </thead>
                <tbody>
                  {recentTrend.map((row) => (
                    <tr key={row.date}>
                      <td>{row.date}</td>
                      <td>{row.avg_score.toFixed(2)}%</td>
                      <td>{row.avg_completeness.toFixed(2)}%</td>
                      <td>{formatNumber(row.runs)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      <section className="card p-5">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Schema changes</h2>
            <p className="text-xs text-slate-400">
              {formatNumber(changes.data?.total ?? 0)} changes across {formatNumber(changes.data?.datasets_changed ?? 0)} datasets in the last 30 days.
            </p>
          </div>
        </div>
        {changes.loading ? (
          <Loading label="Loading schema history" />
        ) : changes.error ? (
          <ErrorBox message={changes.error} onRetry={changes.reload} />
        ) : !changes.data?.results.length ? (
          <EmptyState title="No schema changes detected" />
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Dataset</th>
                  <th>Version</th>
                  <th>Added</th>
                  <th>Removed</th>
                  <th>Type changes</th>
                  <th>Detected</th>
                </tr>
              </thead>
              <tbody>
                {changes.data.results.slice(0, 30).map((row) => (
                  <tr key={`${row.dataset_id}-${row.version}`}>
                    <td className="font-medium text-slate-800">{row.dataset_name}</td>
                    <td>
                      {row.previous_version ? `v${row.previous_version} → ` : ""}v{row.version}
                    </td>
                    <td>{row.added.join(", ") || "—"}</td>
                    <td>{row.removed.join(", ") || "—"}</td>
                    <td>{row.type_changed.join(", ") || "—"}</td>
                    <td className="whitespace-nowrap">{formatDateTime(row.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Sensitive data</h2>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <div className="rounded-xl bg-rose-50 p-4">
              <p className="text-xs font-semibold uppercase text-rose-600">PII columns</p>
              <p className="mt-1 text-2xl font-bold text-rose-700">{formatNumber(pii.data?.pii_columns ?? 0)}</p>
            </div>
            <div className="rounded-xl bg-slate-50 p-4">
              <p className="text-xs font-semibold uppercase text-slate-500">Total columns</p>
              <p className="mt-1 text-2xl font-bold text-slate-800">{formatNumber(pii.data?.total_columns ?? 0)}</p>
            </div>
            <div className="rounded-xl bg-amber-50 p-4">
              <p className="text-xs font-semibold uppercase text-amber-600">Datasets with PII</p>
              <p className="mt-1 text-2xl font-bold text-amber-700">{formatNumber(pii.data?.datasets_with_pii ?? 0)}</p>
            </div>
          </div>
          <dl className="mt-4 grid grid-cols-2 gap-2 text-sm">
            {Object.entries(pii.data?.by_sensitivity || {}).map(([key, value]) => (
              <div key={key} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2">
                <dt className="text-slate-500">{titleCase(key)}</dt>
                <dd className="font-semibold text-slate-800">{formatNumber(value)}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Lineage footprint</h2>
          <p className="text-xs text-slate-400">Graph coverage by relationship type.</p>
          <div className="mt-4 space-y-3">
            {Object.entries(lineage.data?.by_edge_type || {}).map(([key, value]) => (
              <div key={key}>
                <div className="flex items-center justify-between text-sm">
                  <span className="text-slate-600">{titleCase(key)}</span>
                  <span className="font-semibold text-slate-800">{formatNumber(value)}</span>
                </div>
                <div className="mt-1 h-2 rounded-full bg-slate-100">
                  <div
                    className="h-2 rounded-full bg-brand-500"
                    style={{ width: `${Math.min(100, (value / Math.max(lineage.data?.edges || 1, 1)) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
            {!Object.keys(lineage.data?.by_edge_type || {}).length && <EmptyState title="No lineage edges yet" />}
          </div>
        </section>
      </div>
    </div>
  );
}
