import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Check, GitCompare, Play, Sparkles, X } from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { DocumentRecord, ReconciliationRecord } from "../types";
import { formatDateTime, formatINR } from "../utils/format";

export function ReconciliationPage({
  userRole = "VIEWER",
  initialReconciliationId = null,
}: {
  userRole?: string;
  initialReconciliationId?: string | null;
}) {
  const [records, setRecords] = useState<ReconciliationRecord[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(initialReconciliationId);

  const [poDocId, setPoDocId] = useState("");
  const [grnDocId, setGrnDocId] = useState("");
  const [invDocId, setInvDocId] = useState("");

  const [reviewNotes, setReviewNotes] = useState("");
  const [reviewing, setReviewing] = useState(false);

  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [runMessage, setRunMessage] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [recs, docs] = await Promise.all([api.getReconciliations(), api.getDocuments()]);
      setRecords(recs);
      setDocuments(docs);
      if (recs.length > 0 && !selectedId) {
        setSelectedId(recs[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reconciliation workspace");
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleRunThreeWay() {
    setRunning(true);
    setError(null);
    setRunMessage(null);
    try {
      const payload =
        poDocId || grnDocId || invDocId
          ? {
              po_document_id: poDocId || undefined,
              grn_document_id: grnDocId || undefined,
              invoice_document_id: invDocId || undefined,
              use_sie: true,
            }
          : {};
      const res = await api.runReconciliation(payload);
      setRunMessage(`Processed ${res.processed_count} reconciliation(s).`);
      if (res.reconciliations.length > 0) {
        setSelectedId(res.reconciliations[0].id);
      }
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run reconciliation");
    } finally {
      setRunning(false);
    }
  }

  async function handleReview(decision: "approved" | "rejected" | "needs_more_info") {
    if (!selectedId) return;
    setReviewing(true);
    setError(null);
    try {
      await api.reviewReconciliation(selectedId, "authenticated_reviewer", decision, reviewNotes);
      setReviewNotes("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit review");
    } finally {
      setReviewing(false);
    }
  }

  const canReview = ["ADMIN", "FINANCE_MANAGER"].includes(userRole.toUpperCase());
  const canRun = ["ADMIN", "FINANCE_MANAGER", "ACCOUNTANT"].includes(userRole.toUpperCase());
  const processedDocs = documents.filter((d) =>
    ["completed", "needs_review", "corrected"].includes(d.extraction_status)
  );
  const selectedRec = records.find((r) => r.id === selectedId) ?? records[0] ?? null;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Three-Way Reconciliation Workspace</h2>
        <p className="mt-1 text-sm text-slate-500">
          Compare Purchase Orders, Goods Receipt Notes, and Supplier GST Invoices using SIE semantic matching and deterministic Decimal validation.
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <GitCompare className="h-4 w-4 text-blue-600" />
          <span>Select Processed Documents for Three-Way Match</span>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-600">Purchase Order (PO)</label>
            <select
              value={poDocId}
              onChange={(e) => setPoDocId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">— Optional / None —</option>
              {processedDocs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename} ({d.category})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Goods Receipt Note (GRN)</label>
            <select
              value={grnDocId}
              onChange={(e) => setGrnDocId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">— Optional / None —</option>
              {processedDocs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename} ({d.category})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600">Supplier GST Invoice</label>
            <select
              value={invDocId}
              onChange={(e) => setInvDocId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="">— Select Invoice (or run pending batch) —</option>
              {processedDocs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_filename} ({d.category})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-slate-500">
            SIE proposes semantic product matches; Python Decimal arithmetic verifies all quantities, prices, and GST totals.
          </p>
          <button
            type="button"
            onClick={handleRunThreeWay}
            disabled={running || !canRun}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {running ? "Running Three-Way Match..." : "Run Three-Way Match"}
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadData} />}
      {runMessage && (
        <div className="rounded-lg border border-cyan-200 bg-cyan-50 px-4 py-2.5 text-sm text-cyan-800">
          {runMessage}
        </div>
      )}

      {loading ? (
        <LoadingState label="Loading reconciliation records..." />
      ) : records.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white py-12 text-center text-sm text-slate-400">
          No reconciliation records found. Select processed documents or run pending batch matching above.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
            <div className="border-b border-slate-200 px-4 py-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
              Reconciliation Runs ({records.length})
            </div>
            <div className="divide-y divide-slate-100 max-h-[540px] overflow-y-auto">
              {records.map((rec) => (
                <button
                  key={rec.id}
                  type="button"
                  onClick={() => setSelectedId(rec.id)}
                  className={`w-full text-left px-4 py-3 transition-colors ${
                    selectedRec?.id === rec.id ? "bg-blue-50" : "hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <StatusBadge value={rec.outcome || rec.status} />
                    <StatusBadge value={rec.risk_level} />
                  </div>
                  <div className="mt-1.5 flex justify-between text-xs text-slate-700">
                    <span>Inv: {formatINR(rec.invoice_total_amount)}</span>
                    <span className="text-rose-700">Diff: {formatINR(rec.discrepancy_amount)}</span>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">
                    {formatDateTime(rec.created_at)}
                  </p>
                </button>
              ))}
            </div>
          </div>

          {selectedRec && (
            <div className="lg:col-span-2 space-y-5">
              <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <StatusBadge value={selectedRec.outcome || selectedRec.status} />
                      <StatusBadge value={selectedRec.risk_level} />
                    </div>
                    <p className="mt-1.5 text-sm text-slate-700">{selectedRec.summary}</p>
                  </div>
                  <div className="text-right text-xs text-slate-500">
                    <div>PO Total: <strong className="text-slate-800">{formatINR(selectedRec.po_total_amount)}</strong></div>
                    <div>Invoice Total: <strong className="text-slate-800">{formatINR(selectedRec.invoice_total_amount)}</strong></div>
                    <div>Discrepancy: <strong className="text-rose-700">{formatINR(selectedRec.discrepancy_amount)}</strong></div>
                  </div>
                </div>

                {selectedRec.sie_provider && (
                  <div className="flex flex-wrap items-center gap-3 rounded-lg border border-blue-100 bg-blue-50 px-3 py-2 text-xs text-blue-900">
                    <Sparkles className="h-3.5 w-3.5 text-blue-600" />
                    <span>
                      <strong>AI Semantic Engine:</strong> {selectedRec.sie_provider}
                      {selectedRec.sie_embed_model ? ` • Embed: ${selectedRec.sie_embed_model}` : ""}
                      {selectedRec.sie_rerank_model ? ` • Rerank: ${selectedRec.sie_rerank_model}` : ""}
                    </span>
                  </div>
                )}

                <div className="overflow-x-auto">
                  <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Three-Document Summary Comparison
                  </h4>
                  <table className="w-full text-left text-xs border border-slate-100 rounded-lg overflow-hidden">
                    <thead className="bg-slate-50 text-slate-500">
                      <tr>
                        <th className="px-3 py-2">Field</th>
                        <th className="px-3 py-2">Purchase Order</th>
                        <th className="px-3 py-2">Goods Receipt Note</th>
                        <th className="px-3 py-2">Supplier Invoice</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      <tr>
                        <td className="px-3 py-2 font-medium text-slate-600">Document File</td>
                        <td className="px-3 py-2 text-slate-800">
                          {documents.find((doc) => doc.id === selectedRec.po_document_id)?.original_filename ??
                            (selectedRec.po_document_id ? `${selectedRec.po_document_id.slice(0, 8)}...` : "Not linked")}
                        </td>
                        <td className="px-3 py-2 text-slate-800">
                          {documents.find((doc) => doc.id === selectedRec.grn_document_id)?.original_filename ??
                            (selectedRec.grn_document_id ? `${selectedRec.grn_document_id.slice(0, 8)}...` : "Not linked")}
                        </td>
                        <td className="px-3 py-2 text-slate-800 font-medium">
                          {documents.find((doc) => doc.id === selectedRec.invoice_document_id)?.original_filename ??
                            (selectedRec.invoice_document_id ? `${selectedRec.invoice_document_id.slice(0, 8)}...` : "Not linked")}
                        </td>
                      </tr>
                      <tr>
                        <td className="px-3 py-2 font-medium text-slate-600">Total Amount</td>
                        <td className="px-3 py-2 text-slate-800">{formatINR(selectedRec.po_total_amount)}</td>
                        <td className="px-3 py-2 text-slate-500">Quantity Verified</td>
                        <td className="px-3 py-2 font-semibold text-slate-900">
                          {formatINR(selectedRec.invoice_total_amount)}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>

                {selectedRec.line_item_matches && selectedRec.line_item_matches.length > 0 && (
                  <div className="overflow-x-auto">
                    <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Line-Item Comparison (PO vs GRN vs Invoice)
                    </h4>
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-3 py-2">Product / Match</th>
                          <th className="px-3 py-2">PO Qty</th>
                          <th className="px-3 py-2">GRN Qty</th>
                          <th className="px-3 py-2">Inv Qty</th>
                          <th className="px-3 py-2">Price (PO/Inv)</th>
                          <th className="px-3 py-2">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {selectedRec.line_item_matches.map((m, i) => (
                          <tr key={i}>
                            <td className="px-3 py-2">
                              <div className="font-medium text-slate-800">
                                {m.invoice_description ?? "—"}
                              </div>
                              <div className="text-[11px] text-slate-500">
                                {m.match_method} ({m.semantic_score.toFixed(2)}) — {m.explanation}
                              </div>
                            </td>
                            <td className="px-3 py-2">{m.po_quantity ?? "—"}</td>
                            <td className="px-3 py-2">{m.grn_quantity ?? "—"}</td>
                            <td className="px-3 py-2 font-medium">{m.invoice_quantity ?? "—"}</td>
                            <td className="px-3 py-2">
                              {m.po_unit_price ?? "—"} / {m.invoice_unit_price ?? "—"}
                            </td>
                            <td className="px-3 py-2">
                              <StatusBadge value={m.status} />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {selectedRec.discrepancies.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Deterministic Financial Discrepancies ({selectedRec.discrepancies.length})
                    </h4>
                    {selectedRec.discrepancies.map((d) => (
                      <div
                        key={d.id}
                        className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2">
                            <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                            <StatusBadge value={d.severity} />
                            <span className="font-semibold text-slate-800">
                              {d.category.replace(/_/g, " ")}
                            </span>
                          </div>
                          <span className="font-semibold text-rose-700">
                            {formatINR(d.variance_amount)}
                          </span>
                        </div>
                        <p className="text-slate-700">{d.explanation}</p>
                        {(d.expected_value || d.actual_value || (d.source_references && Object.keys(d.source_references).length > 0)) && (
                          <div className="mt-1.5 flex flex-wrap gap-2 text-[11px] text-slate-600">
                            {d.expected_value && (
                              <span className="rounded bg-white/80 px-2 py-0.5 border border-amber-200">
                                Expected: <strong>{d.expected_value}</strong>
                              </span>
                            )}
                            {d.actual_value && (
                              <span className="rounded bg-white/80 px-2 py-0.5 border border-amber-200">
                                Actual: <strong>{d.actual_value}</strong>
                              </span>
                            )}
                            {d.source_references &&
                              Object.entries(d.source_references).map(([refKey, refVal]) => (
                                <span
                                  key={refKey}
                                  className="rounded bg-white/80 px-2 py-0.5 border border-amber-200"
                                >
                                  {refKey.replace(/_/g, " ")}: <strong>{String(refVal)}</strong>
                                </span>
                              ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {selectedRec.risk_explanation && (
                  <div className="rounded-lg border border-cyan-200 bg-cyan-50 p-4 text-xs space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-cyan-950">
                        Risk Explanation ({selectedRec.risk_explanation.provider})
                      </span>
                      <span className="text-cyan-700">
                        {selectedRec.risk_explanation.model_identifier ?? "Deterministic"} •{" "}
                        {selectedRec.risk_explanation.duration_ms} ms
                      </span>
                    </div>
                    <p className="text-cyan-900">{selectedRec.risk_explanation.summary}</p>
                    {selectedRec.risk_explanation.manual_verification_steps.length > 0 && (
                      <ul className="list-disc pl-4 text-cyan-900 space-y-0.5">
                        {selectedRec.risk_explanation.manual_verification_steps.map((s, idx) => (
                          <li key={idx}>{s}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}

                <div className="border-t border-slate-200 pt-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Human Review Decision (No Auto-Payment)
                    </h4>
                    {selectedRec.review_decision && (
                      <StatusBadge value={selectedRec.review_decision} />
                    )}
                  </div>
                  {selectedRec.reviewed_by && (
                    <p className="text-xs text-slate-500">
                      Reviewed by <strong>{selectedRec.reviewed_by}</strong> on{" "}
                      {formatDateTime(selectedRec.reviewed_at)}
                      {selectedRec.review_notes ? ` — "${selectedRec.review_notes}"` : ""}
                    </p>
                  )}
                  {!canReview ? (
                    <p className="text-xs text-slate-500">
                      Only <strong>FINANCE_MANAGER</strong> or <strong>ADMIN</strong> roles can approve or reject reconciliations.
                    </p>
                  ) : (
                    <div className="flex flex-col gap-2 sm:flex-row">
                      <input
                        type="text"
                        value={reviewNotes}
                        onChange={(e) => setReviewNotes(e.target.value)}
                        placeholder="Review notes"
                        className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                      />
                      <button
                        type="button"
                        disabled={reviewing || Boolean(selectedRec.review_decision && ["approved", "rejected"].includes(selectedRec.review_decision))}
                        onClick={() => handleReview("approved")}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Approve
                      </button>
                      <button
                        type="button"
                        disabled={reviewing || Boolean(selectedRec.review_decision && ["approved", "rejected"].includes(selectedRec.review_decision))}
                        onClick={() => handleReview("rejected")}
                        className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-700 disabled:opacity-50"
                      >
                        <X className="h-3.5 w-3.5" />
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
