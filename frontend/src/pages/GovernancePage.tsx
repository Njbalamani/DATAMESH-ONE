import { useMemo, useState } from "react";
import {
  CheckCircle2,
  Layers,
  Lock,
  Plus,
  ShieldCheck,
  Timer,
  UserCheck,
  XCircle,
} from "lucide-react";
import { api, errorMessage } from "../api/client";
import { useApi } from "../hooks/useApi";
import type {
  AccessRequest,
  Classification,
  DatasetClassification,
  DatasetPermission,
  Paged,
  RetentionPolicy,
  Role,
  User,
} from "../api/types";
import { PageHeader, StatCard, Field, Modal } from "../components/UI";
import { ErrorBox, Loading, EmptyState, SuccessBanner } from "../components/Feedback";
import { StatusBadge } from "../components/StatusBadge";
import { DatasetSelect } from "../components/DatasetSelect";
import { formatDateTime, formatNumber, titleCase } from "../utils/format";
import { useAuth } from "../context/AuthContext";

const TABS = ["Access Requests", "Classifications", "Dataset Classes", "Permissions", "Retention"] as const;
type Tab = (typeof TABS)[number];
const REVIEW_ROLES = ["SUPER_ADMIN", "GOVERNANCE_MANAGER", "DATA_OWNER"];
const WRITE_ROLES = ["SUPER_ADMIN", "GOVERNANCE_MANAGER", "DATA_ENGINEER", "DATABASE_ADMIN", "DATA_OWNER"];

