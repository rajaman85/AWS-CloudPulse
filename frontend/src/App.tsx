import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { api, getStoredToken, setStoredToken } from "./lib/api";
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
import { SettingsPage } from "./pages/SettingsPage";
import { LoadingState } from "./components/StatusPrimitives";

export default function App() {
  const [username, setUsername] = useState<string | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setCheckingAuth(false);
      return;
    }
    api
      .me()
      .then((user) => setUsername(user.username))
      .catch(() => {
        setStoredToken(null);
        setUsername(null);
      })
      .finally(() => setCheckingAuth(false));
  }, []);

  if (checkingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#0b0e14] p-6">
        <div className="w-full max-w-sm">
          <LoadingState label="Verifying CloudPulse session..." />
        </div>
      </div>
    );
  }

  if (!username) {
    return <LoginPage onSuccess={(u) => setUsername(u)} />;
  }

  return (
    <BrowserRouter>
      <Layout
        username={username}
        onLogout={() => {
          setStoredToken(null);
          setUsername(null);
        }}
      >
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
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}
