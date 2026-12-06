import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  BadgeCheck,
  Database,
  Gauge,
  GitBranch,
  Play,
  Plus,
  Rows3,
  ShieldAlert,
  Tag,
  X,
} from "lucide-react";
import { api, errorMessage } from "../api/client";
import { useApi } from "../hooks/useApi";
import type { DataProfile, Dataset, DatasetColumn, Paged, QualityRule, QualityRun, SchemaVersion } from "../api/types";
import { PageHeader, StatCard, Field } from "../components/UI";
import { ErrorBox, Loading, EmptyState, SuccessBanner } from "../components/Feedback";
import { ScoreBadge, StatusBadge } from "../components/StatusBadge";
import { formatDateTime, formatNumber, titleCase } from "../utils/format";
import { useAuth } from "../context/AuthContext";

const TABS = ["Overview", "Columns", "Preview", "Profile", "Quality", "Schema history"] as const;
type Tab = (typeof TABS)[number];

const WRITE_ROLES = ["SUPER_ADMIN", "GOVERNANCE_MANAGER", "DATA_ENGINEER", "DATABASE_ADMIN", "DATA_OWNER"];

export function DatasetDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const canWrite = !!user && (user.is_superuser || WRITE_ROLES.includes(user.role_code || ""));
  const [tab, setTab] = useState<Tab>("Overview");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [newTag, setNewTag] = useState("");

  const dataset = useApi<Dataset>(id ? `/catalog/datasets/${id}/` : null);
  const columns = useApi<DatasetColumn[]>(id ? `/catalog/datasets/${id}/columns/` : null);
  const preview = useApi<{ columns: string[]; rows: Array<Record<string, unknown>> }>(
    id && tab === "Preview" ? `/catalog/datasets/${id}/preview/?limit=50` : null
  );
  const profile = useApi<DataProfile>(id ? `/profiling/profiles/latest/?dataset=${id}` : null);
  const rules = useApi<Paged<QualityRule>>(id ? `/quality/quality-rules/?dataset=${id}&page_size=100` : null);
  const history = useApi<SchemaVersion[]>(id && tab === "Schema history" ? `/catalog/datasets/${id}/schema_history/` : null);

  const latestProfile = profile.error ? null : profile.data;

  const metrics = useMemo(
    () =>
      latestProfile
        ? [
            { label: "Completeness", value: latestProfile.completeness },
            { label: "Uniqueness", value: latestProfile.uniqueness },
            { label: "Validity", value: latestProfile.validity },
            { label: "Consistency", value: latestProfile.consistency },
            { label: "Freshness", value: latestProfile.freshness },
          ]
        : [],
    [latestProfile]
  );

  const runProfile = async () => {
    setBusy("profile");
    setError(null);
    setNotice(null);
    try {
      const { data } = await api.post<DataProfile>("/profiling/profiles/", { dataset: Number(id), async_run: false });
      setNotice(`Profile completed for ${data.dataset_name}: overall score ${data.quality_score.toFixed(1)}%.`);
      profile.reload();
      dataset.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const runAllRules = async () => {
    setBusy("quality");
    setError(null);
    setNotice(null);
    try {
      const { data } = await api.post<{ count: number; results: QualityRun[] }>("/quality/quality-runs/", {
        dataset: Number(id),
      });
      setNotice(`Executed ${data.count} quality rule(s) for this dataset.`);
      rules.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const runRule = async (rule: QualityRule) => {
    setBusy(`rule-${rule.id}`);
    setError(null);
    try {
      const { data } = await api.post<QualityRun>(`/quality/quality-rules/${rule.id}/run/`);
      setNotice(`Rule "${rule.name}" finished with status ${data.status}.`);
      rules.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const addTag = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!newTag.trim()) return;
    try {
      await api.post(`/catalog/datasets/${id}/tags/`, { tag: newTag.trim() });
      setNewTag("");
      dataset.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const removeTag = async (tag: string) => {
    try {
      await api.delete(`/catalog/datasets/${id}/tags/`, { data: { tag } });
      dataset.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const togglePii = async (column: DatasetColumn) => {
    try {
      await api.patch(`/catalog/dataset-columns/${column.id}/`, { is_pii: !column.is_pii });
      columns.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  if (dataset.loading) return <Loading label="Loading dataset" />;
  if (dataset.error || !dataset.data) return <ErrorBox message={dataset.error || "Dataset not found"} onRetry={dataset.reload} />;
  const item = dataset.data;

  return (
    <div>
      <button className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800" onClick={() => navigate("/catalog")}>
        <ArrowLeft className="h-4 w-4" /> Back to catalog
      </button>
      <PageHeader
        title={item.name}
        subtitle={`${item.data_source_name} Â· ${item.schema_name ? `${item.schema_name}.` : ""}${item.table_name || item.name}`}
        actions={
          <>
            <Link to={`/lineage?dataset=${item.id}`} className="btn-secondary">
              <GitBranch className="h-4 w-4" /> Lineage
            </Link>
            {canWrite && (
              <>
                <button className="btn-secondary" onClick={runAllRules} disabled={busy === "quality"}>
                  <BadgeCheck className="h-4 w-4" /> {busy === "quality" ? "Runningâ€¦" : "Run quality rules"}
                </button>
                <button className="btn-primary" onClick={runProfile} disabled={busy === "profile"}>
                  <Gauge className="h-4 w-4" /> {busy === "profile" ? "Profilingâ€¦" : "Run profile"}
                </button>
              </>
            )}
          </>
        }
      />

      {notice && <div className="mb-4"><SuccessBanner message={notice} onClose={() => setNotice(null)} /></div>}
      {error && <div className="mb-4"><ErrorBox message={error} /></div>}

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Rows" value={formatNumber(item.row_count)} icon={<Rows3 className="h-5 w-5" />} />
        <StatCard title="Columns" value={formatNumber(item.column_count)} icon={<Database className="h-5 w-5" />} accent="sky" />
        <StatCard
          title="Latest quality"
          value={latestProfile ? `${latestProfile.quality_score.toFixed(1)}%` : "â€”"}
          hint={latestProfile ? formatDateTime(latestProfile.profiled_at) : "No profile yet"}
          icon={<Gauge className="h-5 w-5" />}
          accent="emerald"
        />
        <StatCard
          title="Quality rules"
          value={formatNumber(rules.data?.count || 0)}
          hint={`${rules.data?.results.filter((rule) => rule.latest_status === "FAILED").length || 0} currently failing`}
          icon={<ShieldAlert className="h-5 w-5" />}
          accent="amber"
        />
      </div>

      <div className="mb-4 flex flex-wrap gap-1 border-b border-slate-200">
        {TABS.map((value) => (
          <button
            key={value}
            onClick={() => setTab(value)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${
              tab === value ? "border-brand-600 text-brand-700" : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            {value}
          </button>
        ))}
      </div>

      {tab === "Overview" && (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="card p-5 lg:col-span-2">
            <h2 className="text-sm font-semibold text-slate-900">Description</h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">{item.description || "No description has been provided for this dataset."}</p>
            <dl className="mt-5 grid gap-4 sm:grid-cols-2">
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Source</dt>
                <dd className="mt-1 text-sm font-medium text-slate-800">{item.data_source_name}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Domain</dt>
                <dd className="mt-1 text-sm font-medium text-slate-800">{item.domain || "â€”"}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Owner</dt>
                <dd className="mt-1 text-sm font-medium text-slate-800">{item.owner_name || "â€”"}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Last discovered</dt>
                <dd className="mt-1 text-sm font-medium text-slate-800">{formatDateTime(item.last_discovered_at)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Created</dt>
                <dd className="mt-1 text-sm font-medium text-slate-800">{formatDateTime(item.created_at)}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-slate-400">Status</dt>
                <dd className="mt-1">
                  <StatusBadge value={item.is_active ? "ACTIVE" : "INACTIVE"} />
                </dd>
              </div>
            </dl>
          </div>

          <div className="card p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Tag className="h-4 w-4 text-brand-500" /> Tags
            </h2>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {item.tags.length === 0 && <p className="text-sm text-slate-400">No tags yet.</p>}
              {item.tags.map((tag) => (
                <span key={tag} className="badge bg-brand-50 text-brand-700 ring-1 ring-brand-100">
                  {tag}
                  {canWrite && (
                    <button onClick={() => removeTag(tag)} className="text-brand-400 hover:text-brand-700">
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </span>
              ))}
            </div>
            {canWrite && (
              <form onSubmit={addTag} className="mt-4 flex gap-2">
                <input className="input" placeholder="Add tag" value={newTag} onChange={(e) => setNewTag(e.target.value)} />
                <button className="btn-secondary" type="submit">
                  <Plus className="h-4 w-4" />
                </button>
              </form>
            )}
            {latestProfile && (
              <div className="mt-5 border-t border-slate-100 pt-4">
                <p className="text-xs uppercase tracking-wide text-slate-400">Profile summary</p>
                <div className="mt-3 space-y-2">
                  {metrics.map((metric) => (
                    <div key={metric.label}>
                      <div className="flex items-center justify-between text-xs text-slate-500">
                        <span>{metric.label}</span>
                        <span className="font-semibold text-slate-700">{metric.value.toFixed(1)}%</span>
                      </div>
                      <div className="mt-1 h-1.5 rounded-full bg-slate-100">
                        <div
                          className={`h-1.5 rounded-full ${metric.value >= 95 ? "bg-emerald-500" : metric.value >= 80 ? "bg-amber-500" : "bg-rose-500"}`}
                          style={{ width: `${Math.min(metric.value, 100)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "Columns" && (
        <div className="card">
          {columns.loading ? (
            <Loading label="Loading columns" />
          ) : columns.data && columns.data.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">#</th>
                    <th className="px-4 py-3">Column</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Nullable</th>
                    <th className="px-4 py-3">Key</th>
                    <th className="px-4 py-3">Sensitivity</th>
                    <th className="px-4 py-3">PII</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {columns.data.map((column) => (
                    <tr key={column.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 text-xs text-slate-400">{column.ordinal_position}</td>
                      <td className="px-4 py-2.5 font-medium text-slate-800">{column.name}</td>
                      <td className="px-4 py-2.5 text-slate-600">{column.data_type}</td>
                      <td className="px-4 py-2.5 text-slate-600">{column.nullable ? "Yes" : "No"}</td>
                      <td className="px-4 py-2.5">
                        <div className="flex gap-1">
                          {column.is_primary_key && <span className="badge bg-violet-50 text-violet-700">PK</span>}
                          {column.is_foreign_key && <span className="badge bg-sky-50 text-sky-700">FK</span>}
                          {!column.is_primary_key && !column.is_foreign_key && <span className="text-xs text-slate-400">â€”</span>}
                        </div>
                      </td>
                      <td className="px-4 py-2.5">
                        <StatusBadge value={column.sensitivity} />
                      </td>
                      <td className="px-4 py-2.5">
                        <button
                          onClick={() => canWrite && togglePii(column)}
                          disabled={!canWrite}
                          className={`badge ${column.is_pii ? "bg-rose-50 text-rose-700" : "bg-slate-100 text-slate-500"}`}
                          title={canWrite ? "Toggle PII flag" : undefined}
                        >
                          {column.is_pii ? "PII" : "Not PII"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6"><EmptyState title="No columns recorded" description="Run discovery on the source." /></div>
          )}
        </div>
      )}

      {tab === "Preview" && (
        <div className="card">
          {preview.loading ? (
            <Loading label="Reading live rows" />
          ) : preview.error ? (
            <div className="p-4"><ErrorBox message={preview.error} onRetry={preview.reload} /></div>
          ) : preview.data && preview.data.rows.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="table-head">
                  <tr>
                    {preview.data.columns.map((column) => (
                      <th key={column} className="whitespace-nowrap px-3 py-2">{column}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {preview.data.rows.map((row, index) => (
                    <tr key={index} className="hover:bg-slate-50">
                      {preview.data!.columns.map((column) => (
                        <td key={column} className="whitespace-nowrap px-3 py-2 text-slate-600">
                          {row[column] === null || row[column] === undefined ? <span className="text-slate-300">NULL</span> : String(row[column])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6"><EmptyState title="No rows to preview" /></div>
          )}
        </div>
      )}

      {tab === "Profile" && (
        <div className="space-y-4">
          {profile.loading ? (
            <Loading label="Loading latest profile" />
          ) : !latestProfile ? (
            <EmptyState
              title="No profile yet"
              description="Run a profile to compute completeness, uniqueness, validity and quality scores."
              action={canWrite ? <button className="btn-primary" onClick={runProfile} disabled={busy === "profile"}>Run profile</button> : undefined}
            />
          ) : (
            <>
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
                <StatCard title="Quality score" value={`${latestProfile.quality_score.toFixed(1)}%`} accent="emerald" hint={formatDateTime(latestProfile.profiled_at)} />
                {metrics.map((metric) => (
                  <StatCard key={metric.label} title={metric.label} value={`${metric.value.toFixed(1)}%`} />
                ))}
              </div>
              <div className="card">
                <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
                  <h2 className="text-sm font-semibold text-slate-900">Column profiles</h2>
                  <button className="btn-secondary py-1.5 text-xs" onClick={() => profile.reload()}>Refresh</button>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="table-head">
                      <tr>
                        <th className="px-4 py-3">Column</th>
                        <th className="px-4 py-3">Detected type</th>
                        <th className="px-4 py-3 text-right">Nulls</th>
                        <th className="px-4 py-3 text-right">Distinct</th>
                        <th className="px-4 py-3 text-right">Min</th>
                        <th className="px-4 py-3 text-right">Max</th>
                        <th className="px-4 py-3">Pattern</th>
                        <th className="px-4 py-3">PII</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {(latestProfile.column_profiles || []).map((column) => (
                        <tr key={column.id} className="hover:bg-slate-50">
                          <td className="px-4 py-2.5 font-medium text-slate-800">{column.column_name}</td>
                          <td className="px-4 py-2.5 text-slate-600">{titleCase(column.detected_type)}</td>
                          <td className="px-4 py-2.5 text-right text-slate-600">{column.null_percentage.toFixed(1)}%</td>
                          <td className="px-4 py-2.5 text-right text-slate-600">{column.distinct_count ?? "â€”"}</td>
                          <td className="px-4 py-2.5 text-right text-slate-600">{column.min_value || "â€”"}</td>
                          <td className="px-4 py-2.5 text-right text-slate-600">{column.max_value || "â€”"}</td>
                          <td className="px-4 py-2.5 text-xs text-slate-500">{column.pattern || "â€”"}</td>
                          <td className="px-4 py-2.5">
                            <span className={`badge ${column.is_pii ? "bg-rose-50 text-rose-700" : "bg-slate-100 text-slate-500"}`}>
                              {column.is_pii ? "PII" : "â€”"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {tab === "Quality" && (
        <div className="card">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-900">Quality rules</h2>
            {canWrite && (
              <button className="btn-secondary py-1.5 text-xs" onClick={runAllRules} disabled={busy === "quality"}>
                <Play className="h-3.5 w-3.5" /> Run all
              </button>
            )}
          </div>
          {rules.loading ? (
            <Loading label="Loading rules" />
          ) : rules.data && rules.data.results.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">Rule</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Column</th>
                    <th className="px-4 py-3">Severity</th>
                    <th className="px-4 py-3">Latest</th>
                    <th className="px-4 py-3">Score</th>
                    <th className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rules.data.results.map((rule) => (
                    <tr key={rule.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5">
                        <p className="font-medium text-slate-800">{rule.name}</p>
                        <p className="text-xs text-slate-400">{rule.description || titleCase(rule.rule_type)}</p>
                      </td>
                      <td className="px-4 py-2.5 text-slate-600">{titleCase(rule.rule_type)}</td>
                      <td className="px-4 py-2.5 text-slate-600">{rule.column_name || "â€”"}</td>
                      <td className="px-4 py-2.5"><StatusBadge value={rule.severity} /></td>
                      <td className="px-4 py-2.5">{rule.latest_status ? <StatusBadge value={rule.latest_status} /> : <span className="text-xs text-slate-400">Not run</span>}</td>
                      <td className="px-4 py-2.5"><ScoreBadge score={rule.latest_score} /></td>
                      <td className="px-4 py-2.5 text-right">
                        {canWrite && (
                          <button className="btn-secondary px-2 py-1 text-xs" onClick={() => runRule(rule)} disabled={busy === `rule-${rule.id}`}>
                            <Play className="h-3 w-3" /> Run
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6">
              <EmptyState title="No quality rules" description="Create rules from the Data Quality screen." action={<Link to="/quality" className="btn-secondary">Go to quality</Link>} />
            </div>
          )}
        </div>
      )}

      {tab === "Schema history" && (
        <div className="card p-5">
          {history.loading ? (
            <Loading label="Loading schema versions" />
          ) : history.data && history.data.length > 0 ? (
            <ol className="space-y-4">
              {history.data.map((version) => (
                <li key={version.id} className="rounded-xl border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-slate-800">Version {version.version}</p>
                    <p className="text-xs text-slate-400">
                      {formatDateTime(version.created_at)} Â· {version.created_by_name || "system"}
                    </p>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">Checksum {version.checksum.slice(0, 16)}â€¦</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {(version.columns_snapshot as Array<Record<string, unknown>>).map((column, index) => (
                      <span key={index} className="badge bg-slate-100 text-slate-600">
                        {String(column.name)} Â· {String(column.data_type)}
                      </span>
                    ))}
                  </div>
                </li>
              ))}
            </ol>
          ) : (
            <EmptyState title="No schema versions" description="Schema versions are recorded by discovery." />
          )}
        </div>
      )}
    </div>
  );
}
