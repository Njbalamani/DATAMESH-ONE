import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Database, Mail, Building2, Lock } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { errorMessage } from "../api/client";

function slugify(value: string) {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 60);
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    organization_name: "",
    organization_slug: "",
    full_name: "",
    username: "",
    email: "",
    password: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const update = (key: string, value: string) => {
    setForm((prev) => {
      const next = { ...prev, [key]: value };
      if (key === "organization_name" && !prev.organization_slug) next.organization_slug = slugify(value);
      return next;
    });
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(form);
      navigate("/");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
      <div className="w-full max-w-xl">
        <div className="mb-6 flex items-center gap-3">
          <div className="rounded-xl bg-brand-600 p-2 text-white">
            <Database className="h-5 w-5" />
          </div>
          <span className="text-lg font-bold text-slate-900">DataMesh One</span>
        </div>
        <div className="card p-6">
          <h1 className="text-2xl font-bold text-slate-900">Create your organization</h1>
          <p className="mt-1 text-sm text-slate-500">
            The first user becomes the organization super administrator with full platform access.
          </p>
          <form onSubmit={submit} className="mt-6 grid gap-4 sm:grid-cols-2">
            <label className="block sm:col-span-2">
              <span className="label">Organization name</span>
              <div className="relative">
                <Building2 className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input className="input pl-9" value={form.organization_name} onChange={(e) => update("organization_name", e.target.value)} required />
              </div>
            </label>
            <label className="block">
              <span className="label">Organization slug</span>
              <input className="input" value={form.organization_slug} onChange={(e) => update("organization_slug", e.target.value)} required />
            </label>
            <label className="block">
              <span className="label">Full name</span>
              <input className="input" value={form.full_name} onChange={(e) => update("full_name", e.target.value)} required />
            </label>
            <label className="block">
              <span className="label">Username</span>
              <input className="input" value={form.username} onChange={(e) => update("username", e.target.value)} required />
            </label>
            <label className="block">
              <span className="label">Email</span>
              <div className="relative">
                <Mail className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input className="input pl-9" type="email" value={form.email} onChange={(e) => update("email", e.target.value)} required />
              </div>
            </label>
            <label className="block sm:col-span-2">
              <span className="label">Password</span>
              <div className="relative">
                <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  className="input pl-9"
                  type="password"
                  minLength={8}
                  value={form.password}
                  onChange={(e) => update("password", e.target.value)}
                  required
                />
              </div>
            </label>
            {error && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700 sm:col-span-2">{error}</div>}
            <div className="sm:col-span-2">
              <button className="btn-primary w-full" disabled={busy}>
                {busy ? "Creating…" : "Create organization"}
              </button>
            </div>
          </form>
          <p className="mt-4 text-center text-sm text-slate-500">
            Already registered?{" "}
            <Link to="/login" className="font-semibold text-brand-600 hover:underline">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
