import { useMemo, useState } from "react";
import { KeyRound, Plus, Search, ShieldCheck, UserCheck, UserX, Users as UsersIcon } from "lucide-react";
import { api, errorMessage } from "../api/client";
import { useApi, useDebounced } from "../hooks/useApi";
import type { Paged, Role, User } from "../api/types";
import { PageHeader, StatCard, Field, Modal } from "../components/UI";
import { ErrorBox, Loading, EmptyState, SuccessBanner } from "../components/Feedback";
import { StatusBadge } from "../components/StatusBadge";
import { Pagination } from "../components/Pagination";
import { formatDateTime, initials, titleCase } from "../utils/format";
import { useAuth } from "../context/AuthContext";

const MANAGE_ROLES = ["SUPER_ADMIN", "GOVERNANCE_MANAGER", "DATA_OWNER"];

export function UsersPage() {
  const { user: me } = useAuth();
  const canManage = !!me && (me.is_superuser || MANAGE_ROLES.includes(me.role_code || ""));
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const debounced = useDebounced(search);
  const query = `/users/?page=${page}&page_size=20&ordering=username${debounced ? `&search=${encodeURIComponent(debounced)}` : ""}`;
  const users = useApi<Paged<User>>(query);
  const roles = useApi<Role[]>("/users/roles/");
  const permissions = useApi<Array<{ id: number; code: string; name: string; description: string }>>("/users/permissions/");

  const [createOpen, setCreateOpen] = useState(false);
  const [passwordOpen, setPasswordOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({ username: "", email: "", full_name: "", phone: "", role_code: "VIEWER", password: "" });
  const [passwordForm, setPasswordForm] = useState({ old_password: "", new_password: "" });

  const stats = useMemo(() => {
    const rows = users.data?.results || [];
    return {
      total: users.data?.count || 0,
      active: rows.filter((row) => row.is_active).length,
      disabled: rows.filter((row) => !row.is_active).length,
      admins: rows.filter((row) => ["SUPER_ADMIN", "GOVERNANCE_MANAGER"].includes(row.role_code || "")).length,
    };
  }, [users.data]);

  const create = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    try {
      await api.post("/users/", form);
      setNotice(`User "${form.username}" created.`);
      setCreateOpen(false);
      setForm({ username: "", email: "", full_name: "", phone: "", role_code: "VIEWER", password: "" });
      users.reload();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const toggleActive = async (target: User) => {
    setError(null);
    try {
      await api.patch(`/users/${target.id}/`, { is_active: !target.is_active });
      users.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const changePassword = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    try {
      await api.post("/users/change-password/", passwordForm);
      setNotice("Password updated.");
      setPasswordOpen(false);
      setPasswordForm({ old_password: "", new_password: "" });
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Users & Roles"
        subtitle="Organization members, role-based permissions and account lifecycle."
        actions={
          <>
            <button className="btn-secondary" onClick={() => { setFormError(null); setPasswordOpen(true); }}>
              <KeyRound className="h-4 w-4" /> Change my password
            </button>
            {canManage && (
              <button className="btn-primary" onClick={() => { setFormError(null); setCreateOpen(true); }}>
                <Plus className="h-4 w-4" /> Invite user
              </button>
            )}
          </>
        }
      />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Users" value={stats.total} icon={<UsersIcon className="h-5 w-5" />} />
        <StatCard title="Active" value={stats.active} icon={<UserCheck className="h-5 w-5" />} accent="emerald" />
        <StatCard title="Disabled" value={stats.disabled} icon={<UserX className="h-5 w-5" />} accent="rose" />
        <StatCard title="Admins" value={stats.admins} icon={<ShieldCheck className="h-5 w-5" />} accent="amber" />
      </div>

      {notice && <div className="mb-4"><SuccessBanner message={notice} onClose={() => setNotice(null)} /></div>}
      {error && <div className="mb-4"><ErrorBox message={error} /></div>}

      <div className="card mb-5">
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 p-4">
          <div className="relative min-w-[240px] flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              className="input pl-9"
              placeholder="Search usersâ€¦"
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            />
          </div>
          <span className="text-xs text-slate-400">Role changes are audit-logged.</span>
        </div>

        {users.loading ? (
          <Loading label="Loading users" />
        ) : users.error ? (
          <div className="p-4"><ErrorBox message={users.error} onRetry={users.reload} /></div>
        ) : users.data && users.data.results.length > 0 ? (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">User</th>
                    <th className="px-4 py-3">Email</th>
                    <th className="px-4 py-3">Role</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Joined</th>
                    <th className="px-4 py-3">Last login</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {users.data.results.map((item) => (
                    <tr key={item.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-3">
                          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-100 text-xs font-bold text-brand-700">
                            {initials(item.display_name)}
                          </span>
                          <div>
                            <p className="font-medium text-slate-800">{item.display_name}</p>
                            <p className="text-xs text-slate-400">@{item.username}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-600">{item.email}</td>
                      <td className="px-4 py-3">
                        <StatusBadge value={item.role_name || "â€”"} tone={item.role_code === "SUPER_ADMIN" ? "violet" : "slate"} />
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge value={item.is_active ? "ACTIVE" : "INACTIVE"} />
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(item.date_joined)}</td>
                      <td className="px-4 py-3 text-xs text-slate-500">{formatDateTime(item.last_login)}</td>
                      <td className="px-4 py-3 text-right">
                        {canManage && item.id !== me?.id ? (
                          <button className="btn-secondary px-2 py-1 text-xs" onClick={() => toggleActive(item)}>
                            {item.is_active ? "Disable" : "Enable"}
                          </button>
                        ) : (
                          <span className="text-xs text-slate-400">{item.id === me?.id ? "You" : "â€”"}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination count={users.data.count} page={page} pageSize={users.data.page_size} onPage={setPage} />
          </>
        ) : (
          <div className="p-6"><EmptyState title="No users" description="Invite organization members to collaborate." /></div>
        )}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Roles</h2>
          <div className="mt-3 space-y-2">
            {roles.data?.map((role) => (
              <div key={role.id} className="flex items-center justify-between rounded-lg border border-slate-200 p-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">{role.name}</p>
                  <p className="text-xs text-slate-400">{role.description || role.code}</p>
                </div>
                <span className="badge bg-slate-100 text-slate-600">Level {role.level}</span>
              </div>
            ))}
            {!roles.data && roles.error && <ErrorBox message={roles.error} />}
          </div>
        </div>
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Permission catalogue</h2>
          <div className="mt-3 max-h-64 space-y-1.5 overflow-y-auto">
            {permissions.data?.map((permission) => (
              <div key={permission.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs">
                <span className="font-medium text-slate-700">{permission.name}</span>
                <code className="text-slate-400">{permission.code}</code>
              </div>
            ))}
            {!permissions.data && permissions.error && <ErrorBox message={permissions.error} />}
          </div>
        </div>
      </div>

      <Modal
        open={createOpen}
        title="Invite user"
        onClose={() => setCreateOpen(false)}
        footer={<><button className="btn-secondary" onClick={() => setCreateOpen(false)} type="button">Cancel</button><button className="btn-primary" form="create-user-form" disabled={busy}>{busy ? "Creatingâ€¦" : "Create user"}</button></>}
      >
        <form id="create-user-form" onSubmit={create} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Username"><input className="input" value={form.username} onChange={(e) => setForm((prev) => ({ ...prev, username: e.target.value }))} required /></Field>
            <Field label="Email"><input className="input" type="email" value={form.email} onChange={(e) => setForm((prev) => ({ ...prev, email: e.target.value }))} required /></Field>
            <Field label="Full name"><input className="input" value={form.full_name} onChange={(e) => setForm((prev) => ({ ...prev, full_name: e.target.value }))} required /></Field>
            <Field label="Phone"><input className="input" value={form.phone} onChange={(e) => setForm((prev) => ({ ...prev, phone: e.target.value }))} /></Field>
            <Field label="Role">
              <select className="input" value={form.role_code} onChange={(e) => setForm((prev) => ({ ...prev, role_code: e.target.value }))}>
                {roles.data?.map((role) => (<option key={role.id} value={role.code}>{role.name}</option>))}
              </select>
            </Field>
            <Field label="Temporary password" hint="At least 8 characters.">
              <input className="input" type="password" minLength={8} value={form.password} onChange={(e) => setForm((prev) => ({ ...prev, password: e.target.value }))} required />
            </Field>
          </div>
          {formError && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{formError}</div>}
        </form>
      </Modal>

      <Modal
        open={passwordOpen}
        title="Change my password"
        onClose={() => setPasswordOpen(false)}
        footer={<><button className="btn-secondary" onClick={() => setPasswordOpen(false)} type="button">Cancel</button><button className="btn-primary" form="password-form" disabled={busy}>{busy ? "Savingâ€¦" : "Update password"}</button></>}
      >
        <form id="password-form" onSubmit={changePassword} className="space-y-4">
          <Field label="Current password"><input className="input" type="password" value={passwordForm.old_password} onChange={(e) => setPasswordForm((prev) => ({ ...prev, old_password: e.target.value }))} required /></Field>
          <Field label="New password" hint="At least 8 characters."><input className="input" type="password" minLength={8} value={passwordForm.new_password} onChange={(e) => setPasswordForm((prev) => ({ ...prev, new_password: e.target.value }))} required /></Field>
          {formError && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{formError}</div>}
        </form>
      </Modal>
    </div>
  );
}
