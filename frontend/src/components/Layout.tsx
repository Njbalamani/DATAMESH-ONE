import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3,
  Bell,
  Database,
  FileText,
  FolderTree,
  Gauge,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Menu,
  ScrollText,
  ShieldCheck,
  Users,
  Workflow,
  BadgeCheck,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { initials } from "../utils/format";

const GROUPS = [
  {
    label: "Observe",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard },
      { to: "/analytics", label: "Analytics", icon: BarChart3 },
      { to: "/reports", label: "Reports", icon: FileText },
      { to: "/alerts", label: "Alerts", icon: Bell },
      { to: "/audit", label: "Audit Trail", icon: ScrollText },
    ],
  },
  {
    label: "Data",
    items: [
      { to: "/sources", label: "Data Sources", icon: Database },
      { to: "/catalog", label: "Catalog", icon: FolderTree },
      { to: "/profiling", label: "Profiling", icon: Gauge },
      { to: "/quality", label: "Quality", icon: BadgeCheck },
      { to: "/lineage", label: "Lineage", icon: GitBranch },
      { to: "/pipelines", label: "Pipelines", icon: Workflow },
    ],
  },
  {
    label: "Govern",
    items: [
      { to: "/governance", label: "Governance", icon: ShieldCheck },
      { to: "/users", label: "Users & Roles", icon: Users },
    ],
  },
];

const TITLES: Record<string, string> = {
  "/": "Dashboard",
  "/analytics": "Analytics",
  "/reports": "Reports",
  "/alerts": "Alerts",
  "/audit": "Audit Trail",
  "/sources": "Data Sources",
  "/catalog": "Data Catalog",
  "/profiling": "Data Profiling",
  "/quality": "Data Quality",
  "/lineage": "Lineage",
  "/pipelines": "Pipelines",
  "/governance": "Governance",
  "/users": "Users & Roles",
};

function titleFor(pathname: string) {
  if (pathname.startsWith("/catalog/")) return "Dataset Detail";
  return TITLES[pathname] || "DataMesh One";
}

export function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);

  const doLogout = async () => {
    await logout();
    navigate("/login");
  };

  const sidebar = (
    <div className="flex h-full flex-col bg-ink-900 text-slate-200">
      <div className="flex items-center gap-3 px-5 py-5">
        <div className="rounded-xl bg-brand-600 p-2 text-white">
          <Database className="h-5 w-5" />
        </div>
        <div>
          <p className="text-sm font-bold text-white">DataMesh One</p>
          <p className="text-[11px] text-slate-400">{user?.organization_name || "Enterprise"}</p>
        </div>
      </div>
      <nav className="flex-1 space-y-5 overflow-y-auto px-3 pb-4">
        {GROUPS.map((group) => (
          <div key={group.label}>
            <p className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-widest text-slate-500">{group.label}</p>
            <div className="space-y-1">
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                        isActive ? "bg-brand-600 text-white" : "text-slate-300 hover:bg-white/5 hover:text-white"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>
      <div className="border-t border-white/10 p-3">
        <div className="flex items-center gap-3 rounded-lg px-2 py-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-600 text-xs font-bold text-white">
            {initials(user?.display_name || user?.username)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold text-white">{user?.display_name || user?.username}</p>
            <p className="truncate text-[11px] text-slate-400">{user?.role_name || "Member"}</p>
          </div>
          <button onClick={doLogout} title="Sign out" className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white">
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      <div className="hidden w-64 shrink-0 lg:block">{sidebar}</div>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="w-64">{sidebar}</div>
          <div className="flex-1 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-8">
          <div className="flex items-center gap-3">
            <button className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden" onClick={() => setMobileOpen(true)}>
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <p className="text-sm font-semibold text-slate-900">{titleFor(location.pathname)}</p>
              <p className="text-xs text-slate-400">DataMesh One control plane</p>
            </div>
          </div>
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span className="hidden rounded-full bg-emerald-50 px-2 py-1 font-semibold text-emerald-700 ring-1 ring-emerald-200 sm:inline">
              Live API
            </span>
            <span className="hidden sm:inline">{user?.email}</span>
          </div>
        </header>
        <main className="min-w-0 flex-1 overflow-y-auto p-4 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
