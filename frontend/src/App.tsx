import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { useAuth } from "./context/AuthContext";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { DashboardPage } from "./pages/DashboardPage";
import { SourcesPage } from "./pages/SourcesPage";
import { CatalogPage } from "./pages/CatalogPage";
import { DatasetDetailPage } from "./pages/DatasetDetailPage";
import { ProfilingPage } from "./pages/ProfilingPage";
import { QualityPage } from "./pages/QualityPage";
import { LineagePage } from "./pages/LineagePage";
import { PipelinesPage } from "./pages/PipelinesPage";
import { GovernancePage } from "./pages/GovernancePage";
import { AlertsPage } from "./pages/AlertsPage";
import { AuditPage } from "./pages/AuditPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { ReportsPage } from "./pages/ReportsPage";
import { UsersPage } from "./pages/UsersPage";

function ProtectedRoute() {
  const { user, ready } = useAuth();
  if (!ready) {
    return (
      <div className="flex h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Initializing DataMesh One…
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <Outlet />;
}

function NotFound() {
  return (
    <div className="flex flex-col items-center justify-center py-24 text-center">
      <p className="text-5xl font-bold text-slate-300">404</p>
      <p className="mt-2 text-sm text-slate-500">This page does not exist.</p>
      <a href="/" className="btn-primary mt-4">Back to dashboard</a>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<Layout />}>
          <Route index element={<DashboardPage />} />
          <Route path="/sources" element={<SourcesPage />} />
          <Route path="/catalog" element={<CatalogPage />} />
          <Route path="/catalog/:id" element={<DatasetDetailPage />} />
          <Route path="/profiling" element={<ProfilingPage />} />
          <Route path="/quality" element={<QualityPage />} />
          <Route path="/lineage" element={<LineagePage />} />
          <Route path="/pipelines" element={<PipelinesPage />} />
          <Route path="/governance" element={<GovernancePage />} />
          <Route path="/alerts" element={<AlertsPage />} />
          <Route path="/audit" element={<AuditPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/users" element={<UsersPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Route>
    </Routes>
  );
}
