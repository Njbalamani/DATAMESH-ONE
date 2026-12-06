import { useMemo, useState } from "react";
import { Play, Plus, RefreshCw, Trash2, Workflow, Pencil, TerminalSquare } from "lucide-react";
import { api, errorMessage } from "../api/client";
import { useApi } from "../hooks/useApi";
import type { ExecutionLog, Paged, Pipeline, PipelineExecution } from "../api/types";
import { PageHeader, StatCard, Field, Modal } from "../components/UI";
import { ErrorBox, Loading, EmptyState, SuccessBanner } from "../components/Feedback";
import { StatusBadge } from "../components/StatusBadge";
import { DatasetSelect } from "../components/DatasetSelect";
import { formatDateTime, formatDuration, formatNumber, titleCase } from "../utils/format";
import { useAuth } from "../context/AuthContext";

const WRITE_ROLES = ["SUPER_ADMIN", "GOVERNANCE_MANAGER", "DATA_ENGINEER", "DATABASE_ADMIN", "DATA_OWNER"];

const TRANSFORM_TEMPLATE = JSON.stringify(
  [
    { type: "filter", column: "status", op: "in", value: ["completed", "shipped"] },
    { type: "select_columns", columns: ["order_id", "customer_id", "total_amount"] },
    { type: "derive", name: "amount_with_tax", expression: "total_amount * 1.08" },
  ],
  null,
  2
);

