import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { Database, Lock, Mail, ShieldCheck, User as UserIcon } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { errorMessage } from "../api/client";

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("DataMesh@123");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password);
      navigate("/");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden flex-col justify-between bg-ink-900 p-12 text-white lg:flex">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-brand-600 p-2">
            <Database className="h-6 w-6" />
          </div>
          <span className="text-lg font-bold">DataMesh One</span>
        </div>
        <div>
          <h1 className="max-w-md text-4xl font-bold leading-tight">
            Govern, profile and trace every dataset in one place.
          </h1>
          <p className="mt-4 max-w-md text-sm leading-relaxed text-slate-300">
            Connect your warehouses, catalogue schemas, run profiling and quality checks, build pipelines,
            and follow real lineage from source to curated output.
          </p>
          <div className="mt-8 grid grid-cols-2 gap-4 text-sm text-slate-300">
            <div className="rounded-xl border border-white/10 bg-white/5 p-4">
              <ShieldCheck className="mb-2 h-5 w-5 text-brand-300" />
              Role-based governance and audit trails
            </div>
            <div className="rounded-xl border border-white/10 bg-white/5 p-4">
              <Database className="mb-2 h-5 w-5 text-brand-300" />
              Real PostgreSQL, MySQL, file and API connectors
            </div>
          </div>
        </div>
        <p className="text-xs text-slate-400">© {new Date().getFullYear()} DataMesh One. Enterprise data governance platform.</p>
      </div>

      <div className="flex items-center justify-center bg-slate-50 p-6">
        <div className="w-full max-w-md">
          <div className="mb-8 flex items-center gap-3 lg:hidden">
            <div className="rounded-xl bg-brand-600 p-2 text-white">
              <Database className="h-5 w-5" />
            </div>
            <span className="text-lg font-bold text-slate-900">DataMesh One</span>
          </div>
          <h2 className="text-2xl font-bold text-slate-900">Sign in</h2>
          <p className="mt-1 text-sm text-slate-500">Use your organization credentials to continue.</p>
          <form onSubmit={submit} className="mt-6 space-y-4">
            <label className="block">
              <span className="label">Username or email</span>
              <div className="relative">
                <UserIcon className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input className="input pl-9" value={username} onChange={(e) => setUsername(e.target.value)} required />
              </div>
            </label>
            <label className="block">
              <span className="label">Password</span>
              <div className="relative">
                <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  className="input pl-9"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>
            </label>
            {error && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
            <button className="btn-primary w-full" disabled={busy}>
              {busy ? "Signing in…" : "Sign in"}
            </button>
          </form>
          <div className="mt-4 rounded-xl border border-slate-200 bg-white p-3 text-xs text-slate-500">
            <p className="font-semibold text-slate-700">Demo accounts</p>
            <p className="mt-1">
              Password <code className="rounded bg-slate-100 px-1">DataMesh@123</code> — try{" "}
              <button className="font-semibold text-brand-600 underline" onClick={() => { setUsername("admin"); setPassword("DataMesh@123"); }}>
                admin
              </button>
              , governance, engineer, analyst, owner, auditor or viewer.
            </p>
          </div>
          <p className="mt-6 text-center text-sm text-slate-500">
            New organization?{" "}
            <Link to="/register" className="font-semibold text-brand-600 hover:underline">
              Create an account
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
