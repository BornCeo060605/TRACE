import React, { Suspense, lazy, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppLayout } from "@/layouts/AppLayout";
import { api, getStoredToken, setStoredToken } from "@/services/api";
import type { UserInfo } from "@/types/trace";

const LoginPage = lazy(() =>
  import("@/pages/Login/LoginPage").then((m) => ({ default: m.LoginPage }))
);
const LandingPage = lazy(() =>
  import("@/pages/Landing/LandingPage").then((m) => ({ default: m.LandingPage }))
);
const DashboardPage = lazy(() =>
  import("@/pages/Dashboard/DashboardPage").then((m) => ({ default: m.DashboardPage }))
);
const AgentRegistryPage = lazy(() =>
  import("@/pages/AgentRegistry/AgentRegistryPage").then((m) => ({ default: m.AgentRegistryPage }))
);
const AgentOnboardingPage = lazy(() =>
  import("@/pages/AgentOnboarding/AgentOnboardingPage").then((m) => ({
    default: m.AgentOnboardingPage,
  }))
);
const IntegrationsPage = lazy(() =>
  import("@/pages/Integrations/IntegrationsPage").then((m) => ({ default: m.IntegrationsPage }))
);
const ToolManagerPage = lazy(() =>
  import("@/pages/ToolManager/ToolManagerPage").then((m) => ({ default: m.ToolManagerPage }))
);
const PolicyManagementPage = lazy(() =>
  import("@/pages/PolicyManagement/PolicyManagementPage").then((m) => ({
    default: m.PolicyManagementPage,
  }))
);
const SecurityMonitorPage = lazy(() =>
  import("@/pages/SecurityMonitor/SecurityMonitorPage").then((m) => ({
    default: m.SecurityMonitorPage,
  }))
);
const ApprovalCenterPage = lazy(() =>
  import("@/pages/ApprovalCenter/ApprovalCenterPage").then((m) => ({
    default: m.ApprovalCenterPage,
  }))
);
const ThreatInvestigationPage = lazy(() =>
  import("@/pages/ThreatInvestigation/ThreatInvestigationPage").then((m) => ({
    default: m.ThreatInvestigationPage,
  }))
);
const RedTeamLabPage = lazy(() =>
  import("@/pages/RedTeamLab/RedTeamLabPage").then((m) => ({ default: m.RedTeamLabPage }))
);
const AgentPlaygroundPage = lazy(() =>
  import("@/pages/AgentPlayground/AgentPlaygroundPage").then((m) => ({
    default: m.AgentPlaygroundPage,
  }))
);
const AnalyticsPage = lazy(() =>
  import("@/pages/Analytics/AnalyticsPage").then((m) => ({ default: m.AnalyticsPage }))
);
const SettingsPage = lazy(() =>
  import("@/pages/Settings/SettingsPage").then((m) => ({ default: m.SettingsPage }))
);

function RouteLoadingFallback() {
  return (
    <div className="flex min-h-[240px] items-center justify-center bg-[#F4F8FF] text-xs font-medium text-sky-700">
      Loading TRACE workspace view...
    </div>
  );
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 5000,
    },
  },
});

export function App() {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [checking, setChecking] = useState(true);
  const [showLanding, setShowLanding] = useState(true);

  useEffect(() => {
    const handleUnauth = () => setUser(null);
    window.addEventListener("trace:unauthorized", handleUnauth);

    const token = getStoredToken();
    if (!token) {
      setChecking(false);
      return () => window.removeEventListener("trace:unauthorized", handleUnauth);
    }
    api
      .me()
      .then((u) => setUser(u))
      .catch(() => {
        setStoredToken(null);
        setUser(null);
      })
      .finally(() => setChecking(false));

    return () => window.removeEventListener("trace:unauthorized", handleUnauth);
  }, []);

  if (checking) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F4F8FF] text-sm font-medium text-sky-700">
        Initializing TRACE Security Console...
      </div>
    );
  }

  if (!user) {
    return (
      <Suspense fallback={<RouteLoadingFallback />}>
        {showLanding ? (
          <LandingPage onEnterConsole={() => setShowLanding(false)} />
        ) : (
          <LoginPage
            onAuthenticated={(u) => setUser(u)}
            onBackToLanding={() => setShowLanding(true)}
          />
        )}
      </Suspense>
    );
  }

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppLayout
          user={user}
          onLogout={() => {
            api.logout().catch(() => undefined);
            setStoredToken(null);
            setUser(null);
          }}
        >
          <Suspense fallback={<RouteLoadingFallback />}>
            <Routes>
              <Route path="/" element={<DashboardPage />} />
              <Route path="/agents" element={<AgentRegistryPage />} />
              <Route path="/onboarding" element={<AgentOnboardingPage />} />
              <Route path="/integrations" element={<IntegrationsPage />} />
              <Route path="/tools" element={<ToolManagerPage />} />
              <Route path="/policies" element={<PolicyManagementPage />} />
              <Route path="/monitor" element={<SecurityMonitorPage />} />
              <Route path="/approvals" element={<ApprovalCenterPage />} />
              <Route path="/threats" element={<ThreatInvestigationPage />} />
              <Route path="/redteam" element={<RedTeamLabPage />} />
              <Route path="/playground" element={<AgentPlaygroundPage />} />
              <Route path="/analytics" element={<AnalyticsPage />} />
              <Route path="/settings" element={<SettingsPage user={user} />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </AppLayout>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
