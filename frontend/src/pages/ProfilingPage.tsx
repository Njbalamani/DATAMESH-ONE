import { useState } from "react";
import { Gauge, Play, RefreshCw, Search } from "lucide-react";
import { api, errorMessage } from "../api/client";
import { useApi } from "../hooks/useApi";
import type { DataProfile, Paged } from "../api/types";
import { PageHeader, StatCard, Field, Modal } from "../components/UI";
import { ErrorBox, Loading, EmptyState, SuccessBanner } from "../components/Feedback";
import { ScoreBadge, StatusBadge } from "../components/StatusBadge";
import { Pagination } from "../components/Pagination";
import { DatasetSelect } from "../components/DatasetSelect";
import { formatDateTime, formatDuration, formatNumber, titleCase } from "../utils/format";
import { useAuth } from "../context/AuthContext";

const WRITE_ROLES = ["SUPER_ADMIN", "GOVERNANCE_MANAGER", "DATA_ENGINEER", "DATABASE_ADMIN", "DATA_OWNER"];

export function ProfilingPage() {
  const { user } = useAuth();
  const canWrite = !!user && (user.is_superuser || WRITE_ROLES.includes(user.role_code || ""));
  const [dataset, setDataset] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const query = `/profiling/profiles/?page=${page}&page_size=20&ordering=-profiled_at${dataset ? `&dataset=${dataset}` : ""}${status ? `&status=${status}` : ""}`;
  const { data, loading, error, reload } = useApi<Paged<DataProfile>>(query, [dataset, status]);
  const all = useApi<Paged<DataProfile>>("/profiling/profiles/?page_size=200&ordering=-profiled_at");

  const [runDataset, setRunDataset] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [selected, setSelected] = useState<DataProfile | null>(null);

  const summary = all.data?.results || [];
  const avgScore = summary.length ? summary.reduce((sum, item) => sum + item.quality_score, 0) / summary.length : 0;
  const success = summary.filter((item) => item.status === "SUCCESS").length;
  const failed = summary.filter((item) => item.status === "FAILED").length;

  const runProfile = async () => {
    if (!runDataset) {
      setActionError("Choose a dataset to profile.");
      return;
    }
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const { data: profile } = await api.post<DataProfile>("/profiling/profiles/", {
        dataset: Number(runDataset),
        async_run: false,
      });
      setNotice(
        `Profile created for ${profile.dataset_name}: score ${profile.quality_score.toFixed(1)}%, ${formatNumber(profile.row_count)} rows in ${formatDuration(profile.duration_ms)}.`
      );
      reload();
      all.reload();
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const rerun = async (profile: DataProfile) => {
    setBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      const { data: fresh } = await api.post<DataProfile>(`/profiling/profiles/${profile.id}/rerun/`);
      setNotice(`Re-profiled ${fresh.dataset_name}: ${fresh.quality_score.toFixed(1)}%.`);
      reload();
      all.reload();
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Data Profiling"
        subtitle="Streaming statistical profiles computed from live data: completeness, uniqueness, validity, consistency and PII detection."
      />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Profiles" value={formatNumber(all.data?.count || 0)} icon={<Gauge className="h-5 w-5" />} />
        <StatCard title="Avg score" value={`${avgScore.toFixed(1)}%`} accent="emerald" />
        <StatCard title="Successful" value={formatNumber(success)} accent="sky" />
        <StatCard title="Failed" value={formatNumber(failed)} accent="rose" />
      </div>

      {notice && <div className="mb-4"><SuccessBanner message={notice} onClose={() => setNotice(null)} /></div>}
      {actionError && <div className="mb-4"><ErrorBox message={actionError} /></div>}

      {canWrite && (
        <div className="card mb-5 p-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[260px] flex-1">
              <span className="label">Profile a dataset</span>
              <DatasetSelect value={runDataset} onChange={setRunDataset} />
            </div>
            <button className="btn-primary" onClick={runProfile} disabled={busy}>
              <Play className="h-4 w-4" /> {busy ? "Profilingâ€¦" : "Run profile"}
            </button>
            <p className="text-xs text-slate-400">Runs synchronously against the live source using chunked reads.</p>
          </div>
        </div>
      )}

      <div className="card">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 p-4">
          <div className="min-w-[260px] flex-1">
            <DatasetSelect value={dataset} onChange={(value) => { setDataset(value); setPage(1); }} placeholder="All datasets" />
          </div>
          <select className="input w-44" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="">All statuses</option>
            <option value="SUCCESS">Success</option>
            <option value="RUNNING">Running</option>
            <option value="FAILED">Failed</option>
          </select>
          <button className="btn-secondary" onClick={() => { reload(); all.reload(); }}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </button>
        </div>

        {loading ? (
          <Loading label="Loading profiles" />
        ) : error ? (
          <div className="p-4"><ErrorBox message={error} onRetry={reload} /></div>
        ) : data && data.results.length > 0 ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">Dataset</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Score</th>
                    <th className="px-4 py-3 text-right">Completeness</th>
                    <th className="px-4 py-3 text-right">Uniqueness</th>
                    <th className="px-4 py-3 text-right">Validity</th>
                    <th className="px-4 py-3 text-right">Rows</th>
                    <th className="px-4 py-3">Profiled</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.results.map((profile) => (
                    <tr key={profile.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3 font-medium text-slate-800">{profile.dataset_name}</td>
                      <td className="px-4 py-3"><StatusBadge value={profile.status} /></td>
                      <td className="px-4 py-3"><ScoreBadge score={profile.quality_score} /></td>
                      <td className="px-4 py-3 text-right text-slate-600">{profile.completeness.toFixed(1)}%</td>
                      <td className="px-4 py-3 text-right text-slate-600">{profile.uniqueness.toFixed(1)}%</td>
                      <td className="px-4 py-3 text-right text-slate-600">{profile.validity.toFixed(1)}%</td>
                      <td className="px-4 py-3 text-right text-slate-600">{formatNumber(profile.row_count)}</td>
                      <td className="px-4 py-3 text-xs text-slate-500">
                        {formatDateTime(profile.profiled_at)}
                        <p>{profile.profiled_by_name || "system"}</p>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-1.5">
                          <button className="btn-secondary px-2 py-1 text-xs" onClick={() => setSelected(profile)}>View</button>
                          {canWrite && (
                            <button className="btn-ghost px-2 py-1 text-xs" onClick={() => rerun(profile)} disabled={busy}>
                              <RefreshCw className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination count={data.count} page={page} pageSize={data.page_size} onPage={setPage} />
          </>
        ) : (
          <div className="p-6">
            <EmptyState
              title="No profiles"
              description="Run a profile to analyse data quality and detect PII columns."
              action={canWrite ? <button className="btn-primary" onClick={runProfile} disabled={!runDataset || busy}>Run profile</button> : undefined}
            />
          </div>
        )}
      </div>

      <Modal open={!!selected} title={selected ? `Profile Â· ${selected.dataset_name}` : "Profile"} onClose={() => setSelected(null)} width="max-w-5xl">
        {selected && (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {[
                ["Score", `${selected.quality_score.toFixed(1)}%`],
                ["Rows", formatNumber(selected.row_count)],
                ["Columns", formatNumber(selected.column_count)],
                ["Null cells", formatNumber(selected.null_cells)],
                ["Duplicate rows", formatNumber(selected.duplicate_rows)],
                ["Duration", formatDuration(selected.duration_ms)],
              ].map(([label, value]) => (
                <div key={label} className="rounded-xl bg-slate-50 p-3">
                  <p className="text-[11px] uppercase tracking-wide text-slate-400">{label}</p>
                  <p className="mt-1 text-sm font-semibold text-slate-800">{value}</p>
                </div>
              ))}
            </div>
            <div className="overflow-x-auto rounded-xl border border-slate-200">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-3 py-2">Column</th>
                    <th className="px-3 py-2">Type</th>
                    <th className="px-3 py-2 text-right">Nulls</th>
                    <th className="px-3 py-2 text-right">Distinct</th>
                    <th className="px-3 py-2 text-right">Min</th>
                    <th className="px-3 py-2 text-right">Max</th>
                    <th className="px-3 py-2">PII</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(selected.column_profiles || []).map((column) => (
                    <tr key={column.id}>
                      <td className="px-3 py-2 font-medium text-slate-800">{column.column_name}</td>
                      <td className="px-3 py-2 text-slate-600">{titleCase(column.detected_type)}</td>
                      <td className="px-3 py-2 text-right text-slate-600">{column.null_percentage.toFixed(1)}%</td>
                      <td className="px-3 py-2 text-right text-slate-600">{column.distinct_count ?? "â€”"}</td>
                      <td className="px-3 py-2 text-right text-slate-600">{column.min_value || "â€”"}</td>
                      <td className="px-3 py-2 text-right text-slate-600">{column.max_value || "â€”"}</td>
                      <td className="px-3 py-2">{column.is_pii ? <span className="badge bg-rose-50 text-rose-700">PII</span> : "â€”"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
