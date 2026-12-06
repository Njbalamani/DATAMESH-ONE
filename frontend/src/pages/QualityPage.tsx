import { useMemo, useState } from "react";
import { BadgeCheck, Play, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import { api, errorMessage } from "../api/client";
import { useApi, useDebounced } from "../hooks/useApi";
import type { Paged, QualityRun, QualityRule } from "../api/types";
import { PageHeader, StatCard, Field, Modal } from "../components/UI";
import { ErrorBox, Loading, EmptyState, SuccessBanner } from "../components/Feedback";
import { ScoreBadge, StatusBadge } from "../components/StatusBadge";
import { Pagination } from "../components/Pagination";
import { DatasetSelect } from "../components/DatasetSelect";
import { formatDateTime, formatNumber, titleCase } from "../utils/format";
import { useAuth } from "../context/AuthContext";

const WRITE_ROLES = ["SUPER_ADMIN", "GOVERNANCE_MANAGER", "DATA_ENGINEER", "DATABASE_ADMIN", "DATA_OWNER"];

const RULE_TYPES = ["NOT_NULL", "UNIQUE", "RANGE", "REGEX", "ALLOWED_VALUES", "ROW_COUNT", "TYPE_CHECK", "CUSTOM_SQL"];
const SEVERITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"];

const TEMPLATES: Record<string, string> = {
  NOT_NULL: "{}",
  UNIQUE: "{}",
  RANGE: '{\n  "min": 0,\n  "max": 100000\n}',
  REGEX: '{\n  "pattern": "^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$"\n}',
  ALLOWED_VALUES: '{\n  "values": ["active", "inactive"]\n}',
  ROW_COUNT: '{\n  "min": 1\n}',
  TYPE_CHECK: '{\n  "expected_type": "numeric"\n}',
  CUSTOM_SQL: '{\n  "sql": "SELECT COUNT(*) FROM schema.table",\n  "expected": 0\n}',
};

export function QualityPage() {
  const { user } = useAuth();
  const canWrite = !!user && (user.is_superuser || WRITE_ROLES.includes(user.role_code || ""));
  const [tab, setTab] = useState<"rules" | "runs">("rules");
  const [search, setSearch] = useState("");
  const [dataset, setDataset] = useState("");
  const [severity, setSeverity] = useState("");
  const [page, setPage] = useState(1);
  const debounced = useDebounced(search);

  const rulesQuery = `/quality/quality-rules/?page=${page}&page_size=20${dataset ? `&dataset=${dataset}` : ""}${severity ? `&severity=${severity}` : ""}${debounced ? `&search=${encodeURIComponent(debounced)}` : ""}`;
  const rules = useApi<Paged<QualityRule>>(tab === "rules" ? rulesQuery : null, [dataset, severity]);
  const runs = useApi<Paged<QualityRun>>(
    tab === "runs"
      ? `/quality/quality-runs/?page=${page}&page_size=20&ordering=-started_at${dataset ? `&dataset=${dataset}` : ""}`
      : null,
    [dataset]
  );
  const overview = useApi<{ by_status: Record<string, number> }>("/quality/quality-runs/overview/");
  const allRules = useApi<Paged<QualityRule>>("/quality/quality-rules/?page_size=200");

  const [modalOpen, setModalOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [selectedRun, setSelectedRun] = useState<QualityRun | null>(null);
  const [form, setForm] = useState({
    name: "",
    dataset: "",
    rule_type: "NOT_NULL",
    column_name: "",
    severity: "MEDIUM",
    threshold: "95",
    description: "",
    config: TEMPLATES.NOT_NULL,
  });

  const counts = overview.data?.by_status || {};
  const totalRuns = Object.values(counts).reduce((sum, value) => sum + value, 0);
  const passRate = totalRuns ? ((counts.PASSED || 0) / totalRuns) * 100 : 0;

  const datasetRules = useMemo(() => {
    if (!form.dataset) return [];
    return (allRules.data?.results || []).filter((rule) => String(rule.dataset) === form.dataset);
  }, [allRules.data, form.dataset]);

  const set = (key: string, value: string) => setForm((prev) => ({ ...prev, [key]: value }));

  const openCreate = () => {
    setForm({
      name: "",
      dataset: dataset || "",
      rule_type: "NOT_NULL",
      column_name: "",
      severity: "MEDIUM",
      threshold: "95",
      description: "",
      config: TEMPLATES.NOT_NULL,
    });
    setFormError(null);
    setModalOpen(true);
  };

  const create = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    let config: Record<string, unknown>;
    try {
      config = JSON.parse(form.config || "{}");
    } catch {
      setFormError("Config must be valid JSON.");
      setBusy(false);
      return;
    }
    try {
      await api.post("/quality/quality-rules/", {
        name: form.name,
        dataset: Number(form.dataset),
        rule_type: form.rule_type,
        column_name: form.column_name,
        severity: form.severity,
        threshold: Number(form.threshold),
        description: form.description,
        config,
        is_active: true,
      });
      setNotice(`Rule "${form.name}" created.`);
      setModalOpen(false);
      rules.reload();
      allRules.reload();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const runRule = async (rule: QualityRule) => {
    setBusy(true);
    setNotice(null);
    try {
      const { data } = await api.post<QualityRun>(`/quality/quality-rules/${rule.id}/run/`);
      setNotice(`Rule "${rule.name}" â†’ ${data.status} (score ${data.score.toFixed(1)}%).`);
      rules.reload();
      runs.reload();
      overview.reload();
      allRules.reload();
    } catch (err) {
      setNotice(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const runDataset = async () => {
    if (!dataset) {
      setNotice("Filter by a dataset to run all of its rules.");
      return;
    }
    setBusy(true);
    setNotice(null);
    try {
      const { data } = await api.post<{ count: number }>("/quality/quality-runs/", { dataset: Number(dataset) });
      setNotice(`Executed ${data.count} rule(s).`);
      rules.reload();
      runs.reload();
      overview.reload();
    } catch (err) {
      setNotice(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const removeRule = async (rule: QualityRule) => {
    if (!window.confirm(`Delete rule "${rule.name}"?`)) return;
    try {
      await api.delete(`/quality/quality-rules/${rule.id}/`);
      rules.reload();
      allRules.reload();
    } catch (err) {
      setNotice(errorMessage(err));
    }
  };

  const current = tab === "rules" ? rules : runs;

  return (
    <div>
      <PageHeader
        title="Data Quality"
        subtitle="Declarative rules evaluated against live data in streaming chunks, with thresholds, severity and run history."
        actions={
          canWrite ? (
            <>
              <button className="btn-secondary" onClick={runDataset} disabled={busy || !dataset}>
                <Play className="h-4 w-4" /> Run dataset rules
              </button>
              <button className="btn-primary" onClick={openCreate}>
                <Plus className="h-4 w-4" /> New rule
              </button>
            </>
          ) : undefined
        }
      />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Rules" value={formatNumber(allRules.data?.count || 0)} icon={<BadgeCheck className="h-5 w-5" />} />
        <StatCard title="Pass rate" value={`${passRate.toFixed(1)}%`} hint={`${formatNumber(totalRuns)} recorded runs`} accent="emerald" />
        <StatCard title="Passed runs" value={formatNumber(counts.PASSED || 0)} accent="sky" />
        <StatCard title="Failed / error" value={formatNumber((counts.FAILED || 0) + (counts.ERROR || 0))} accent="rose" />
      </div>

      {notice && <div className="mb-4"><SuccessBanner message={notice} onClose={() => setNotice(null)} /></div>}

      <div className="card">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 p-4">
          <div className="flex rounded-lg bg-slate-100 p-1">
            {(["rules", "runs"] as const).map((value) => (
              <button
                key={value}
                onClick={() => {
                  setTab(value);
                  setPage(1);
                }}
                className={`rounded-md px-3 py-1.5 text-sm font-semibold capitalize ${tab === value ? "bg-white text-slate-900 shadow-sm" : "text-slate-500"}`}
              >
                {value}
              </button>
            ))}
          </div>
          <div className="relative min-w-[200px] flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              className="input pl-9"
              placeholder={tab === "rules" ? "Search rulesâ€¦" : "Search by dataset filter below"}
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              disabled={tab === "runs"}
            />
          </div>
          <div className="w-56">
            <DatasetSelect value={dataset} onChange={(value) => { setDataset(value); setPage(1); }} placeholder="All datasets" />
          </div>
          {tab === "rules" && (
            <select className="input w-40" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(1); }}>
              <option value="">All severities</option>
              {SEVERITIES.map((value) => (
                <option key={value} value={value}>{value}</option>
              ))}
            </select>
          )}
          <button className="btn-secondary" onClick={() => { current.reload(); overview.reload(); }} title="Refresh">
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>

        {current.loading ? (
          <Loading label={`Loading ${tab}`} />
        ) : current.error ? (
          <div className="p-4"><ErrorBox message={current.error} onRetry={current.reload} /></div>
        ) : tab === "rules" ? (
          rules.data && rules.data.results.length > 0 ? (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="table-head">
                    <tr>
                      <th className="px-4 py-3">Rule</th>
                      <th className="px-4 py-3">Dataset</th>
                      <th className="px-4 py-3">Type</th>
                      <th className="px-4 py-3">Column</th>
                      <th className="px-4 py-3">Severity</th>
                      <th className="px-4 py-3">Latest</th>
                      <th className="px-4 py-3">Score</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {rules.data.results.map((rule) => (
                      <tr key={rule.id} className="hover:bg-slate-50">
                        <td className="px-4 py-3">
                          <p className="font-medium text-slate-800">{rule.name}</p>
                          <p className="max-w-xs truncate text-xs text-slate-400">{rule.description || titleCase(rule.rule_type)}</p>
                        </td>
                        <td className="px-4 py-3 text-slate-600">{rule.dataset_name}</td>
                        <td className="px-4 py-3 text-slate-600">{titleCase(rule.rule_type)}</td>
                        <td className="px-4 py-3 text-slate-600">{rule.column_name || "â€”"}</td>
                        <td className="px-4 py-3"><StatusBadge value={rule.severity} /></td>
                        <td className="px-4 py-3">{rule.latest_status ? <StatusBadge value={rule.latest_status} /> : <span className="text-xs text-slate-400">Not run</span>}</td>
                        <td className="px-4 py-3"><ScoreBadge score={rule.latest_score} /></td>
                        <td className="px-4 py-3">
                          <div className="flex justify-end gap-1.5">
                            {canWrite && (
                              <>
                                <button className="btn-secondary px-2 py-1 text-xs" onClick={() => runRule(rule)} disabled={busy}>
                                  <Play className="h-3 w-3" /> Run
                                </button>
                                <button className="btn-ghost px-2 py-1 text-xs text-rose-600" onClick={() => removeRule(rule)}>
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
              <Pagination count={rules.data.count} page={page} pageSize={rules.data.page_size} onPage={setPage} />
            </>
          ) : (
            <div className="p-6"><EmptyState title="No quality rules" description="Create a rule to continuously validate data." action={canWrite ? <button className="btn-primary" onClick={openCreate}>New rule</button> : undefined} /></div>
          )
        ) : runs.data && runs.data.results.length > 0 ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">Run</th>
                    <th className="px-4 py-3">Dataset</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Score</th>
                    <th className="px-4 py-3 text-right">Failing / total</th>
                    <th className="px-4 py-3">Started</th>
                    <th className="px-4 py-3 text-right">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {runs.data.results.map((run) => (
                    <tr key={run.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-800">{run.rule_name}</p>
                        <p className="text-xs text-slate-400">#{run.id} Â· {titleCase(run.rule_type)}</p>
                      </td>
                      <td className="px-4 py-3 text-slate-600">{run.dataset_name}</td>
                      <td className="px-4 py-3"><StatusBadge value={run.status} /></td>
                      <td className="px-4 py-3"><ScoreBadge score={run.score} /></td>
                      <td className="px-4 py-3 text-right text-slate-600">{formatNumber(run.failing_rows)} / {formatNumber(run.total_rows)}</td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(run.started_at)}</td>
                      <td className="px-4 py-3 text-right">
                        <button className="btn-secondary px-2 py-1 text-xs" onClick={() => setSelectedRun(run)}>Inspect</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination count={runs.data.count} page={page} pageSize={runs.data.page_size} onPage={setPage} />
          </>
        ) : (
          <div className="p-6"><EmptyState title="No quality runs" description="Run a rule to populate execution history." /></div>
        )}
      </div>

      <Modal
        open={modalOpen}
        title="Create quality rule"
        onClose={() => setModalOpen(false)}
        footer={
          <>
            <button className="btn-secondary" onClick={() => setModalOpen(false)} type="button">Cancel</button>
            <button className="btn-primary" form="rule-form" disabled={busy}>{busy ? "Savingâ€¦" : "Create rule"}</button>
          </>
        }
      >
        <form id="rule-form" onSubmit={create} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Rule name">
              <input className="input" value={form.name} onChange={(e) => set("name", e.target.value)} required />
            </Field>
            <Field label="Dataset">
              <DatasetSelect value={form.dataset} onChange={(value) => { set("dataset", value); allRules.reload(); }} />
            </Field>
            <Field label="Rule type">
              <select className="input" value={form.rule_type} onChange={(e) => { set("rule_type", e.target.value); setForm((prev) => ({ ...prev, config: TEMPLATES[e.target.value] || "{}" })); }}>
                {RULE_TYPES.map((type) => (
                  <option key={type} value={type}>{titleCase(type)}</option>
                ))}
              </select>
            </Field>
            <Field label="Column" hint="Not required for row-count or custom SQL rules.">
              <input className="input" value={form.column_name} onChange={(e) => set("column_name", e.target.value)} />
            </Field>
            <Field label="Severity">
              <select className="input" value={form.severity} onChange={(e) => set("severity", e.target.value)}>
                {SEVERITIES.map((value) => (
                  <option key={value} value={value}>{value}</option>
                ))}
              </select>
            </Field>
            <Field label="Pass threshold (%)">
              <input className="input" type="number" min={0} max={100} step="0.1" value={form.threshold} onChange={(e) => set("threshold", e.target.value)} />
            </Field>
          </div>
          <Field label="Description">
            <input className="input" value={form.description} onChange={(e) => set("description", e.target.value)} />
          </Field>
          <Field label="Configuration (JSON)" hint={`${titleCase(form.rule_type)} rule options`}>
            <textarea className="input font-mono text-xs" rows={7} value={form.config} onChange={(e) => set("config", e.target.value)} />
          </Field>
          {formError && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{formError}</div>}
        </form>
      </Modal>

      <Modal open={!!selectedRun} title={selectedRun ? `Run #${selectedRun.id} Â· ${selectedRun.rule_name}` : "Run"} onClose={() => setSelectedRun(null)} width="max-w-3xl">
        {selectedRun && (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-4">
              {[
                ["Status", selectedRun.status],
                ["Score", `${selectedRun.score.toFixed(1)}%`],
                ["Threshold", `${selectedRun.threshold}%`],
                ["Failing rows", formatNumber(selectedRun.failing_rows)],
              ].map(([label, value]) => (
                <div key={label} className="rounded-xl bg-slate-50 p-3">
                  <p className="text-[11px] uppercase tracking-wide text-slate-400">{label}</p>
                  <p className="mt-1 text-sm font-semibold text-slate-800">{value}</p>
                </div>
              ))}
            </div>
            <p className="text-sm text-slate-600">{selectedRun.message}</p>
            {selectedRun.results.map((result) => (
              <div key={result.id} className="rounded-xl border border-slate-200 p-4">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-semibold text-slate-800">{result.column_name || "dataset"}</p>
                  <span className="badge bg-rose-50 text-rose-700">{result.failing_percentage.toFixed(2)}% failing</span>
                </div>
                {result.sample_failures.length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {result.sample_failures.map((sample, index) => (
                      <code key={index} className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">{sample}</code>
                    ))}
                  </div>
                ) : (
                  <p className="mt-1 text-xs text-slate-400">No sample failures captured.</p>
                )}
              </div>
            ))}
          </div>
        )}
      </Modal>
    </div>
  );
}
