import { useMemo, useState } from "react";
import {
  CheckCircle2,
  CloudUpload,
  Database,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  Wifi,
} from "lucide-react";
import { api, errorMessage } from "../api/client";
import { useApi, useDebounced } from "../hooks/useApi";
import type { DataSource, Paged } from "../api/types";
import { PageHeader, StatCard } from "../components/UI";
import { Field, Modal } from "../components/UI";
import { ErrorBox, Loading, EmptyState } from "../components/Feedback";
import { StatusBadge } from "../components/StatusBadge";
import { Pagination } from "../components/Pagination";
import { formatDateTime } from "../utils/format";
import { useAuth } from "../context/AuthContext";

const TYPES = [
  { value: "POSTGRES", label: "PostgreSQL" },
  { value: "MYSQL", label: "MySQL / MariaDB" },
  { value: "CSV", label: "CSV File" },
  { value: "EXCEL", label: "Excel Workbook" },
  { value: "REST_API", label: "REST API" },
  { value: "MANAGED", label: "Managed Storage" },
];

const WRITE_ROLES = ["SUPER_ADMIN", "GOVERNANCE_MANAGER", "DATA_ENGINEER", "DATABASE_ADMIN", "DATA_OWNER"];

type FormState = {
  name: string;
  description: string;
  source_type: string;
  is_active: boolean;
  host: string;
  port: string;
  database_name: string;
  username: string;
  password: string;
  ssl_mode: string;
  default_schema: string;
  api_url: string;
};

const emptyForm: FormState = {
  name: "",
  description: "",
  source_type: "POSTGRES",
  is_active: true,
  host: "",
  port: "5432",
  database_name: "",
  username: "",
  password: "",
  ssl_mode: "prefer",
  default_schema: "public",
  api_url: "",
};

