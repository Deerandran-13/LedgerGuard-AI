import { useEffect, useState } from "react";
import { LoadingState } from "./components/common/LoadingState";
import { Sidebar } from "./components/common/Sidebar";
import { useHealth } from "./hooks/useHealth";
import { ApprovalCenterPage } from "./pages/ApprovalCenterPage";
import { AuditLogsPage } from "./pages/AuditLogsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DocumentPreviewPage } from "./pages/DocumentPreviewPage";
import { DocumentUploadPage } from "./pages/DocumentUploadPage";
import { LoginPage } from "./pages/LoginPage";
import { ReconciliationPage } from "./pages/ReconciliationPage";
import { RiskAnalysisPage } from "./pages/RiskAnalysisPage";
import { api, getStoredToken, setStoredToken } from "./services/api";
import type { AuthOrganization, AuthUser, PageKey } from "./types";

export function App() {
  const [activePage, setActivePage] = useState<PageKey>("dashboard");
  const [selectedDocumentId, setSelectedDocumentId] = useState<string | null>(null);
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
          {activePage === "reconciliation" && <ReconciliationPage userRole={user.role} />}
          {activePage === "risk" && <RiskAnalysisPage />}
          {activePage === "approvals" && <ApprovalCenterPage />}
          {activePage === "audit" && <AuditLogsPage />}
        </main>
      </div>
    </div>
  );
}

export default App;
