import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { api } from "./lib/api";
import { AppSessionProvider } from "./lib/demoContext";
import type { UserProfile } from "./types/api";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { Ec2Page } from "./pages/Ec2Page";
import { S3Page } from "./pages/S3Page";
import { EbsPage } from "./pages/EbsPage";
import { RdsPage } from "./pages/RdsPage";
import { LambdaPage } from "./pages/LambdaPage";
import { CostAnalysisPage } from "./pages/CostAnalysisPage";
import { UtilizationPage } from "./pages/UtilizationPage";
import { RecommendationsPage } from "./pages/RecommendationsPage";
import { SimulatorPage } from "./pages/SimulatorPage";
import { BudgetsPage } from "./pages/BudgetsPage";
import { ConnectAwsPage } from "./pages/ConnectAwsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { AdminDashboardPage } from "./pages/AdminDashboardPage";
import { LoadingState } from "./components/StatusPrimitives";

export default function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);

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
      <div className="flex min-h-screen items-center justify-center bg-[#0b0e14] p-6">
        <div className="w-full max-w-sm">
          <LoadingState label="Verifying CloudPulse V2 session..." />
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <LoginPage
        onSuccess={() => {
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
    setUser(null);
  };

  return (
    <AppSessionProvider user={user} refreshUser={loadSession}>
      <BrowserRouter>
        <Layout onLogout={handleLogout}>
          <Routes>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/ec2" element={<Ec2Page />} />
            <Route path="/s3" element={<S3Page />} />
            <Route path="/ebs" element={<EbsPage />} />
            <Route path="/rds" element={<RdsPage />} />
            <Route path="/lambda" element={<LambdaPage />} />
            <Route path="/costs" element={<CostAnalysisPage />} />
            <Route path="/utilization" element={<UtilizationPage />} />
            <Route path="/recommendations" element={<RecommendationsPage />} />
            <Route path="/simulator" element={<SimulatorPage />} />
            <Route path="/budgets" element={<BudgetsPage />} />
            <Route path="/connect-aws" element={<ConnectAwsPage />} />
            <Route path="/settings" element={<SettingsPage onAccountDeleted={() => setUser(null)} />} />
            {user.role === "admin" && <Route path="/admin" element={<AdminDashboardPage />} />}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Layout>
      </BrowserRouter>
    </AppSessionProvider>
  );
}
