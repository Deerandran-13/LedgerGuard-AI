import { useCallback, useEffect, useState } from "react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { AuditLogRecord } from "../types";
import { formatDateTime } from "../utils/format";

export function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getAuditLogs();
      setLogs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load audit logs");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Audit Logs</h2>
        <p className="mt-1 text-sm text-slate-500">
          Immutable transaction history, document uploads, and human approval decisions.
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadLogs} />}

      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        {loading ? (
          <LoadingState label="Loading audit trail..." />
        ) : logs.length === 0 ? (
          <p className="py-12 text-center text-sm text-slate-400">
            No audit events recorded yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-medium">Action</th>
                  <th className="px-5 py-3 font-medium">Entity</th>
                  <th className="px-5 py-3 font-medium">Actor</th>
                  <th className="px-5 py-3 font-medium">Details</th>
                  <th className="px-5 py-3 font-medium">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3">
                      <StatusBadge value={log.action} />
                    </td>
                    <td className="px-5 py-3 text-slate-700">
                      {log.entity_type}{" "}
                      <span className="font-mono text-xs text-slate-400">
                        {log.entity_id.slice(0, 8)}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-slate-600">{log.actor_name}</td>
                    <td className="px-5 py-3 text-slate-600">{log.details ?? "—"}</td>
                    <td className="px-5 py-3 text-slate-500">{formatDateTime(log.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
