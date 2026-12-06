import { Suspense, lazy, useEffect, useState } from "react";
import { LoadingState } from "./components/common/LoadingState";
import { Sidebar } from "./components/common/Sidebar";
import { useHealth } from "./hooks/useHealth";
import { LoginPage } from "./pages/LoginPage";
import { api, getStoredToken, setStoredToken } from "./services/api";
import type { AuthOrganization, AuthUser, PageKey } from "./types";

const ApprovalCenterPage = lazy(() =>
  import("./pages/ApprovalCenterPage").then((m) => ({ default: m.ApprovalCenterPage }))
);
const AuditLogsPage = lazy(() =>
  import("./pages/AuditLogsPage").then((m) => ({ default: m.AuditLogsPage }))
);
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage }))
);
const DocumentPreviewPage = lazy(() =>
  import("./pages/DocumentPreviewPage").then((m) => ({ default: m.DocumentPreviewPage }))
);
const DocumentUploadPage = lazy(() =>
  import("./pages/DocumentUploadPage").then((m) => ({ default: m.DocumentUploadPage }))
);
const ReconciliationPage = lazy(() =>
  import("./pages/ReconciliationPage").then((m) => ({ default: m.ReconciliationPage }))
);
const RiskAnalysisPage = lazy(() =>
  import("./pages/RiskAnalysisPage").then((m) => ({ default: m.RiskAnalysisPage }))
);
const SuppliersPage = lazy(() =>
  import("./pages/SuppliersPage").then((m) => ({ default: m.SuppliersPage }))
);
const FinancialIntelligencePage = lazy(() =>
  import("./pages/FinancialIntelligencePage").then((m) => ({
    default: m.FinancialIntelligencePage,
  }))
);
const AgentWorkspacePage = lazy(() =>
  import("./pages/AgentWorkspacePage").then((m) => ({
    default: m.AgentWorkspacePage,
  }))
);

export function App() {
  const [activePage, setActivePage] = useState<PageKey>("dashboard");
  const [selectedDocumentId, setSelectedDocumentId] = useState<string | null>(null);
  const [selectedReconciliationId, setSelectedReconciliationId] = useState<string | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [organization, setOrganization] = useState<AuthOrganization | null>(null);
  const [authChecking, setAuthChecking] = useState<boolean>(() => Boolean(getStoredToken()));

  const { health, loading: healthLoading, error: healthError } = useHealth();

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setAuthChecking(false);
      return;
    }
    api
      .getMe()
      .then((me) => setUser(me))
      .catch(() => {
        setStoredToken(null);
        setUser(null);
      })
      .finally(() => setAuthChecking(false));
  }, []);

  function handleLogout() {
    setStoredToken(null);
    setUser(null);
    setOrganization(null);
    setActivePage("dashboard");
  }

  function handleSelectDocument(documentId: string) {
    setSelectedDocumentId(documentId);
    setActivePage("document-preview");
  }

  function handleOpenReconciliation(reconciliationId: string) {
    setSelectedReconciliationId(reconciliationId);
    setActivePage("reconciliation");
  }

  if (authChecking) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
        <LoadingState label="Restoring session..." />
      </div>
    );
  }

  if (!user) {
    return (
      <LoginPage
        onAuthenticated={(authUser, org) => {
          setUser(authUser);
          setOrganization(org);
        }}
      />
    );
  }

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        activePage={activePage === "document-preview" ? "documents" : activePage}
        onNavigate={(page) => setActivePage(page)}
        health={health}
        healthLoading={healthLoading}
        healthError={healthError}
        user={user}
        onLogout={handleLogout}
      />

      <div className="flex flex-1 flex-col min-w-0">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span className="font-medium text-slate-700">Organization:</span>
            <span>{organization?.name ?? "MSME Workspace"}</span>
            <span className="rounded bg-blue-50 px-1.5 py-0.5 font-medium text-blue-700">
              {user.role}
            </span>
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
          <Suspense fallback={<LoadingState label="Loading workspace..." />}>
            {activePage === "dashboard" && <DashboardPage />}
            {activePage === "documents" && (
              <DocumentUploadPage onSelectDocument={handleSelectDocument} />
            )}
            {activePage === "document-preview" && selectedDocumentId && (
              <DocumentPreviewPage
                documentId={selectedDocumentId}
                onBack={() => setActivePage("documents")}
              />
            )}
            {activePage === "reconciliation" && (
              <ReconciliationPage
                userRole={user.role}
                initialReconciliationId={selectedReconciliationId}
              />
            )}
            {activePage === "suppliers" && (
              <SuppliersPage onOpenReconciliation={handleOpenReconciliation} />
            )}
            {activePage === "intelligence" && (
              <FinancialIntelligencePage onOpenReconciliation={handleOpenReconciliation} />
            )}
            {activePage === "agent" && (
              <AgentWorkspacePage
                userRole={user.role}
                onOpenReconciliation={handleOpenReconciliation}
              />
            )}
            {activePage === "risk" && <RiskAnalysisPage />}
            {activePage === "approvals" && (
              <ApprovalCenterPage
                userRole={user.role}
                onInspectReconciliation={handleOpenReconciliation}
              />
            )}
            {activePage === "audit" && <AuditLogsPage />}
          </Suspense>
        </main>
      </div>
    </div>
  );
}

export default App;
