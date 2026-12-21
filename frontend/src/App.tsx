import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { api } from "./lib/api";
import { AppSessionProvider } from "./lib/demoContext";
import type { UserProfile } from "./types/api";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ResourceDiscoveryPage } from "./pages/ResourceDiscoveryPage";
import { CostAnalysisPage } from "./pages/CostAnalysisPage";
import { UtilizationPage } from "./pages/UtilizationPage";
import { RecommendationsPage } from "./pages/RecommendationsPage";
import { SimulatorPage } from "./pages/SimulatorPage";
import { BudgetsPage } from "./pages/BudgetsPage";
import { ArchitectureTwinPage } from "./pages/ArchitectureTwinPage";
import { BillDetectivePage } from "./pages/BillDetectivePage";
import { ConnectAwsPage } from "./pages/ConnectAwsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { AdminDashboardPage } from "./pages/AdminDashboardPage";
import { LoadingState } from "./components/StatusPrimitives";

export default function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [stsDraft, setStsDraft] = useState<{ roleArn: string; externalId: string; region: string } | null>(null);

  const loadSession = async () => {
    try {
      const profile = await api.me();
      setUser(profile);
    } catch {
      setUser(null);
    } finally {
      setCheckingAuth(false);
    }
  };

  useEffect(() => {
    loadSession();
  }, []);

  if (checkingAuth) {
    return (
      <div className="nb-dots-charcoal flex min-h-screen items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <LoadingState label="VERIFYING CLOUDPULSE SESSION..." />
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <LoginPage
        onSuccess={(draft) => {
          setStsDraft(draft || null);
          setCheckingAuth(true);
          loadSession();
        }}
      />
    );
  }

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    sessionStorage.removeItem("cloudpulse_demo_mode");
    setStsDraft(null);
    setUser(null);
  };

  return (
    <AppSessionProvider user={user} refreshUser={loadSession}>
      <BrowserRouter>
        <Layout onLogout={handleLogout}>
          <Routes>
            <Route path="/" element={<Navigate to={stsDraft ? "/connect-aws" : "/dashboard"} replace />} />
            <Route path="/dashboard" element={<OverviewPage />} />
            <Route path="/resources" element={<ResourceDiscoveryPage />} />
            <Route path="/ec2" element={<ResourceDiscoveryPage initialTab="ec2" />} />
            <Route path="/s3" element={<ResourceDiscoveryPage initialTab="s3" />} />
            <Route path="/ebs" element={<ResourceDiscoveryPage initialTab="ebs" />} />
            <Route path="/rds" element={<ResourceDiscoveryPage initialTab="rds" />} />
            <Route path="/lambda" element={<ResourceDiscoveryPage initialTab="lambda" />} />
            <Route path="/costs" element={<CostAnalysisPage />} />
            <Route path="/utilization" element={<UtilizationPage />} />
            <Route path="/recommendations" element={<RecommendationsPage />} />
            <Route path="/simulator" element={<SimulatorPage />} />
            <Route path="/architecture-twin" element={<ArchitectureTwinPage />} />
            <Route path="/bill-detective" element={<BillDetectivePage />} />
            <Route path="/budgets" element={<BudgetsPage />} />
            <Route path="/connect-aws" element={<ConnectAwsPage initialDraft={stsDraft} />} />
            <Route path="/settings" element={<SettingsPage onAccountDeleted={() => setUser(null)} />} />
            {user.role === "admin" && <Route path="/admin" element={<AdminDashboardPage />} />}
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </Layout>
      </BrowserRouter>
    </AppSessionProvider>
  );
}
