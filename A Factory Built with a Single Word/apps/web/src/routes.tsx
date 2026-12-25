import { lazy, Suspense, useEffect } from 'react';
import { Route, Routes } from 'react-router-dom';
import { Spin } from 'antd';
import { MainLayout } from '@/layouts/MainLayout';
import { ConsoleLayout } from '@/layouts/ConsoleLayout';
import { RequireAuth } from '@/components/RequireAuth';

const Login = lazy(() => import('@/pages/Login'));
const Register = lazy(() => import('@/pages/Login/Register'));
const ForgotPassword = lazy(() => import('@/pages/ForgotPassword'));
const Home = lazy(() => import('@/pages/Home'));
const Simulation = lazy(() => import('@/pages/Simulation'));
const OrdersPage = lazy(() => import('@/pages/Orders'));
const AlertsPage = lazy(() => import('@/pages/Alerts'));
const DashboardPage = lazy(() => import('@/pages/Dashboard'));
const Evolution = lazy(() => import('@/pages/Evolution'));
const Report = lazy(() => import('@/pages/Report'));
const Resource = lazy(() => import('@/pages/Resource'));
const Orchestration = lazy(() => import('@/pages/Orchestration'));
const Editor = lazy(() => import('@/pages/Editor'));
const Requirement = lazy(() => import('@/pages/Requirement'));
const Help = lazy(() => import('@/pages/Help'));
const ProjectsPage = lazy(() => import('@/pages/Projects'));
const SearchPage = lazy(() => import('@/pages/Search'));
const NotificationsPage = lazy(() => import('@/pages/Notifications'));
const AuditLogsPage = lazy(() => import('@/pages/AuditLogs'));
const NotFoundPage = lazy(() => import('@/pages/NotFound'));
const ProfilePage = lazy(() => import('@/pages/Account/Profile'));
const SettingsPage = lazy(() => import('@/pages/Account/Settings'));
const PreferencesPage = lazy(() => import('@/pages/Account/Preferences'));
const AccountLayout = lazy(() => import('@/pages/Account/AccountLayout'));

function PageLoading() {
  return (
    <div className="app-page-loading" role="status" aria-live="polite">
      <Spin size="large" />
      <span>正在加载页面…</span>
    </div>
  );
}

export function AppRoutes() {
  // Prefetch frequently visited route chunks during browser idle time so tab switching feels instant
  useEffect(() => {
    const win = window as Window & {
      requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => number;
      cancelIdleCallback?: (id: number) => void;
    };
    const load = () => {
      void import('@/pages/Home');
      void import('@/pages/Resource');
      void import('@/pages/Projects');
      void import('@/pages/Dashboard');
      void import('@/pages/Orders');
      void import('@/pages/Report');
      void import('@/pages/Evolution');
      void import('@/pages/Simulation');
    };
    if (win.requestIdleCallback) {
      const id = win.requestIdleCallback(load, { timeout: 1500 });
      return () => win.cancelIdleCallback?.(id);
    }
    const timer = window.setTimeout(load, 800);
    return () => window.clearTimeout(timer);
  }, []);

  return (
    <Suspense fallback={<PageLoading />}>
      <Routes>
        <Route path="/login" element={<RequireAuth><Login /></RequireAuth>} />
        <Route path="/register" element={<RequireAuth><Register /></RequireAuth>} />
        <Route path="/forgot-password" element={<RequireAuth><ForgotPassword /></RequireAuth>} />

        <Route path="/" element={<RequireAuth><MainLayout><Home /></MainLayout></RequireAuth>} />
        <Route path="/help" element={<RequireAuth><MainLayout><Help /></MainLayout></RequireAuth>} />
        <Route path="/projects" element={<RequireAuth><MainLayout variant="wide"><ProjectsPage /></MainLayout></RequireAuth>} />
        <Route path="/projects/:projectId" element={<RequireAuth><MainLayout variant="wide"><ProjectsPage /></MainLayout></RequireAuth>} />
        <Route path="/search" element={<RequireAuth><MainLayout><SearchPage /></MainLayout></RequireAuth>} />
        <Route path="/notifications" element={<RequireAuth><MainLayout variant="wide"><NotificationsPage /></MainLayout></RequireAuth>} />
        <Route path="/audit-logs" element={<RequireAuth><MainLayout variant="wide"><AuditLogsPage /></MainLayout></RequireAuth>} />

        <Route path="/account" element={<RequireAuth><MainLayout variant="wide"><AccountLayout /></MainLayout></RequireAuth>}>
          <Route index element={<ProfilePage />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="preferences" element={<PreferencesPage />} />
        </Route>

        <Route element={<RequireAuth><ConsoleLayout /></RequireAuth>}>
          <Route path="/simulation" element={<Simulation />} />
          <Route path="/simulation/tasks" element={<Simulation />} />
          <Route path="/simulation/devices" element={<Simulation />} />
          <Route path="/simulation/orders" element={<Simulation />} />
          <Route path="/simulation/agents" element={<Simulation />} />
          <Route path="/simulation/alerts" element={<Simulation />} />
          <Route path="/simulation/dashboard" element={<Simulation />} />
          <Route path="/simulation/settings" element={<Simulation />} />
        </Route>

        <Route path="/evolution" element={<RequireAuth><MainLayout variant="wide"><Evolution /></MainLayout></RequireAuth>} />
        <Route path="/report" element={<RequireAuth><MainLayout variant="wide"><Report /></MainLayout></RequireAuth>} />
        <Route path="/resource" element={<RequireAuth><MainLayout variant="wide"><Resource /></MainLayout></RequireAuth>} />
        <Route path="/orchestration" element={<RequireAuth><MainLayout variant="wide"><Orchestration /></MainLayout></RequireAuth>} />
        <Route path="/editor" element={<RequireAuth><MainLayout variant="wide"><Editor /></MainLayout></RequireAuth>} />
        <Route path="/requirement" element={<RequireAuth><MainLayout variant="wide"><Requirement /></MainLayout></RequireAuth>} />

        <Route path="/orders" element={<RequireAuth><MainLayout variant="wide"><OrdersPage /></MainLayout></RequireAuth>} />
        <Route path="/alerts" element={<RequireAuth><MainLayout variant="wide"><AlertsPage /></MainLayout></RequireAuth>} />
        <Route path="/dashboard" element={<RequireAuth><MainLayout variant="wide"><DashboardPage /></MainLayout></RequireAuth>} />

        <Route path="*" element={<RequireAuth><MainLayout><NotFoundPage /></MainLayout></RequireAuth>} />
      </Routes>
    </Suspense>
  );
}
