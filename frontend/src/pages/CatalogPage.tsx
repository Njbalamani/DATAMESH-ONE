import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Database, FolderTree, Plus, Search, Tag, Rows3 } from "lucide-react";
import { api, errorMessage } from "../api/client";
import { useApi, useDebounced } from "../hooks/useApi";
import type { DataSource, Dataset, Paged } from "../api/types";
import { PageHeader, StatCard, Field, Modal } from "../components/UI";
import { ErrorBox, Loading, EmptyState, SuccessBanner } from "../components/Feedback";
import { ScoreBadge } from "../components/StatusBadge";
import { Pagination } from "../components/Pagination";
import { formatCompact, formatDate, formatNumber } from "../utils/format";
import { useAuth } from "../context/AuthContext";

const WRITE_ROLES = ["SUPER_ADMIN", "GOVERNANCE_MANAGER", "DATA_ENGINEER", "DATABASE_ADMIN", "DATA_OWNER"];

export function CatalogPage() {
  const { user } = useAuth();
  const canWrite = !!user && (user.is_superuser || WRITE_ROLES.includes(user.role_code || ""));
  const [search, setSearch] = useState("");
  const [domain, setDomain] = useState("");
  const [source, setSource] = useState("");
  const [page, setPage] = useState(1);
  const debounced = useDebounced(search);
  const query = `/catalog/datasets/?page=${page}&page_size=20&ordering=name${debounced ? `&search=${encodeURIComponent(debounced)}` : ""}${domain ? `&domain=${encodeURIComponent(domain)}` : ""}${source ? `&data_source=${source}` : ""}`;
  const { data, loading, error, reload } = useApi<Paged<Dataset>>(query, [domain, source]);
  const all = useApi<Paged<Dataset>>("/catalog/datasets/?page_size=200&ordering=name");
  const sources = useApi<Paged<DataSource>>("/sources/datasources/?page_size=200&ordering=name");

  const [modalOpen, setModalOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [form, setForm] = useState({
    name: "",
    data_source: "",
    schema_name: "",
    table_name: "",
    domain: "",
    description: "",
  });

  const domains = useMemo(() => {
    const set = new Set<string>();
    (all.data?.results || []).forEach((dataset) => dataset.domain && set.add(dataset.domain));
    return Array.from(set).sort();
  }, [all.data]);

  const summary = useMemo(() => {
    const results = all.data?.results || [];
    return {
      datasets: all.data?.count || 0,
      rows: results.reduce((sum, dataset) => sum + (dataset.row_count || 0), 0),
      columns: results.reduce((sum, dataset) => sum + (dataset.column_count || 0), 0),
      scored: results.filter((dataset) => dataset.profile_score !== null).length,
    };
  }, [all.data]);

  const set = (key: string, value: string) => setForm((prev) => ({ ...prev, [key]: value }));

  const create = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    try {
      const { data: created } = await api.post<Dataset>("/catalog/datasets/", {
        ...form,
        data_source: Number(form.data_source),
        owner: user?.id,
      });
      setNotice(`Dataset "${created.name}" registered.`);
      setModalOpen(false);
      setForm({ name: "", data_source: "", schema_name: "", table_name: "", domain: "", description: "" });
      reload();
      all.reload();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Data Catalog"
        subtitle="Every discovered and curated dataset, with columns, tags, scores and lineage."
        actions={
          canWrite ? (
            <button className="btn-primary" onClick={() => { setFormError(null); setModalOpen(true); }}>
              <Plus className="h-4 w-4" /> Register dataset
            </button>
          ) : undefined
        }
      />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Datasets" value={formatNumber(summary.datasets)} icon={<FolderTree className="h-5 w-5" />} />
        <StatCard title="Rows" value={formatCompact(summary.rows)} icon={<Rows3 className="h-5 w-5" />} accent="sky" />
        <StatCard title="Columns" value={formatNumber(summary.columns)} icon={<Database className="h-5 w-5" />} accent="emerald" />
        <StatCard title="Profiled" value={formatNumber(summary.scored)} icon={<Tag className="h-5 w-5" />} accent="amber" />
      </div>

      {notice && <div className="mb-4"><SuccessBanner message={notice} onClose={() => setNotice(null)} /></div>}

      <div className="card">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 p-4">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              className="input pl-9"
              placeholder="Search datasets, tables, descriptionsâ€¦"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <select className="input w-44" value={domain} onChange={(e) => { setDomain(e.target.value); setPage(1); }}>
            <option value="">All domains</option>
            {domains.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
          <select className="input w-52" value={source} onChange={(e) => { setSource(e.target.value); setPage(1); }}>
            <option value="">All sources</option>
            {sources.data?.results.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </div>

        {loading ? (
          <Loading label="Loading catalog" />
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
                    <th className="px-4 py-3">Dataset</th>
                    <th className="px-4 py-3">Source</th>
                    <th className="px-4 py-3">Domain</th>
                    <th className="px-4 py-3 text-right">Rows</th>
                    <th className="px-4 py-3 text-right">Columns</th>
                    <th className="px-4 py-3">Tags</th>
                    <th className="px-4 py-3">Score</th>
                    <th className="px-4 py-3">Updated</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.results.map((dataset) => (
                    <tr key={dataset.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <Link to={`/catalog/${dataset.id}`} className="font-semibold text-brand-700 hover:underline">
                          {dataset.name}
                        </Link>
                        <p className="max-w-sm truncate text-xs text-slate-400">
                          {dataset.schema_name && `${dataset.schema_name}.`}
                          {dataset.table_name || dataset.name}
                        </p>
                      </td>
                      <td className="px-4 py-3 text-slate-600">{dataset.data_source_name}</td>
                      <td className="px-4 py-3 text-slate-600">{dataset.domain || "â€”"}</td>
                      <td className="px-4 py-3 text-right text-slate-700">{formatNumber(dataset.row_count)}</td>
                      <td className="px-4 py-3 text-right text-slate-700">{formatNumber(dataset.column_count)}</td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1">
                          {dataset.tags.slice(0, 3).map((tag) => (
                            <span key={tag} className="badge bg-slate-100 text-slate-600">
                              {tag}
                            </span>
                          ))}
                          {dataset.tags.length > 3 && <span className="text-xs text-slate-400">+{dataset.tags.length - 3}</span>}
                          {dataset.tags.length === 0 && <span className="text-xs text-slate-400">â€”</span>}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <ScoreBadge score={dataset.profile_score} />
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDate(dataset.updated_at)}</td>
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
              title="No datasets match"
              description="Run discovery on a data source to populate the catalog."
              action={<Link to="/sources" className="btn-primary">Go to data sources</Link>}
            />
          </div>
        )}
      </div>

      <Modal
        open={modalOpen}
        title="Register dataset"
        onClose={() => setModalOpen(false)}
        footer={
          <>
            <button className="btn-secondary" onClick={() => setModalOpen(false)} type="button">Cancel</button>
            <button className="btn-primary" form="dataset-form" disabled={busy}>
              {busy ? "Savingâ€¦" : "Register"}
            </button>
          </>
        }
      >
        <form id="dataset-form" onSubmit={create} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Display name">
              <input className="input" value={form.name} onChange={(e) => set("name", e.target.value)} required />
            </Field>
            <Field label="Data source">
              <select className="input" value={form.data_source} onChange={(e) => set("data_source", e.target.value)} required>
                <option value="">Select source</option>
                {sources.data?.results
                  .filter((item) => item.source_type !== "MANAGED")
                  .map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
              </select>
            </Field>
            <Field label="Schema">
              <input className="input" value={form.schema_name} onChange={(e) => set("schema_name", e.target.value)} placeholder="public" />
            </Field>
            <Field label="Table">
              <input className="input" value={form.table_name} onChange={(e) => set("table_name", e.target.value)} placeholder="customers" />
            </Field>
            <Field label="Domain">
              <input className="input" value={form.domain} onChange={(e) => set("domain", e.target.value)} placeholder="sales" />
            </Field>
          </div>
          <Field label="Description">
            <textarea className="input" rows={3} value={form.description} onChange={(e) => set("description", e.target.value)} />
          </Field>
          {formError && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{formError}</div>}
        </form>
      </Modal>
    </div>
  );
}