export function PipelinesPage() {
  const { user } = useAuth();
  const canWrite = !!user && (user.is_superuser || WRITE_ROLES.includes(user.role_code || ""));
  const pipelines = useApi<Paged<Pipeline>>("/pipelines/pipelines/?page_size=100&ordering=-created_at");
  const executions = useApi<Paged<PipelineExecution>>("/pipelines/pipeline-executions/?page_size=20&ordering=-id");

  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<Pipeline | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [form, setForm] = useState({
    name: "",
    description: "",
    source_dataset: "",
    output_table: "",
    schedule: "",
    transformations: TRANSFORM_TEMPLATE,
    is_active: true,
  });

  const [consolePipeline, setConsolePipeline] = useState<Pipeline | null>(null);
  const [consoleExecutions, setConsoleExecutions] = useState<PipelineExecution[]>([]);
  const [consoleLoading, setConsoleLoading] = useState(false);
  const [logExecution, setLogExecution] = useState<PipelineExecution | null>(null);
  const [logs, setLogs] = useState<ExecutionLog[]>([]);

  const summary = useMemo(() => {
    const rows = pipelines.data?.results || [];
    return {
      total: rows.length,
      active: rows.filter((row) => row.is_active).length,
      scheduled: rows.filter((row) => row.schedule && row.is_active).length,
      failed: executions.data?.results.filter((row) => row.status === "FAILED").length || 0,
    };
  }, [pipelines.data, executions.data]);

  const set = (key: string, value: string | boolean) => setForm((prev) => ({ ...prev, [key]: value }));

  const openCreate = () => {
    setEditing(null);
    setForm({
      name: "",
      description: "",
      source_dataset: "",
      output_table: "",
      schedule: "",
      transformations: TRANSFORM_TEMPLATE,
      is_active: true,
    });
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (pipeline: Pipeline) => {
    setEditing(pipeline);
    setForm({
      name: pipeline.name,
      description: pipeline.description,
      source_dataset: String(pipeline.source_dataset),
      output_table: pipeline.output_table,
      schedule: pipeline.schedule,
      transformations: JSON.stringify(pipeline.transformations, null, 2),
      is_active: pipeline.is_active,
    });
    setFormError(null);
    setModalOpen(true);
  };

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    setFormError(null);
    let steps: unknown;
    try {
      steps = JSON.parse(form.transformations || "[]");
      if (!Array.isArray(steps)) throw new Error("Transformations must be a JSON array.");
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Transformations must be valid JSON.");
      return;
    }
    setBusy("save");
    const payload = {
      name: form.name,
      description: form.description,
      source_dataset: Number(form.source_dataset),
      output_table: form.output_table,
      schedule: form.schedule,
      transformations: steps,
      is_active: form.is_active,
    };
    try {
      if (editing) {
        await api.patch(`/pipelines/pipelines/${editing.id}/`, payload);
        setNotice(`Pipeline "${form.name}" updated.`);
      } else {
        await api.post("/pipelines/pipelines/", payload);
        setNotice(`Pipeline "${form.name}" created.`);
      }
      setModalOpen(false);
      pipelines.reload();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const run = async (pipeline: Pipeline, background = false) => {
    setBusy(`run-${pipeline.id}`);
    setError(null);
    setNotice(null);
    try {
      const { data } = await api.post<PipelineExecution>(`/pipelines/pipelines/${pipeline.id}/run/`, {
        async_run: background,
      });
      setNotice(
        background
          ? `Pipeline "${pipeline.name}" queued (execution #${data.id}). Celery workers will process it.`
          : `Pipeline "${pipeline.name}" ${data.status.toLowerCase()} â€” ${formatNumber(data.rows_written)} rows written in ${formatDuration(data.duration_ms)}.`
      );
      pipelines.reload();
      executions.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  const remove = async (pipeline: Pipeline) => {
    if (!window.confirm(`Delete pipeline "${pipeline.name}"?`)) return;
    try {
      await api.delete(`/pipelines/pipelines/${pipeline.id}/`);
      setNotice(`Pipeline "${pipeline.name}" deleted.`);
      pipelines.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const openConsole = async (pipeline: Pipeline) => {
    setConsolePipeline(pipeline);
    setConsoleLoading(true);
    setLogs([]);
    setLogExecution(null);
    try {
      const { data } = await api.get<PipelineExecution[]>(`/pipelines/pipelines/${pipeline.id}/executions/`);
      setConsoleExecutions(data);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setConsoleLoading(false);
    }
  };

  const loadLogs = async (execution: PipelineExecution) => {
    setLogExecution(execution);
    try {
      const { data } = await api.get<ExecutionLog[]>(`/pipelines/pipeline-executions/${execution.id}/logs/`);
      setLogs(data);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <div>
      <PageHeader
        title="Pipelines"
        subtitle="Declarative transformations executed against live sources, written to managed storage with recorded lineage."
        actions={
          canWrite ? (
            <button className="btn-primary" onClick={openCreate}>
              <Plus className="h-4 w-4" /> New pipeline
            </button>
          ) : undefined
        }
      />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Pipelines" value={summary.total} icon={<Workflow className="h-5 w-5" />} />
        <StatCard title="Active" value={summary.active} accent="emerald" />
        <StatCard title="Scheduled" value={summary.scheduled} accent="sky" />
        <StatCard title="Recent failures" value={summary.failed} accent="rose" />
      </div>

      {notice && <div className="mb-4"><SuccessBanner message={notice} onClose={() => setNotice(null)} /></div>}
      {error && <div className="mb-4"><ErrorBox message={error} /></div>}

      <div className="card mb-5">
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Pipeline definitions</h2>
          <button className="btn-secondary py-1.5 text-xs" onClick={() => { pipelines.reload(); executions.reload(); }}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
        {pipelines.loading ? (
          <Loading label="Loading pipelines" />
        ) : pipelines.error ? (
          <div className="p-4"><ErrorBox message={pipelines.error} onRetry={pipelines.reload} /></div>
        ) : pipelines.data && pipelines.data.results.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3">Pipeline</th>
                  <th className="px-4 py-3">Source â†’ output</th>
                  <th className="px-4 py-3">Schedule</th>
                  <th className="px-4 py-3">Last run</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Next run</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pipelines.data.results.map((pipeline) => (
                  <tr key={pipeline.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-800">{pipeline.name}</p>
                      <p className="max-w-xs truncate text-xs text-slate-400">{pipeline.description || `${pipeline.transformations.length} transformation step(s)`}</p>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {pipeline.source_dataset_name} â†’ <code className="rounded bg-slate-100 px-1">{pipeline.output_table}</code>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {pipeline.schedule ? <code className="rounded bg-slate-100 px-1">{pipeline.schedule}</code> : "Manual"}
                      <p className="mt-0.5">{pipeline.is_active ? "Active" : "Paused"}</p>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(pipeline.last_run_at)}</td>
                    <td className="px-4 py-3">
                      {pipeline.last_execution ? <StatusBadge value={pipeline.last_execution.status} /> : <span className="text-xs text-slate-400">Never run</span>}
                      {pipeline.last_execution?.error_message && (
                        <p className="mt-1 max-w-[200px] truncate text-[11px] text-rose-500" title={pipeline.last_execution.error_message}>
                          {pipeline.last_execution.error_message}
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(pipeline.next_run_at)}</td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap justify-end gap-1.5">
                        <button className="btn-secondary px-2 py-1 text-xs" onClick={() => openConsole(pipeline)}>
                          <TerminalSquare className="h-3.5 w-3.5" /> Runs
                        </button>
                        {canWrite && (
                          <>
                            <button className="btn-primary px-2 py-1 text-xs" onClick={() => run(pipeline)} disabled={busy === `run-${pipeline.id}`}>
                              <Play className="h-3 w-3" /> {busy === `run-${pipeline.id}` ? "Running" : "Run"}
                            </button>
                            <button className="btn-ghost px-2 py-1 text-xs" onClick={() => openEdit(pipeline)} title="Edit">
                              <Pencil className="h-3.5 w-3.5" />
                            </button>
                            <button className="btn-ghost px-2 py-1 text-xs text-rose-600" onClick={() => remove(pipeline)} title="Delete">
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-6">
            <EmptyState
              title="No pipelines"
              description="Create a pipeline to transform a dataset and persist curated output."
              action={canWrite ? <button className="btn-primary" onClick={openCreate}>Create pipeline</button> : undefined}
            />
          </div>
        )}
      </div>

      <div className="card">
        <div className="border-b border-slate-200 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Recent executions</h2>
        </div>
        {executions.loading ? (
          <Loading label="Loading executions" />
        ) : executions.data && executions.data.results.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3">#</th>
                  <th className="px-4 py-3">Pipeline</th>
                  <th className="px-4 py-3">Trigger</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Rows read</th>
                  <th className="px-4 py-3 text-right">Rows written</th>
                  <th className="px-4 py-3">Duration</th>
                  <th className="px-4 py-3">Started</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {executions.data.results.map((execution) => (
                  <tr key={execution.id}>
                    <td className="px-4 py-2.5 text-xs text-slate-400">#{execution.id}</td>
                    <td className="px-4 py-2.5 font-medium text-slate-800">{execution.pipeline_name}</td>
                    <td className="px-4 py-2.5 text-xs text-slate-600">{titleCase(execution.trigger)}</td>
                    <td className="px-4 py-2.5"><StatusBadge value={execution.status} /></td>
                    <td className="px-4 py-2.5 text-right text-slate-600">{formatNumber(execution.rows_read)}</td>
                    <td className="px-4 py-2.5 text-right text-slate-600">{formatNumber(execution.rows_written)}</td>
                    <td className="px-4 py-2.5 text-slate-600">{formatDuration(execution.duration_ms)}</td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">{formatDateTime(execution.started_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-6"><EmptyState title="No executions recorded" /></div>
        )}
      </div>

      <Modal
        open={modalOpen}
        title={editing ? `Edit ${editing.name}` : "New pipeline"}
        onClose={() => setModalOpen(false)}
        width="max-w-3xl"
        footer={
          <>
            <button className="btn-secondary" onClick={() => setModalOpen(false)} type="button">Cancel</button>
            <button className="btn-primary" form="pipeline-form" disabled={busy === "save"}>{busy === "save" ? "Savingâ€¦" : editing ? "Save changes" : "Create pipeline"}</button>
          </>
        }
      >
        <form id="pipeline-form" onSubmit={save} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Name">
              <input className="input" value={form.name} onChange={(e) => set("name", e.target.value)} required />
            </Field>
            <Field label="Source dataset">
              <DatasetSelect value={form.source_dataset} onChange={(value) => set("source_dataset", value)} />
            </Field>
            <Field label="Output table" hint="Written to the managed schema.">
              <input className="input" value={form.output_table} onChange={(e) => set("output_table", e.target.value)} required />
            </Field>
            <Field label="Cron schedule" hint="Leave blank for manual-only execution.">
              <input className="input" value={form.schedule} onChange={(e) => set("schedule", e.target.value)} placeholder="0 2 * * *" />
            </Field>
          </div>
          <Field label="Description">
            <input className="input" value={form.description} onChange={(e) => set("description", e.target.value)} />
          </Field>
          <Field label="Transformations (JSON array)" hint="Supported types: filter, select_columns, drop_columns, rename, derive, fillna.">
            <textarea className="input font-mono text-xs" rows={12} value={form.transformations} onChange={(e) => set("transformations", e.target.value)} />
          </Field>
          <label className="flex items-center gap-2 text-sm text-slate-600">
            <input type="checkbox" checked={form.is_active} onChange={(e) => set("is_active", e.target.checked)} /> Active
          </label>
          {formError && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{formError}</div>}
        </form>
      </Modal>

      <Modal
        open={!!consolePipeline}
        title={consolePipeline ? `Executions Â· ${consolePipeline.name}` : "Executions"}
        onClose={() => setConsolePipeline(null)}
        width="max-w-5xl"
      >
        {consoleLoading ? (
          <Loading label="Loading executions" />
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-2">
              {consoleExecutions.length === 0 && <p className="text-sm text-slate-400">No executions yet.</p>}
              {consoleExecutions.map((execution) => (
                <button
                  key={execution.id}
                  onClick={() => loadLogs(execution)}
                  className={`w-full rounded-xl border p-3 text-left text-sm ${logExecution?.id === execution.id ? "border-brand-300 bg-brand-50" : "border-slate-200 hover:bg-slate-50"}`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-800">#{execution.id} Â· {titleCase(execution.trigger)}</span>
                    <StatusBadge value={execution.status} />
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    {formatDateTime(execution.started_at)} Â· {formatDuration(execution.duration_ms)} Â· {formatNumber(execution.rows_written)} rows
                  </p>
                  {execution.error_message && <p className="mt-1 text-xs text-rose-500">{execution.error_message}</p>}
                </button>
              ))}
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-900 p-3">
              <p className="mb-2 flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
                <TerminalSquare className="h-3.5 w-3.5" /> Execution log
              </p>
              {logExecution ? (
                <div className="max-h-[420px] space-y-1 overflow-y-auto font-mono text-xs">
                  {logs.map((log) => (
                    <p key={log.id} className={log.level === "ERROR" ? "text-rose-400" : log.level === "WARNING" ? "text-amber-300" : "text-slate-300"}>
                      <span className="text-slate-500">[{formatDateTime(log.created_at)}]</span> {log.message}
                    </p>
                  ))}
                  {logs.length === 0 && <p className="text-slate-500">Select an execution to load its log.</p>}
                </div>
              ) : (
                <p className="font-mono text-xs text-slate-500">Select an execution on the left.</p>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
