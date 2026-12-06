import { useState } from "react";
import { AlertTriangle, BellRing, CheckCircle2, RefreshCw, RotateCcw, ShieldCheck } from "lucide-react";
import { api, errorMessage } from "../api/client";
import { useApi } from "../hooks/useApi";
import type { Alert, AlertSummary, Paged } from "../api/types";
import { PageHeader, StatCard, Modal } from "../components/UI";
import { ErrorBox, Loading, EmptyState, SuccessBanner } from "../components/Feedback";
import { StatusBadge } from "../components/StatusBadge";
import { Pagination } from "../components/Pagination";
import { formatDateTime, titleCase } from "../utils/format";

const TYPES = [
  "CONNECTION_FAILURE",
  "QUALITY_FAILURE",
  "QUALITY_WARNING",
  "PIPELINE_FAILURE",
  "STALE_ACCESS_REQUEST",
  "LOW_QUALITY_PROFILE",
];

export function AlertsPage() {
  const [status, setStatus] = useState("OPEN");
  const [severity, setSeverity] = useState("");
  const [type, setType] = useState("");
  const [page, setPage] = useState(1);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [selected, setSelected] = useState<Alert | null>(null);

  const query = `/alerts/?page=${page}&page_size=20&ordering=-created_at${status ? `&status=${status}` : ""}${severity ? `&severity=${severity}` : ""}${type ? `&alert_type=${type}` : ""}`;
  const alerts = useApi<Paged<Alert>>(query, [status, severity, type]);
  const summary = useApi<AlertSummary>("/alerts/summary/");

  const act = async (alert: Alert, action: "acknowledge" | "resolve" | "reopen") => {
    setBusy(alert.id);
    setError(null);
    setNotice(null);
    try {
      await api.post(`/alerts/${alert.id}/${action}/`);
      setNotice(`Alert #${alert.id} ${action === "acknowledge" ? "acknowledged" : action === "resolve" ? "resolved" : "reopened"}.`);
      alerts.reload();
      summary.reload();
      setSelected(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Alerts"
        subtitle="Monitoring checks raise deduplicated alerts for failed connections, quality regressions, pipeline failures and governance SLAs."
        actions={
          <button className="btn-secondary" onClick={() => { alerts.reload(); summary.reload(); }}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </button>
        }
      />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Open / acknowledged" value={summary.data?.open ?? "—"} icon={<BellRing className="h-5 w-5" />} accent="amber" />
        <StatCard title="Critical open" value={summary.data?.by_severity?.CRITICAL ?? 0} icon={<AlertTriangle className="h-5 w-5" />} accent="rose" />
        <StatCard title="Resolved" value={summary.data?.by_status?.RESOLVED ?? 0} icon={<ShieldCheck className="h-5 w-5" />} accent="emerald" />
        <StatCard title="Total recorded" value={Object.values(summary.data?.by_status || {}).reduce((sum, value) => sum + value, 0)} icon={<CheckCircle2 className="h-5 w-5" />} accent="sky" />
      </div>

      {notice && <div className="mb-4"><SuccessBanner message={notice} onClose={() => setNotice(null)} /></div>}
      {error && <div className="mb-4"><ErrorBox message={error} /></div>}

      <div className="card">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 p-4">
          <select className="input w-44" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="">All statuses</option>
            <option value="OPEN">Open</option>
            <option value="ACKNOWLEDGED">Acknowledged</option>
            <option value="RESOLVED">Resolved</option>
          </select>
          <select className="input w-44" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(1); }}>
            <option value="">All severities</option>
            {["LOW", "MEDIUM", "HIGH", "CRITICAL"].map((value) => (
              <option key={value} value={value}>{value}</option>
            ))}
          </select>
          <select className="input w-56" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }}>
            <option value="">All types</option>
            {TYPES.map((value) => (
              <option key={value} value={value}>{titleCase(value)}</option>
            ))}
          </select>
        </div>

        {alerts.loading ? (
          <Loading label="Loading alerts" />
        ) : alerts.error ? (
          <div className="p-4"><ErrorBox message={alerts.error} onRetry={alerts.reload} /></div>
        ) : alerts.data && alerts.data.results.length > 0 ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">Alert</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Severity</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Resource</th>
                    <th className="px-4 py-3">Created</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {alerts.data.results.map((alert) => (
                    <tr key={alert.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <button className="text-left font-medium text-slate-800 hover:text-brand-700" onClick={() => setSelected(alert)}>
                          {alert.title}
                        </button>
                        <p className="max-w-sm truncate text-xs text-slate-400">{alert.message}</p>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">{titleCase(alert.alert_type)}</td>
                      <td className="px-4 py-3"><StatusBadge value={alert.severity} /></td>
                      <td className="px-4 py-3"><StatusBadge value={alert.status} /></td>
                      <td className="px-4 py-3 text-xs text-slate-500">{alert.dataset_name || alert.pipeline_name || alert.source_name || "Platform"}</td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(alert.created_at)}</td>
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-1.5">
                          {alert.status === "OPEN" && (
                            <button className="btn-secondary px-2 py-1 text-xs" disabled={busy === alert.id} onClick={() => act(alert, "acknowledge")}>
                              Acknowledge
                            </button>
                          )}
                          {alert.status !== "RESOLVED" && (
                            <button className="btn-primary px-2 py-1 text-xs" disabled={busy === alert.id} onClick={() => act(alert, "resolve")}>
                              Resolve
                            </button>
                          )}
                          {alert.status === "RESOLVED" && (
                            <button className="btn-ghost px-2 py-1 text-xs" onClick={() => act(alert, "reopen")}>
                              <RotateCcw className="h-3.5 w-3.5" /> Reopen
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination count={alerts.data.count} page={page} pageSize={alerts.data.page_size} onPage={setPage} />
          </>
        ) : (
          <div className="p-6"><EmptyState title="No alerts match" description="Monitoring results are evaluated by the Celery beat schedule." /></div>
        )}
      </div>

      <Modal open={!!selected} title={selected?.title || "Alert"} onClose={() => setSelected(null)}>
        {selected && (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <StatusBadge value={selected.severity} />
              <StatusBadge value={selected.status} />
              <span className="badge bg-slate-100 text-slate-600">{titleCase(selected.alert_type)}</span>
            </div>
            <p className="text-sm leading-relaxed text-slate-600">{selected.message}</p>
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Dataset</dt><dd className="text-slate-700">{selected.dataset_name || "—"}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Pipeline</dt><dd className="text-slate-700">{selected.pipeline_name || "—"}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Source</dt><dd className="text-slate-700">{selected.source_name || "—"}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Created</dt><dd className="text-slate-700">{formatDateTime(selected.created_at)}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Acknowledged</dt><dd className="text-slate-700">{formatDateTime(selected.acknowledged_at)}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Resolved</dt><dd className="text-slate-700">{formatDateTime(selected.resolved_at)}</dd></div>
            </dl>
            {Object.keys(selected.metadata || {}).length > 0 && (
              <pre className="overflow-x-auto rounded-xl bg-slate-900 p-3 text-xs text-slate-200">{JSON.stringify(selected.metadata, null, 2)}</pre>
            )}
            <div className="flex justify-end gap-2">
              {selected.status === "OPEN" && <button className="btn-secondary" onClick={() => act(selected, "acknowledge")}>Acknowledge</button>}
              {selected.status !== "RESOLVED" && <button className="btn-primary" onClick={() => act(selected, "resolve")}>Resolve</button>}
              {selected.status === "RESOLVED" && <button className="btn-secondary" onClick={() => act(selected, "reopen")}>Reopen</button>}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
