import { useState } from "react";
import { Download, FileText, RefreshCw, Search } from "lucide-react";
import { api, errorMessage } from "../api/client";
import { useApi, useDebounced } from "../hooks/useApi";
import type { AuditLog, Paged } from "../api/types";
import { PageHeader, StatCard, Modal } from "../components/UI";
import { ErrorBox, Loading, EmptyState, SuccessBanner } from "../components/Feedback";
import { StatusBadge } from "../components/StatusBadge";
import { Pagination } from "../components/Pagination";
import { formatDateTime, titleCase } from "../utils/format";

export function AuditPage() {
  const [search, setSearch] = useState("");
  const [action, setAction] = useState("");
  const [resource, setResource] = useState("");
  const [statusCode, setStatusCode] = useState("");
  const [page, setPage] = useState(1);
  const debounced = useDebounced(search);
  const query = `/audit/audit-logs/?page=${page}&page_size=25&ordering=-created_at${debounced ? `&search=${encodeURIComponent(debounced)}` : ""}${action ? `&action=${action}` : ""}${resource ? `&resource_type=${resource}` : ""}${statusCode ? `&status_code=${statusCode}` : ""}`;
  const { data, loading, error, reload } = useApi<Paged<AuditLog>>(query, [action, resource, statusCode]);
  const all = useApi<Paged<AuditLog>>("/audit/audit-logs/?page_size=200&ordering=-created_at");
  const [selected, setSelected] = useState<AuditLog | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  const results = all.data?.results || [];
  const successes = results.filter((log) => log.status_code >= 200 && log.status_code < 300).length;
  const failures = results.filter((log) => log.status_code >= 400).length;
  const resources = Array.from(new Set(results.map((log) => log.resource_type).filter(Boolean))).sort();
  const actions = Array.from(new Set(results.map((log) => log.action).filter(Boolean))).sort();

  const exportCsv = async () => {
    setExporting(true);
    setNotice(null);
    try {
      const response = await api.get("/audit/audit-logs/export/", { responseType: "blob" });
      const url = URL.createObjectURL(response.data as Blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "audit_log.csv";
      link.click();
      URL.revokeObjectURL(url);
      setNotice("Audit log exported to CSV.");
    } catch (err) {
      setNotice(errorMessage(err));
    } finally {
      setExporting(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Audit Trail"
        subtitle="Every authenticated API mutation is captured with user, method, path, status and sanitized payload."
        actions={
          <>
            <button className="btn-secondary" onClick={() => { reload(); all.reload(); }}>
              <RefreshCw className="h-4 w-4" /> Refresh
            </button>
            <button className="btn-primary" onClick={exportCsv} disabled={exporting}>
              <Download className="h-4 w-4" /> {exporting ? "Exporting…" : "Export CSV"}
            </button>
          </>
        }
      />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Recorded events" value={all.data?.count || 0} icon={<FileText className="h-5 w-5" />} />
        <StatCard title="Successful" value={successes} accent="emerald" />
        <StatCard title="Failures (4xx/5xx)" value={failures} accent="rose" />
        <StatCard title="Distinct resources" value={resources.length} accent="sky" />
      </div>

      {notice && <div className="mb-4"><SuccessBanner message={notice} onClose={() => setNotice(null)} /></div>}

      <div className="card">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 p-4">
          <div className="relative min-w-[220px] flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              className="input pl-9"
              placeholder="Search path, resource, user…"
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            />
          </div>
          <select className="input w-44" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }}>
            <option value="">All actions</option>
            {actions.map((value) => (<option key={value} value={value}>{titleCase(value)}</option>))}
          </select>
          <select className="input w-48" value={resource} onChange={(e) => { setResource(e.target.value); setPage(1); }}>
            <option value="">All resources</option>
            {resources.map((value) => (<option key={value} value={value}>{titleCase(value)}</option>))}
          </select>
          <select className="input w-40" value={statusCode} onChange={(e) => { setStatusCode(e.target.value); setPage(1); }}>
            <option value="">Any status</option>
            {[200, 201, 202, 204, 400, 401, 403, 404, 500].map((value) => (<option key={value} value={value}>{value}</option>))}
          </select>
        </div>

        {loading ? (
          <Loading label="Loading audit log" />
        ) : error ? (
          <div className="p-4"><ErrorBox message={error} onRetry={reload} /></div>
        ) : data && data.results.length > 0 ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">Time</th>
                    <th className="px-4 py-3">User</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Resource</th>
                    <th className="px-4 py-3">Method</th>
                    <th className="px-4 py-3">Path</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Detail</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.results.map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 text-xs text-slate-500">{formatDateTime(log.created_at)}</td>
                      <td className="px-4 py-2.5 text-slate-700">{log.user_name || "anonymous"}</td>
                      <td className="px-4 py-2.5"><StatusBadge value={log.action} tone="slate" /></td>
                      <td className="px-4 py-2.5 text-slate-600">
                        {log.resource_type || "—"}
                        {log.resource_id ? <span className="text-slate-400"> #{log.resource_id}</span> : null}
                      </td>
                      <td className="px-4 py-2.5"><code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">{log.method}</code></td>
                      <td className="px-4 py-2.5 max-w-[260px] truncate text-xs text-slate-500" title={log.path}>{log.path}</td>
                      <td className="px-4 py-2.5">
                        <StatusBadge value={String(log.status_code)} tone={log.status_code < 400 ? "green" : "red"} />
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <button className="btn-secondary px-2 py-1 text-xs" onClick={() => setSelected(log)}>View</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination count={data.count} page={page} pageSize={data.page_size} onPage={setPage} />
          </>
        ) : (
          <div className="p-6"><EmptyState title="No audit events" description="Audit events are recorded automatically as users interact with the API." /></div>
        )}
      </div>

      <Modal open={!!selected} title={selected ? `Audit event #${selected.id}` : "Audit event"} onClose={() => setSelected(null)} width="max-w-3xl">
        {selected && (
          <div className="space-y-4 text-sm">
            <dl className="grid gap-3 sm:grid-cols-2">
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">User</dt><dd className="text-slate-700">{selected.user_name || "anonymous"}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Organization</dt><dd className="text-slate-700">{selected.organization_name || "—"}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Action</dt><dd className="text-slate-700">{titleCase(selected.action)}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Resource</dt><dd className="text-slate-700">{selected.resource_type || "—"} {selected.resource_id}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Method</dt><dd className="text-slate-700">{selected.method}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Status</dt><dd className="text-slate-700">{selected.status_code}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">IP address</dt><dd className="text-slate-700">{selected.ip_address || "—"}</dd></div>
              <div><dt className="text-xs uppercase tracking-wide text-slate-400">Timestamp</dt><dd className="text-slate-700">{formatDateTime(selected.created_at)}</dd></div>
            </dl>
            <div>
              <p className="text-xs uppercase tracking-wide text-slate-400">Path</p>
              <code className="mt-1 block break-all rounded-lg bg-slate-100 px-2 py-1.5 text-xs">{selected.path}</code>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-slate-400">User agent</p>
              <p className="mt-1 break-all text-xs text-slate-500">{selected.user_agent || "—"}</p>
            </div>
            {selected.request_body && (
              <div>
                <p className="text-xs uppercase tracking-wide text-slate-400">Sanitized request body</p>
                <pre className="mt-1 max-h-64 overflow-auto rounded-xl bg-slate-900 p-3 text-xs text-slate-200">{selected.request_body}</pre>
              </div>
            )}
            {Object.keys(selected.metadata || {}).length > 0 && (
              <div>
                <p className="text-xs uppercase tracking-wide text-slate-400">Metadata</p>
                <pre className="mt-1 overflow-auto rounded-xl bg-slate-100 p-3 text-xs text-slate-600">{JSON.stringify(selected.metadata, null, 2)}</pre>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
