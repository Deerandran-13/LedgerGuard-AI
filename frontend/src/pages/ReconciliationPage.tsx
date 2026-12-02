import { useCallback, useEffect, useState } from "react";
import { Play } from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { ReconciliationRecord } from "../types";
import { formatDateTime, formatINR } from "../utils/format";

export function ReconciliationPage() {
  const [records, setRecords] = useState<ReconciliationRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [runMessage, setRunMessage] = useState<string | null>(null);

  const loadReconciliations = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getReconciliations();
      setRecords(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reconciliations");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadReconciliations();
  }, [loadReconciliations]);

  async function handleRunMatching() {
    setRunning(true);
    setError(null);
    setRunMessage(null);
    try {
      const res = await api.runReconciliation();
      setRunMessage(`Processed ${res.processed_count} pending invoice(s).`);
      await loadReconciliations();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run reconciliation");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Three-Way Reconciliation</h2>
          <p className="mt-1 text-sm text-slate-500">
            Compare Purchase Orders, Goods Receipt Notes, and Supplier GST Invoices.
          </p>
        </div>

        <button
          type="button"
          onClick={handleRunMatching}
          disabled={running}
          className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50 transition-colors"
        >
          <Play className="h-4 w-4" />
          {running ? "Running Match..." : "Run Three-Way Match"}
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadReconciliations} />}
      {runMessage && (
        <div className="rounded-lg border border-cyan-200 bg-cyan-50 px-4 py-2.5 text-sm text-cyan-800">
          {runMessage}
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
        {loading ? (
          <LoadingState label="Loading reconciliation records..." />
        ) : records.length === 0 ? (
          <p className="py-12 text-center text-sm text-slate-400">
            No reconciliation records found.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-medium">Invoice ID</th>
                  <th className="px-5 py-3 font-medium">PO Amount</th>
                  <th className="px-5 py-3 font-medium">Invoice Amount</th>
                  <th className="px-5 py-3 font-medium">Discrepancy</th>
                  <th className="px-5 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 font-medium">Risk</th>
                  <th className="px-5 py-3 font-medium">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {records.map((rec) => (
                  <tr key={rec.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3 font-mono text-xs text-slate-700">
                      {rec.invoice_id.slice(0, 8)}…
                    </td>
                    <td className="px-5 py-3 text-slate-700">{formatINR(rec.po_total_amount)}</td>
                    <td className="px-5 py-3 font-medium text-slate-900">
                      {formatINR(rec.invoice_total_amount)}
                    </td>
                    <td className="px-5 py-3 font-medium text-rose-700">
                      {formatINR(rec.discrepancy_amount)}
                    </td>
                    <td className="px-5 py-3">
                      <StatusBadge value={rec.status} />
                    </td>
                    <td className="px-5 py-3">
                      <StatusBadge value={rec.risk_level} />
                    </td>
                    <td className="px-5 py-3 text-slate-500">{formatDateTime(rec.updated_at)}</td>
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
