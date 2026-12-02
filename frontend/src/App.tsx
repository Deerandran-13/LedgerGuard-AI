import { useState } from "react";
import { Sidebar } from "./components/common/Sidebar";
import { useHealth } from "./hooks/useHealth";
import { ApprovalCenterPage } from "./pages/ApprovalCenterPage";
import { AuditLogsPage } from "./pages/AuditLogsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DocumentUploadPage } from "./pages/DocumentUploadPage";
import { ReconciliationPage } from "./pages/ReconciliationPage";
import { RiskAnalysisPage } from "./pages/RiskAnalysisPage";
import type { PageKey } from "./types";

export function App() {
  const [activePage, setActivePage] = useState<PageKey>("dashboard");
  const { health, loading: healthLoading, error: healthError } = useHealth();

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        activePage={activePage}
        onNavigate={setActivePage}
        health={health}
        healthLoading={healthLoading}
        healthError={healthError}
      />

      <div className="flex flex-1 flex-col min-w-0">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span className="font-medium text-slate-700">Workspace:</span>
            <span>Indian MSME Financial Verification</span>
          </div>
          <div className="text-xs text-slate-500">
            {health ? (
              <span>
                Connected to <strong className="text-slate-700">{health.service}</strong> v
                {health.version}
              </span>
            ) : (
              <span className="text-rose-600">Backend disconnected</span>
            )}
          </div>
        </header>

        <main className="flex-1 p-6">
          {activePage === "dashboard" && <DashboardPage />}
          {activePage === "documents" && <DocumentUploadPage />}
          {activePage === "reconciliation" && <ReconciliationPage />}
          {activePage === "risk" && <RiskAnalysisPage />}
          {activePage === "approvals" && <ApprovalCenterPage />}
          {activePage === "audit" && <AuditLogsPage />}
        </main>
      </div>
    </div>
  );
}

export default App;
