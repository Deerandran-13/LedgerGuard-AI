import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CopyCheck,
  Download,
  Eye,
  IndianRupee,
  ListOrdered,
} from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { DuplicateFinding, FinancialExposure, PriorityItem } from "../types";
import { formatINR } from "../utils/format";

const REPORT_TYPES = [
  { value: "reconciliation_summary", label: "Reconciliation Summary" },
  { value: "discrepancy_report", label: "Discrepancy Report" },
  { value: "supplier_analysis", label: "Supplier Analysis" },
  { value: "financial_exposure", label: "Potential Financial Exposure Report" },
  { value: "duplicate_invoices", label: "Duplicate Invoice Findings" },
  { value: "approval_history", label: "Approval History" },
];

const PRIORITY_STYLES: Record<string, string> = {
  CRITICAL: "border-rose-300 bg-rose-50 text-rose-800",
  HIGH: "border-amber-300 bg-amber-50 text-amber-800",
  MEDIUM: "border-cyan-300 bg-cyan-50 text-cyan-800",
  LOW: "border-slate-200 bg-slate-50 text-slate-700",
};

export function FinancialIntelligencePage({
  onOpenReconciliation,
}: {
  onOpenReconciliation: (reconciliationId: string) => void;
}) {
  const [exposure, setExposure] = useState<FinancialExposure | null>(null);
  const [duplicates, setDuplicates] = useState<DuplicateFinding[]>([]);
  const [priorities, setPriorities] = useState<PriorityItem[]>([]);
  const [reportType, setReportType] = useState("financial_exposure");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [exporting, setExporting] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadIntelligence = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const range = {
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      };
      const [exp, dups, prios] = await Promise.all([
        api.getFinancialExposure(range),
        api.getDuplicateInvoices(),
        api.getReviewPriorities(range),
      ]);
      setExposure(exp);
      setDuplicates(dups);
      setPriorities(prios);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load financial intelligence");
    } finally {
      setLoading(false);
    }
  }, [startDate, endDate]);

  useEffect(() => {
    void loadIntelligence();
  }, [loadIntelligence]);

  async function handleExportCsv() {
    setExporting(true);
    setError(null);
    try {
      const { blob, filename } = await api.downloadFinancialReportCsv(reportType, {
        start_date: startDate || undefined,
        end_date: endDate || undefined,
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to export report");
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">
            Financial Exposure, Duplicates &amp; Prioritization
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Evidence-based duplicate detection, non-double-counted exposure, deterministic review priority, and CSV reports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <input
            type="date"
            aria-label="Start date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-700"
          />
          <span className="text-slate-400">to</span>
          <input
            type="date"
            aria-label="End date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-slate-700"
          />
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadIntelligence} />}

      {loading ? (
        <LoadingState label="Analyzing financial exposure and duplicate signals..." />
      ) : (
        <>
          {exposure && (
            <section className="space-y-4">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-xl border border-amber-200 bg-white p-4">
                  <div className="flex items-center justify-between text-xs font-medium text-amber-700">
                    <span>Potential Exposure (Unreviewed)</span>
                    <IndianRupee className="h-4 w-4" />
                  </div>
                  <p className="mt-2 text-xl font-semibold text-slate-900">
                    {formatINR(exposure.potential_exposure)}
                  </p>
                </div>
                <div className="rounded-xl border border-rose-200 bg-white p-4">
                  <div className="flex items-center justify-between text-xs font-medium text-rose-700">
                    <span>Human-Confirmed Discrepancy</span>
                    <AlertTriangle className="h-4 w-4" />
                  </div>
                  <p className="mt-2 text-xl font-semibold text-slate-900">
                    {formatINR(exposure.human_confirmed_discrepancy)}
                  </p>
                </div>
                <div className="rounded-xl border border-emerald-200 bg-white p-4">
                  <div className="flex items-center justify-between text-xs font-medium text-emerald-700">
                    <span>Approved Correction</span>
                    <IndianRupee className="h-4 w-4" />
                  </div>
                  <p className="mt-2 text-xl font-semibold text-slate-900">
                    {formatINR(exposure.approved_correction_amount)}
                  </p>
                </div>
                <div className="rounded-xl border border-blue-200 bg-white p-4">
                  <div className="flex items-center justify-between text-xs font-medium text-blue-700">
                    <span>Total Supported Exposure</span>
                    <IndianRupee className="h-4 w-4" />
                  </div>
                  <p className="mt-2 text-xl font-semibold text-slate-900">
                    {formatINR(exposure.total_supported_exposure)}
                  </p>
                </div>
              </div>

              <div className="rounded-lg border border-blue-100 bg-blue-50 px-4 py-2.5 text-xs text-blue-900">
                {exposure.methodology_note}
              </div>
            </section>
          )}

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
              <div className="flex items-center gap-2">
                <CopyCheck className="h-4 w-4 text-blue-600" />
                <h3 className="text-sm font-semibold text-slate-900">
                  Duplicate Invoice Evidence ({duplicates.length})
                </h3>
              </div>
              {duplicates.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-400">
                  No duplicate invoice signals detected in this organization.
                </p>
              ) : (
                <div className="space-y-3 max-h-80 overflow-y-auto">
                  {duplicates.map((dup) => (
                    <div
                      key={dup.pair_key}
                      className="rounded-lg border border-amber-200 bg-amber-50/70 p-3 text-xs space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-900">
                          {dup.supplier_name ?? "Supplier"} •{" "}
                          {dup.primary_invoice_number ?? dup.primary_filename} vs{" "}
                          {dup.duplicate_invoice_number ?? dup.duplicate_filename}
                        </span>
                        <span className="rounded-full bg-amber-200 px-2 py-0.5 font-semibold text-amber-950">
                          {dup.confidence_category} ({dup.signal_score}%)
                        </span>
                      </div>
                      <ul className="list-disc pl-4 text-slate-700 space-y-0.5">
                        {dup.reasons.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
              <div className="flex items-center gap-2">
                <ListOrdered className="h-4 w-4 text-cyan-600" />
                <h3 className="text-sm font-semibold text-slate-900">
                  Explainable Review Prioritization ({priorities.length})
                </h3>
              </div>
              {priorities.length === 0 ? (
                <p className="py-6 text-center text-xs text-slate-400">
                  No reconciliations available for prioritization.
                </p>
              ) : (
                <div className="space-y-2.5 max-h-80 overflow-y-auto">
                  {priorities.map((p) => (
                    <div
                      key={p.reconciliation_id}
                      className="rounded-lg border border-slate-200 p-3 text-xs space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span
                            className={`rounded border px-2 py-0.5 font-semibold ${
                              PRIORITY_STYLES[p.priority_level] ?? PRIORITY_STYLES.LOW
                            }`}
                          >
                            {p.priority_level}
                          </span>
                          <span className="font-medium text-slate-900">
                            {p.supplier_name ?? "Supplier"}
                          </span>
                          {p.invoice_number && (
                            <span className="font-mono text-slate-500">{p.invoice_number}</span>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => onOpenReconciliation(p.reconciliation_id)}
                          className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-0.5 font-medium text-blue-700 hover:bg-blue-50"
                        >
                          <Eye className="h-3 w-3" />
                          Inspect
                        </button>
                      </div>
                      <div className="flex items-center gap-2 text-slate-600">
                        <StatusBadge value={p.outcome} />
                        <span>Exposure: {formatINR(p.discrepancy_amount)}</span>
                      </div>
                      <p className="text-slate-600">{p.reasons.join(" ")}</p>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Downloadable Financial Intelligence Reports (CSV)
                </h3>
                <p className="text-xs text-slate-500">
                  Organization-scoped exports with UTC generation timestamp, INR formatting, and reconciliation IDs.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Report type"
                  value={reportType}
                  onChange={(e) => setReportType(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                >
                  {REPORT_TYPES.map((rt) => (
                    <option key={rt.value} value={rt.value}>
                      {rt.label}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={exporting}
                  onClick={handleExportCsv}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  <Download className="h-4 w-4" />
                  {exporting ? "Exporting..." : "Export CSV"}
                </button>
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