export function GovernancePage() {
  const { user } = useAuth();
  const canWrite = !!user && (user.is_superuser || WRITE_ROLES.includes(user.role_code || ""));
  const canReview = !!user && (user.is_superuser || REVIEW_ROLES.includes(user.role_code || ""));
  const [tab, setTab] = useState<Tab>("Access Requests");

  const requests = useApi<Paged<AccessRequest>>("/governance/access-requests/?page_size=100&ordering=-created_at");
  const classes = useApi<Paged<Classification>>("/governance/classifications/?page_size=200&ordering=-level");
  const assignments = useApi<Paged<DatasetClassification>>("/governance/dataset-classifications/?page_size=200");
  const permissions = useApi<Paged<DatasetPermission>>("/governance/dataset-permissions/?page_size=200");
  const policies = useApi<Paged<RetentionPolicy>>("/governance/retention-policies/?page_size=200");
  const users = useApi<Paged<User>>(tab === "Permissions" && canWrite ? "/users/?page_size=200&ordering=username" : null);
  const roles = useApi<Role[]>(tab === "Permissions" && canWrite ? "/users/roles/" : null);

  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [requestOpen, setRequestOpen] = useState(false);
  const [classOpen, setClassOpen] = useState(false);
  const [assignOpen, setAssignOpen] = useState(false);
  const [permissionOpen, setPermissionOpen] = useState(false);
  const [policyOpen, setPolicyOpen] = useState(false);

  const [requestForm, setRequestForm] = useState({ dataset: "", justification: "", requested_access: "READ", expires_at: "" });
  const [classForm, setClassForm] = useState({ name: "", level: "1", color: "#64748b", description: "" });
  const [assignForm, setAssignForm] = useState({ dataset: "", classification: "", reason: "" });
  const [permissionForm, setPermissionForm] = useState({ dataset: "", grantee: "user", user: "", role: "", can_read: true, can_write: false, can_manage: false, expires_at: "" });
  const [policyForm, setPolicyForm] = useState({ dataset: "", retention_days: "365", action: "ARCHIVE", date_column: "", is_active: true });

  const stats = useMemo(() => {
    const requestsList = requests.data?.results || [];
    return {
      pending: requestsList.filter((request) => request.status === "PENDING").length,
      approved: requestsList.filter((request) => request.status === "APPROVED").length,
      classifications: classes.data?.count || 0,
      permissions: permissions.data?.count || 0,
      retention: policies.data?.count || 0,
    };
  }, [requests.data, classes.data, permissions.data, policies.data]);

  const refreshAll = () => {
    requests.reload();
    classes.reload();
    assignments.reload();
    permissions.reload();
    policies.reload();
  };

  const createRequest = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    try {
      await api.post("/governance/access-requests/", {
        dataset: Number(requestForm.dataset),
        justification: requestForm.justification,
        requested_access: requestForm.requested_access,
        expires_at: requestForm.expires_at || null,
      });
      setNotice("Access request submitted.");
      setRequestOpen(false);
      setRequestForm({ dataset: "", justification: "", requested_access: "READ", expires_at: "" });
      requests.reload();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const decide = async (request: AccessRequest, action: "approve" | "reject") => {
    const comment = window.prompt(`Optional review comment for ${action}:`, "") || "";
    try {
      await api.post(`/governance/access-requests/${request.id}/${action}/`, { comment });
      setNotice(`Request for "${request.dataset_name}" ${action}d.`);
      requests.reload();
      permissions.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const createClassification = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    try {
      await api.post("/governance/classifications/", {
        name: classForm.name,
        level: Number(classForm.level),
        color: classForm.color,
        description: classForm.description,
      });
      setNotice(`Classification "${classForm.name}" created.`);
      setClassOpen(false);
      setClassForm({ name: "", level: "1", color: "#64748b", description: "" });
      classes.reload();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const assignClassification = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    try {
      await api.post("/governance/dataset-classifications/", {
        dataset: Number(assignForm.dataset),
        classification: Number(assignForm.classification),
        reason: assignForm.reason,
      });
      setNotice("Dataset classification assigned.");
      setAssignOpen(false);
      setAssignForm({ dataset: "", classification: "", reason: "" });
      assignments.reload();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const grantPermission = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    try {
      await api.post("/governance/dataset-permissions/", {
        dataset: Number(permissionForm.dataset),
        user: permissionForm.grantee === "user" ? Number(permissionForm.user) : null,
        role: permissionForm.grantee === "role" ? Number(permissionForm.role) : null,
        can_read: permissionForm.can_read,
        can_write: permissionForm.can_write,
        can_manage: permissionForm.can_manage,
        expires_at: permissionForm.expires_at || null,
      });
      setNotice("Dataset permission granted.");
      setPermissionOpen(false);
      permissions.reload();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const createPolicy = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    try {
      await api.post("/governance/retention-policies/", {
        dataset: Number(policyForm.dataset),
        retention_days: Number(policyForm.retention_days),
        action: policyForm.action,
        date_column: policyForm.date_column,
        is_active: policyForm.is_active,
      });
      setNotice("Retention policy created.");
      setPolicyOpen(false);
      policies.reload();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const enforce = async (policy: RetentionPolicy, dryRun: boolean) => {
    if (!dryRun && !window.confirm(`Permanently ${policy.action.toLowerCase()} expired rows in "${policy.dataset_name}"? This cannot be undone.`)) return;
    try {
      const { data } = await api.post(`/governance/retention-policies/${policy.id}/enforce/`, { dry_run: dryRun });
      setNotice(
        dryRun
          ? `Dry run: ${formatNumber(data.affected_rows)} row(s) would be affected (cutoff ${formatDateTime(data.cutoff)}).`
          : `Enforced: ${formatNumber(data.affected_rows)} row(s) affected.`
      );
      policies.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <div>
      <PageHeader
        title="Governance"
        subtitle="Access requests, classification labels, dataset permissions and enforceable retention policies."
        actions={
          <>
            {tab === "Access Requests" && <button className="btn-primary" onClick={() => { setFormError(null); setRequestOpen(true); }}><Plus className="h-4 w-4" /> Request access</button>}
            {tab === "Classifications" && canWrite && <button className="btn-primary" onClick={() => { setFormError(null); setClassOpen(true); }}><Plus className="h-4 w-4" /> New classification</button>}
            {tab === "Dataset Classes" && canWrite && <button className="btn-primary" onClick={() => { setFormError(null); setAssignOpen(true); }}><Plus className="h-4 w-4" /> Assign class</button>}
            {tab === "Permissions" && canWrite && <button className="btn-primary" onClick={() => { setFormError(null); setPermissionOpen(true); }}><Plus className="h-4 w-4" /> Grant permission</button>}
            {tab === "Retention" && canWrite && <button className="btn-primary" onClick={() => { setFormError(null); setPolicyOpen(true); }}><Plus className="h-4 w-4" /> New policy</button>}
          </>
        }
      />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Pending requests" value={stats.pending} icon={<UserCheck className="h-5 w-5" />} accent="amber" />
        <StatCard title="Classifications" value={stats.classifications} icon={<Layers className="h-5 w-5" />} />
        <StatCard title="Dataset permissions" value={stats.permissions} icon={<Lock className="h-5 w-5" />} accent="emerald" />
        <StatCard title="Retention policies" value={stats.retention} icon={<Timer className="h-5 w-5" />} accent="sky" />
      </div>

      {notice && <div className="mb-4"><SuccessBanner message={notice} onClose={() => setNotice(null)} /></div>}
      {error && <div className="mb-4"><ErrorBox message={error} /></div>}

      <div className="mb-4 flex flex-wrap gap-1 border-b border-slate-200">
        {TABS.map((value) => (
          <button
            key={value}
            onClick={() => setTab(value)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${tab === value ? "border-brand-600 text-brand-700" : "border-transparent text-slate-500 hover:text-slate-800"}`}
          >
            {value}
          </button>
        ))}
      </div>

      {tab === "Access Requests" && (
        <div className="card">
          {requests.loading ? (
            <Loading label="Loading access requests" />
          ) : requests.error ? (
            <div className="p-4"><ErrorBox message={requests.error} onRetry={requests.reload} /></div>
          ) : requests.data && requests.data.results.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">Dataset</th>
                    <th className="px-4 py-3">Requested by</th>
                    <th className="px-4 py-3">Access</th>
                    <th className="px-4 py-3">Justification</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Requested</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {requests.data.results.map((request) => (
                    <tr key={request.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3 font-medium text-slate-800">{request.dataset_name}</td>
                      <td className="px-4 py-3 text-slate-600">{request.requested_by_name}</td>
                      <td className="px-4 py-3"><span className="badge bg-slate-100 text-slate-600">{request.requested_access}</span></td>
                      <td className="px-4 py-3"><p className="max-w-xs truncate text-xs text-slate-500" title={request.justification}>{request.justification}</p></td>
                      <td className="px-4 py-3"><StatusBadge value={request.status} /></td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(request.created_at)}</td>
                      <td className="px-4 py-3 text-right">
                        {request.status === "PENDING" && canReview ? (
                          <div className="flex justify-end gap-1.5">
                            <button className="btn-primary px-2 py-1 text-xs" onClick={() => decide(request, "approve")}><CheckCircle2 className="h-3.5 w-3.5" /> Approve</button>
                            <button className="btn-danger px-2 py-1 text-xs" onClick={() => decide(request, "reject")}><XCircle className="h-3.5 w-3.5" /> Reject</button>
                          </div>
                        ) : (
                          <span className="text-xs text-slate-400">{request.reviewed_by_name || "â€”"}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6"><EmptyState title="No access requests" description="Requests submitted from the catalog appear here for review." /></div>
          )}
        </div>
      )}

      {tab === "Classifications" && (
        <div className="card">
          {classes.loading ? (
            <Loading label="Loading classifications" />
          ) : classes.data && classes.data.results.length > 0 ? (
            <div className="grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-3">
              {classes.data.results.map((item) => (
                <div key={item.id} className="rounded-xl border border-slate-200 p-4">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 font-semibold text-slate-800">
                      <span className="h-3 w-3 rounded-full" style={{ backgroundColor: item.color }} />
                      {item.name}
                    </span>
                    <span className="badge bg-slate-100 text-slate-600">Level {item.level}</span>
                  </div>
                  <p className="mt-2 text-xs text-slate-500">{item.description || "No description"}</p>
                </div>
              ))}
            </div>
          ) : (
            <div className="p-6"><EmptyState title="No classifications" action={canWrite ? <button className="btn-primary" onClick={() => setClassOpen(true)}>Create classification</button> : undefined} /></div>
          )}
        </div>
      )}

      {tab === "Dataset Classes" && (
        <div className="card">
          {assignments.loading ? (
            <Loading label="Loading assignments" />
          ) : assignments.data && assignments.data.results.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">Dataset</th>
                    <th className="px-4 py-3">Classification</th>
                    <th className="px-4 py-3">Reason</th>
                    <th className="px-4 py-3">Assigned by</th>
                    <th className="px-4 py-3">Assigned</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {assignments.data.results.map((item) => (
                    <tr key={item.id}>
                      <td className="px-4 py-3 font-medium text-slate-800">{item.dataset_name}</td>
                      <td className="px-4 py-3"><StatusBadge value={item.classification_name} tone="violet" /></td>
                      <td className="px-4 py-3 text-xs text-slate-500">{item.reason || "â€”"}</td>
                      <td className="px-4 py-3 text-slate-600">{item.assigned_by_name || "â€”"}</td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(item.assigned_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6"><EmptyState title="No dataset classifications" description="Assign a classification level to sensitive datasets." /></div>
          )}
        </div>
      )}

      {tab === "Permissions" && (
        <div className="card">
          {permissions.loading ? (
            <Loading label="Loading permissions" />
          ) : permissions.data && permissions.data.results.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">Dataset</th>
                    <th className="px-4 py-3">Grantee</th>
                    <th className="px-4 py-3">Read</th>
                    <th className="px-4 py-3">Write</th>
                    <th className="px-4 py-3">Manage</th>
                    <th className="px-4 py-3">Expires</th>
                    <th className="px-4 py-3">Granted</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {permissions.data.results.map((item) => (
                    <tr key={item.id}>
                      <td className="px-4 py-3 font-medium text-slate-800">{item.dataset_name}</td>
                      <td className="px-4 py-3 text-slate-600">{item.user_name ? `User Â· ${item.user_name}` : `Role Â· ${item.role_name}`}</td>
                      <td className="px-4 py-3">{item.can_read ? <CheckCircle2 className="h-4 w-4 text-emerald-500" /> : "â€”"}</td>
                      <td className="px-4 py-3">{item.can_write ? <CheckCircle2 className="h-4 w-4 text-emerald-500" /> : "â€”"}</td>
                      <td className="px-4 py-3">{item.can_manage ? <CheckCircle2 className="h-4 w-4 text-emerald-500" /> : "â€”"}</td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(item.expires_at)}</td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(item.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6"><EmptyState title="No dataset permissions" description="Approve access requests or grant permissions directly." /></div>
          )}
        </div>
      )}

      {tab === "Retention" && (
        <div className="card">
          {policies.loading ? (
            <Loading label="Loading retention policies" />
          ) : policies.data && policies.data.results.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">Dataset</th>
                    <th className="px-4 py-3">Retention</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Date column</th>
                    <th className="px-4 py-3">Last enforced</th>
                    <th className="px-4 py-3 text-right">Enforcement</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {policies.data.results.map((policy) => (
                    <tr key={policy.id}>
                      <td className="px-4 py-3 font-medium text-slate-800">{policy.dataset_name}</td>
                      <td className="px-4 py-3 text-slate-600">{policy.retention_days} days</td>
                      <td className="px-4 py-3"><StatusBadge value={policy.action} tone="slate" /></td>
                      <td className="px-4 py-3 text-slate-600"><code className="rounded bg-slate-100 px-1 text-xs">{policy.date_column || "â€”"}</code></td>
                      <td className="px-4 py-3 text-xs text-slate-500">
                        {formatDateTime(policy.last_enforced_at)}
                        <p>{formatNumber(policy.last_enforced_rows)} rows</p>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-1.5">
                          {canWrite && (
                            <>
                              <button className="btn-secondary px-2 py-1 text-xs" onClick={() => enforce(policy, true)}>Dry run</button>
                              <button className="btn-danger px-2 py-1 text-xs" onClick={() => enforce(policy, false)}>Enforce</button>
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
            <div className="p-6"><EmptyState title="No retention policies" description="Define automated deletion or archival of aged records." /></div>
          )}
        </div>
      )}

      <Modal
        open={requestOpen}
        title="Request dataset access"
        onClose={() => setRequestOpen(false)}
        footer={<><button className="btn-secondary" onClick={() => setRequestOpen(false)} type="button">Cancel</button><button className="btn-primary" form="request-form" disabled={busy}>Submit request</button></>}
      >
        <form id="request-form" onSubmit={createRequest} className="space-y-4">
          <Field label="Dataset"><DatasetSelect value={requestForm.dataset} onChange={(value) => setRequestForm((prev) => ({ ...prev, dataset: value }))} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Access level">
              <select className="input" value={requestForm.requested_access} onChange={(e) => setRequestForm((prev) => ({ ...prev, requested_access: e.target.value }))}>
                <option value="READ">Read</option>
                <option value="WRITE">Write</option>
              </select>
            </Field>
            <Field label="Expires at" hint="Optional.">
              <input className="input" type="datetime-local" value={requestForm.expires_at} onChange={(e) => setRequestForm((prev) => ({ ...prev, expires_at: e.target.value }))} />
            </Field>
          </div>
          <Field label="Justification">
            <textarea className="input" rows={3} value={requestForm.justification} onChange={(e) => setRequestForm((prev) => ({ ...prev, justification: e.target.value }))} required />
          </Field>
          {formError && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{formError}</div>}
        </form>
      </Modal>

      <Modal
        open={classOpen}
        title="New classification"
        onClose={() => setClassOpen(false)}
        footer={<><button className="btn-secondary" onClick={() => setClassOpen(false)} type="button">Cancel</button><button className="btn-primary" form="class-form" disabled={busy}>Create</button></>}
      >
        <form id="class-form" onSubmit={createClassification} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Name"><input className="input" value={classForm.name} onChange={(e) => setClassForm((prev) => ({ ...prev, name: e.target.value }))} required /></Field>
            <Field label="Level" hint="Higher is more sensitive."><input className="input" type="number" min={1} value={classForm.level} onChange={(e) => setClassForm((prev) => ({ ...prev, level: e.target.value }))} /></Field>
          </div>
          <Field label="Color"><input className="input h-10" type="color" value={classForm.color} onChange={(e) => setClassForm((prev) => ({ ...prev, color: e.target.value }))} /></Field>
          <Field label="Description"><textarea className="input" rows={2} value={classForm.description} onChange={(e) => setClassForm((prev) => ({ ...prev, description: e.target.value }))} /></Field>
          {formError && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{formError}</div>}
        </form>
      </Modal>

      <Modal
        open={assignOpen}
        title="Assign classification"
        onClose={() => setAssignOpen(false)}
        footer={<><button className="btn-secondary" onClick={() => setAssignOpen(false)} type="button">Cancel</button><button className="btn-primary" form="assign-form" disabled={busy}>Assign</button></>}
      >
        <form id="assign-form" onSubmit={assignClassification} className="space-y-4">
          <Field label="Dataset"><DatasetSelect value={assignForm.dataset} onChange={(value) => setAssignForm((prev) => ({ ...prev, dataset: value }))} /></Field>
          <Field label="Classification">
            <select className="input" value={assignForm.classification} onChange={(e) => setAssignForm((prev) => ({ ...prev, classification: e.target.value }))} required>
              <option value="">Select classification</option>
              {classes.data?.results.map((item) => (<option key={item.id} value={item.id}>{item.name} (level {item.level})</option>))}
            </select>
          </Field>
          <Field label="Reason"><textarea className="input" rows={2} value={assignForm.reason} onChange={(e) => setAssignForm((prev) => ({ ...prev, reason: e.target.value }))} /></Field>
          {formError && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{formError}</div>}
        </form>
      </Modal>

      <Modal
        open={permissionOpen}
        title="Grant dataset permission"
        onClose={() => setPermissionOpen(false)}
        footer={<><button className="btn-secondary" onClick={() => setPermissionOpen(false)} type="button">Cancel</button><button className="btn-primary" form="permission-form" disabled={busy}>Grant</button></>}
      >
        <form id="permission-form" onSubmit={grantPermission} className="space-y-4">
          <Field label="Dataset"><DatasetSelect value={permissionForm.dataset} onChange={(value) => setPermissionForm((prev) => ({ ...prev, dataset: value }))} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Grantee type">
              <select className="input" value={permissionForm.grantee} onChange={(e) => setPermissionForm((prev) => ({ ...prev, grantee: e.target.value, user: "", role: "" }))}>
                <option value="user">User</option>
                <option value="role">Role</option>
              </select>
            </Field>
            {permissionForm.grantee === "user" ? (
              <Field label="User">
                <select className="input" value={permissionForm.user} onChange={(e) => setPermissionForm((prev) => ({ ...prev, user: e.target.value }))} required>
                  <option value="">Select user</option>
                  {users.data?.results.map((item) => (<option key={item.id} value={item.id}>{item.display_name} ({item.username})</option>))}
                </select>
              </Field>
            ) : (
              <Field label="Role">
                <select className="input" value={permissionForm.role} onChange={(e) => setPermissionForm((prev) => ({ ...prev, role: e.target.value }))} required>
                  <option value="">Select role</option>
                  {roles.data?.map((item) => (<option key={item.id} value={item.id}>{item.name}</option>))}
                </select>
              </Field>
            )}
          </div>
          <div className="flex flex-wrap gap-4 text-sm text-slate-600">
            {(["can_read", "can_write", "can_manage"] as const).map((key) => (
              <label key={key} className="flex items-center gap-2">
                <input type="checkbox" checked={permissionForm[key]} onChange={(e) => setPermissionForm((prev) => ({ ...prev, [key]: e.target.checked }))} />
                {titleCase(key.replace("can_", ""))}
              </label>
            ))}
          </div>
          <Field label="Expires at"><input className="input" type="datetime-local" value={permissionForm.expires_at} onChange={(e) => setPermissionForm((prev) => ({ ...prev, expires_at: e.target.value }))} /></Field>
          {formError && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{formError}</div>}
        </form>
      </Modal>

      <Modal
        open={policyOpen}
        title="New retention policy"
        onClose={() => setPolicyOpen(false)}
        footer={<><button className="btn-secondary" onClick={() => setPolicyOpen(false)} type="button">Cancel</button><button className="btn-primary" form="policy-form" disabled={busy}>Create</button></>}
      >
        <form id="policy-form" onSubmit={createPolicy} className="space-y-4">
          <Field label="Dataset"><DatasetSelect value={policyForm.dataset} onChange={(value) => setPolicyForm((prev) => ({ ...prev, dataset: value }))} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Retention days"><input className="input" type="number" min={1} value={policyForm.retention_days} onChange={(e) => setPolicyForm((prev) => ({ ...prev, retention_days: e.target.value }))} /></Field>
            <Field label="Action">
              <select className="input" value={policyForm.action} onChange={(e) => setPolicyForm((prev) => ({ ...prev, action: e.target.value }))}>
                <option value="ARCHIVE">Archive</option>
                <option value="DELETE">Delete</option>
              </select>
            </Field>
          </div>
          <Field label="Date column" hint="Column used to compute record age."><input className="input" value={policyForm.date_column} onChange={(e) => setPolicyForm((prev) => ({ ...prev, date_column: e.target.value }))} /></Field>
          <label className="flex items-center gap-2 text-sm text-slate-600"><input type="checkbox" checked={policyForm.is_active} onChange={(e) => setPolicyForm((prev) => ({ ...prev, is_active: e.target.checked }))} /> Active</label>
          {formError && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{formError}</div>}
        </form>
      </Modal>
    </div>
  );
}
