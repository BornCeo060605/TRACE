import React, { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppLayout } from "@/layouts/AppLayout";
import { api, getStoredToken, setStoredToken } from "@/services/api";
import type { UserInfo } from "@/types/trace";

import { LoginPage } from "@/pages/Login/LoginPage";
import { LandingPage } from "@/pages/Landing/LandingPage";
import { DashboardPage } from "@/pages/Dashboard/DashboardPage";
import { AgentRegistryPage } from "@/pages/AgentRegistry/AgentRegistryPage";
import { AgentOnboardingPage } from "@/pages/AgentOnboarding/AgentOnboardingPage";
import { IntegrationsPage } from "@/pages/Integrations/IntegrationsPage";
import { ToolManagerPage } from "@/pages/ToolManager/ToolManagerPage";
import { PolicyManagementPage } from "@/pages/PolicyManagement/PolicyManagementPage";
import { SecurityMonitorPage } from "@/pages/SecurityMonitor/SecurityMonitorPage";
import { ApprovalCenterPage } from "@/pages/ApprovalCenter/ApprovalCenterPage";
import { ThreatInvestigationPage } from "@/pages/ThreatInvestigation/ThreatInvestigationPage";
import { RedTeamLabPage } from "@/pages/RedTeamLab/RedTeamLabPage";
import { AgentPlaygroundPage } from "@/pages/AgentPlayground/AgentPlaygroundPage";
import { AnalyticsPage } from "@/pages/Analytics/AnalyticsPage";
import { SettingsPage } from "@/pages/Settings/SettingsPage";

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
      <div className="flex min-h-screen items-center justify-center bg-[#09090b] text-sm text-slate-400">
        Initializing TRACE Security Console...
      </div>
    );
  }

  if (!user) {
    if (showLanding) {
      return <LandingPage onEnterConsole={() => setShowLanding(false)} />;
    }
    return (
      <LoginPage
        onAuthenticated={(u) => setUser(u)}
        onBackToLanding={() => setShowLanding(true)}
      />
    );
  }

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppLayout
          user={user}
          onLogout={() => {
            setStoredToken(null);
            setUser(null);
          }}
        >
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
        </AppLayout>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
