import { useCallback, useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { ReconciliationRecord } from "../types";
import { formatINR } from "../utils/format";

export function RiskAnalysisPage() {
  const [records, setRecords] = useState<ReconciliationRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadRisks = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getReconciliations();
      setRecords(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load risk analysis");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadRisks();
  }, [loadRisks]);

  const discrepancies = records.flatMap((rec) =>
    rec.discrepancies.map((d) => ({ ...d, risk_level: rec.risk_level, risk_score: rec.risk_score }))
  );

  const duplicateCount = discrepancies.filter((d) => d.category === "duplicate_invoice").length;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Risk Analysis</h2>
        <p className="mt-1 text-sm text-slate-500">
          Financial discrepancies, duplicate invoice warnings, and risk severity classifications.
        </p>
      </div>

      {duplicateCount > 0 && (
        <div className="flex items-center gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <AlertTriangle className="h-5 w-5 shrink-0 text-amber-600" />
          <span>
            <strong>Duplicate Invoice Alert:</strong> {duplicateCount} potential duplicate invoice
            finding(s) detected and held for human review.
          </span>
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={loadRisks} />}

      {loading ? (
        <LoadingState label="Analyzing financial discrepancies..." />
      ) : discrepancies.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white py-12 text-center text-sm text-slate-400">
          No discrepancies or risk warnings detected.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {discrepancies.map((item) => (
            <div
              key={item.id}
              className="rounded-xl border border-slate-200 bg-white p-5 space-y-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <StatusBadge value={item.severity} />
                  <span className="text-sm font-semibold text-slate-900">
                    {item.category.replace(/_/g, " ")}
                  </span>
                </div>
                <span className="text-sm font-semibold text-rose-700">
                  Variance: {formatINR(item.variance_amount)}
                </span>
              </div>
              <p className="text-sm text-slate-600">{item.explanation}</p>
              <div className="flex flex-wrap gap-6 pt-1 text-xs text-slate-500">
                <span>
                  Expected: <strong className="text-slate-700">{item.expected_value ?? "—"}</strong>
                </span>
                <span>
                  Actual: <strong className="text-slate-700">{item.actual_value ?? "—"}</strong>
                </span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
