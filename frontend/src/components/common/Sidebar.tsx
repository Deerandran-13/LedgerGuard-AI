import {
  AlertTriangle,
  Building2,
  CheckSquare,
  FileUp,
  GitCompare,
  History,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import type { AuthUser, HealthStatus, PageKey } from "../../types";

interface SidebarProps {
  activePage: PageKey;
  onNavigate: (page: PageKey) => void;
  health: HealthStatus | null;
  healthLoading: boolean;
  healthError: string | null;
  user: AuthUser | null;
  onLogout: () => void;
}

const NAV_ITEMS: { key: PageKey; label: string; icon: typeof LayoutDashboard; roles?: string[] }[] = [
  { key: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { key: "documents", label: "Document Upload", icon: FileUp, roles: ["ADMIN", "FINANCE_MANAGER", "ACCOUNTANT"] },
  { key: "reconciliation", label: "Reconciliation", icon: GitCompare },
  { key: "suppliers", label: "Supplier Intelligence", icon: Building2 },
  { key: "intelligence", label: "Exposure & Priority", icon: ShieldAlert },
  { key: "agent", label: "Multi-Channel Agent", icon: MessageSquare },
  { key: "risk", label: "Risk Analysis", icon: AlertTriangle },
  { key: "approvals", label: "Approval Center", icon: CheckSquare },
  { key: "audit", label: "Audit Logs", icon: History },
];

export function Sidebar({
  activePage,
  onNavigate,
  health,
  healthLoading,
  healthError,
  user,
  onLogout,
}: SidebarProps) {
  const isHealthy = health?.status === "healthy" && health?.database === "connected";
  const userRole = (user?.role ?? "VIEWER").toUpperCase();
  const visibleItems = NAV_ITEMS.filter(
    (item) => !item.roles || item.roles.includes(userRole)
  );

  return (
    <aside className="flex w-64 shrink-0 flex-col border-r border-slate-200 bg-white">
      <div className="flex items-center gap-3 border-b border-slate-200 px-5 py-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600 text-white">
          <ShieldCheck className="h-5 w-5" />
        </div>
        <div>
          <h1 className="text-base font-semibold tracking-tight text-slate-900">
            LedgerGuard AI
          </h1>
          <p className="text-xs text-slate-500">MSME Risk &amp; Recon</p>
        </div>
      </div>

      <nav aria-label="Primary navigation" className="flex-1 space-y-1 p-3">
        {visibleItems.map((item) => {
          const Icon = item.icon;
          const active = activePage === item.key;
          return (
            <button
              key={item.key}
              type="button"
              onClick={() => onNavigate(item.key)}
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                active
                  ? "bg-blue-50 text-blue-700"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              <Icon className={`h-4 w-4 ${active ? "text-blue-600" : "text-slate-400"}`} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="border-t border-slate-200 p-4 space-y-3">
        {user && (
          <div className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs">
            <div className="min-w-0">
              <p className="truncate font-medium text-slate-800">{user.full_name}</p>
              <p className="text-[11px] font-medium text-blue-700">{user.role}</p>
            </div>
            <button
              type="button"
              onClick={onLogout}
              title="Sign out"
              className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-medium text-slate-700">API Health</span>
            <span className="inline-flex items-center gap-1.5 font-medium">
              <span
                className={`h-2 w-2 rounded-full ${
                  healthLoading
                    ? "bg-amber-400"
                    : isHealthy
                      ? "bg-emerald-500"
                      : "bg-rose-500"
                }`}
              />
              {healthLoading ? "Checking" : isHealthy ? "Online" : "Offline"}
            </span>
          </div>
          {health ? (
            <div className="mt-2 space-y-1 text-slate-500">
              <div className="flex justify-between">
                <span>Database</span>
                <span className="font-medium text-slate-700">{health.database}</span>
              </div>
              <div className="flex justify-between">
                <span>SIE Mode</span>
                <span className="font-medium text-cyan-700">{health.sie_mode}</span>
              </div>
            </div>
          ) : (
            healthError && (
              <p className="mt-1.5 text-rose-600">{healthError}</p>
            )
          )}
        </div>
      </div>
    </aside>
  );
}