export function SourcesPage() {
  const { user } = useAuth();
  const canWrite = !!user && (user.is_superuser || WRITE_ROLES.includes(user.role_code || ""));
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const [page, setPage] = useState(1);
  const debounced = useDebounced(search);
  const query = `/sources/datasources/?page=${page}&page_size=20&ordering=name${debounced ? `&search=${encodeURIComponent(debounced)}` : ""}${type ? `&source_type=${type}` : ""}`;
  const { data, loading, error, reload } = useApi<Paged<DataSource>>(query, [type]);
  const all = useApi<Paged<DataSource>>("/sources/datasources/?page_size=200");

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<DataSource | null>(null);
  const [form, setForm] = useState<FormState>(emptyForm);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [rowBusy, setRowBusy] = useState<number | null>(null);

  const summary = useMemo(() => {
    const results = all.data?.results || [];
    return {
      total: results.length,
      healthy: results.filter((source) => source.connection?.status === "OK").length,
      failed: results.filter((source) => source.connection?.status === "FAILED").length,
      datasets: results.reduce((sum, source) => sum + (source.dataset_count || 0), 0),
    };
  }, [all.data]);

  const set = (key: keyof FormState, value: string | boolean) => setForm((prev) => ({ ...prev, [key]: value }));

  const openCreate = () => {
    setEditing(null);
    setForm(emptyForm);
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (source: DataSource) => {
    setEditing(source);
    setForm({
      name: source.name,
      description: source.description,
      source_type: source.source_type,
      is_active: source.is_active,
      host: source.connection?.host || "",
      port: source.connection?.port ? String(source.connection.port) : "",
      database_name: source.connection?.database_name || "",
      username: source.connection?.username || "",
      password: "",
      ssl_mode: source.connection?.ssl_mode || "prefer",
      default_schema: source.connection?.default_schema || "",
      api_url: source.connection?.api_url || "",
    });
    setFormError(null);
    setModalOpen(true);
  };

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    const payload: Record<string, unknown> = {
      name: form.name,
      description: form.description,
      source_type: form.source_type,
      is_active: form.is_active,
      connection: {
        host: form.host,
        port: form.port ? Number(form.port) : null,
        database_name: form.database_name,
        username: form.username,
        password: form.password || undefined,
        ssl_mode: form.ssl_mode,
        default_schema: form.default_schema,
        api_url: form.api_url,
      },
    };
    try {
      if (editing) {
        await api.patch(`/sources/datasources/${editing.id}/`, payload);
        setNotice(`Source "${form.name}" updated.`);
      } else {
        await api.post("/sources/datasources/", payload);
        setNotice(`Source "${form.name}" created. Run a connection test next.`);
      }
      setModalOpen(false);
      reload();
      all.reload();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const test = async (source: DataSource) => {
    setRowBusy(source.id);
    setNotice(null);
    try {
      const { data: result } = await api.post(`/sources/datasources/${source.id}/test/`);
      setNotice(`${source.name}: ${result.message || (result.success ? "Connection OK" : "Connection failed")}`);
    } catch (err) {
      setNotice(errorMessage(err));
    } finally {
      setRowBusy(null);
      reload();
      all.reload();
    }
  };

  const discover = async (source: DataSource) => {
    setRowBusy(source.id);
    setNotice(null);
    try {
      const { data: result } = await api.post(`/sources/datasources/${source.id}/discover/`);
      setNotice(
        `${source.name}: discovery complete â€” ${result.discovered ?? result.datasets ?? 0} dataset(s), ${result.new_columns ?? 0} new column(s).`
      );
    } catch (err) {
      setNotice(errorMessage(err));
    } finally {
      setRowBusy(null);
      reload();
      all.reload();
    }
  };

  const upload = async (source: DataSource, file: File) => {
    setRowBusy(source.id);
    setNotice(null);
    const body = new FormData();
    body.append("file", file);
    try {
      await api.post(`/sources/datasources/${source.id}/upload/`, body, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setNotice(`${source.name}: uploaded ${file.name}. Run discovery to catalogue it.`);
    } catch (err) {
      setNotice(errorMessage(err));
    } finally {
      setRowBusy(null);
      reload();
      all.reload();
    }
  };

  const remove = async (source: DataSource) => {
    if (!window.confirm(`Delete data source "${source.name}" and its catalogued datasets?`)) return;
    setRowBusy(source.id);
    try {
      await api.delete(`/sources/datasources/${source.id}/`);
      setNotice(`Source "${source.name}" deleted.`);
      reload();
      all.reload();
    } catch (err) {
      setNotice(errorMessage(err));
    } finally {
      setRowBusy(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Data Sources"
        subtitle="Register real database, file and API connections, test them and discover schemas."
        actions={
          canWrite ? (
            <button className="btn-primary" onClick={openCreate}>
              <Plus className="h-4 w-4" /> New source
            </button>
          ) : undefined
        }
      />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Sources" value={summary.total} icon={<Database className="h-5 w-5" />} />
        <StatCard title="Healthy" value={summary.healthy} icon={<CheckCircle2 className="h-5 w-5" />} accent="emerald" />
        <StatCard title="Failing" value={summary.failed} icon={<Wifi className="h-5 w-5" />} accent="rose" />
        <StatCard title="Catalogued datasets" value={summary.datasets} icon={<Database className="h-5 w-5" />} accent="sky" />
      </div>

      {notice && (
        <div className="mb-4 rounded-xl border border-brand-200 bg-brand-50 p-3 text-sm text-brand-700">
          {notice}{" "}
          <button onClick={() => setNotice(null)} className="ml-2 text-xs font-semibold underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="card">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 p-4">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              className="input pl-9"
              placeholder="Search sourcesâ€¦"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <select
            className="input w-48"
            value={type}
            onChange={(e) => {
              setType(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All types</option>
            {TYPES.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>

        {loading ? (
          <Loading label="Loading sources" />
        ) : error ? (
          <div className="p-4">
            <ErrorBox message={error} onRetry={reload} />
          </div>
        ) : data && data.results.length > 0 ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">Source</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Connection</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Datasets</th>
                    <th className="px-4 py-3">Last tested</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.results.map((source) => (
                    <tr key={source.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-800">{source.name}</p>
                        <p className="max-w-xs truncate text-xs text-slate-400">{source.description || "No description"}</p>
                      </td>
                      <td className="px-4 py-3 text-slate-600">
                        {TYPES.find((option) => option.value === source.source_type)?.label || source.source_type}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500">
                        {source.source_type === "POSTGRES" || source.source_type === "MYSQL" ? (
                          <span>
                            {source.connection?.host}:{source.connection?.port} / {source.connection?.database_name}
                          </span>
                        ) : source.source_type === "REST_API" ? (
                          <span className="break-all">{source.connection?.api_url || "â€”"}</span>
                        ) : source.connection?.file ? (
                          <span className="break-all">{source.connection.file.split("/").pop()}</span>
                        ) : (
                          <span>No file uploaded</span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge value={source.connection?.status || "UNTESTED"} />
                        {source.connection?.last_test_message && (
                          <p className="mt-1 max-w-[200px] truncate text-[11px] text-slate-400" title={source.connection.last_test_message}>
                            {source.connection.last_test_message}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-3 text-slate-600">{source.dataset_count}</td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(source.connection?.last_tested_at)}</td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap justify-end gap-1.5">
                          <button
                            className="btn-secondary px-2 py-1 text-xs"
                            disabled={rowBusy === source.id}
                            onClick={() => test(source)}
                            title="Test connection"
                          >
                            <Wifi className="h-3.5 w-3.5" /> Test
                          </button>
                          <button
                            className="btn-secondary px-2 py-1 text-xs"
                            disabled={rowBusy === source.id}
                            onClick={() => discover(source)}
                            title="Discover schema"
                          >
                            <RefreshCw className={`h-3.5 w-3.5 ${rowBusy === source.id ? "animate-spin" : ""}`} /> Discover
                          </button>
                          {(source.source_type === "CSV" || source.source_type === "EXCEL") && (
                            <label className="btn-secondary cursor-pointer px-2 py-1 text-xs" title="Upload file">
                              <CloudUpload className="h-3.5 w-3.5" /> Upload
                              <input
                                type="file"
                                hidden
                                accept={source.source_type === "CSV" ? ".csv" : ".xlsx,.xls"}
                                onChange={(e) => {
                                  const file = e.target.files?.[0];
                                  if (file) upload(source, file);
                                  e.target.value = "";
                                }}
                              />
                            </label>
                          )}
                          {canWrite && (
                            <>
                              <button className="btn-ghost px-2 py-1 text-xs" onClick={() => openEdit(source)} title="Edit">
                                <Pencil className="h-3.5 w-3.5" />
                              </button>
                              <button className="btn-ghost px-2 py-1 text-xs text-rose-600" onClick={() => remove(source)} title="Delete">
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
            <Pagination count={data.count} page={page} pageSize={data.page_size} onPage={setPage} />
          </>
        ) : (
          <div className="p-6">
            <EmptyState
              title="No data sources yet"
              description="Register a PostgreSQL/MySQL database, upload a CSV or Excel workbook, or point at a REST API."
              action={canWrite ? <button className="btn-primary" onClick={openCreate}>Create your first source</button> : undefined}
            />
          </div>
        )}
      </div>

      <Modal
        open={modalOpen}
        title={editing ? `Edit ${editing.name}` : "New data source"}
        onClose={() => setModalOpen(false)}
        footer={
          <>
            <button className="btn-secondary" onClick={() => setModalOpen(false)} type="button">
              Cancel
            </button>
            <button className="btn-primary" form="source-form" disabled={busy}>
              {busy ? "Savingâ€¦" : editing ? "Save changes" : "Create source"}
            </button>
          </>
        }
      >
        <form id="source-form" onSubmit={save} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Name">
              <input className="input" value={form.name} onChange={(e) => set("name", e.target.value)} required />
            </Field>
            <Field label="Type">
              <select className="input" value={form.source_type} onChange={(e) => set("source_type", e.target.value)}>
                {TYPES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          <Field label="Description">
            <textarea className="input" rows={2} value={form.description} onChange={(e) => set("description", e.target.value)} />
          </Field>

          {(form.source_type === "POSTGRES" || form.source_type === "MYSQL") && (
            <>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Host">
                  <input className="input" value={form.host} onChange={(e) => set("host", e.target.value)} placeholder="127.0.0.1" />
                </Field>
                <Field label="Port">
                  <input
                    className="input"
                    type="number"
                    value={form.port}
                    onChange={(e) => set("port", e.target.value)}
                    placeholder={form.source_type === "POSTGRES" ? "5432" : "3306"}
                  />
                </Field>
                <Field label="Database">
                  <input className="input" value={form.database_name} onChange={(e) => set("database_name", e.target.value)} />
                </Field>
                <Field label="Default schema">
                  <input className="input" value={form.default_schema} onChange={(e) => set("default_schema", e.target.value)} />
                </Field>
                <Field label="Username">
                  <input className="input" value={form.username} onChange={(e) => set("username", e.target.value)} />
                </Field>
                <Field label="Password" hint={editing ? "Leave blank to keep the existing password." : undefined}>
                  <input className="input" type="password" value={form.password} onChange={(e) => set("password", e.target.value)} />
                </Field>
              </div>
              {form.source_type === "POSTGRES" && (
                <Field label="SSL mode">
                  <select className="input" value={form.ssl_mode} onChange={(e) => set("ssl_mode", e.target.value)}>
                    {["disable", "allow", "prefer", "require", "verify-ca", "verify-full"].map((mode) => (
                      <option key={mode} value={mode}>
                        {mode}
                      </option>
                    ))}
                  </select>
                </Field>
              )}
            </>
          )}

          {form.source_type === "REST_API" && (
            <Field label="API URL">
              <input className="input" value={form.api_url} onChange={(e) => set("api_url", e.target.value)} placeholder="https://api.example.com/v1/records" />
            </Field>
          )}

          {(form.source_type === "CSV" || form.source_type === "EXCEL") && (
            <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 p-3 text-sm text-slate-500">
              Create the source first, then use the <strong>Upload</strong> button to attach a {form.source_type === "CSV" ? "CSV" : "Excel"} file.
            </div>
          )}

          <label className="flex items-center gap-2 text-sm text-slate-600">
            <input type="checkbox" checked={form.is_active} onChange={(e) => set("is_active", e.target.checked)} />
            Active
          </label>

          {formError && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{formError}</div>}
        </form>
      </Modal>
    </div>
  );
}
