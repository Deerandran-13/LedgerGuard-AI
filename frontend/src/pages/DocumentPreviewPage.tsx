import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, ArrowLeft, CheckCircle2, Play, Save } from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { DocumentDetailRecord } from "../types";
import { formatBytes, formatDateTime, formatINR } from "../utils/format";

interface DocumentPreviewPageProps {
  documentId: string;
  onBack: () => void;
}

export function DocumentPreviewPage({ documentId, onBack }: DocumentPreviewPageProps) {
  const [detail, setDetail] = useState<DocumentDetailRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [processing, setProcessing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  // Editable correction state
  const [reviewerName, setReviewerName] = useState("finance_reviewer");
  const [supplierName, setSupplierName] = useState("");
  const [supplierGstin, setSupplierGstin] = useState("");
  const [docNumber, setDocNumber] = useState("");
  const [docDate, setDocDate] = useState("");
  const [grandTotal, setGrandTotal] = useState("");

  const syncFormFromDetail = useCallback((doc: DocumentDetailRecord) => {
    const data = doc.extraction?.extracted_data;
    if (!data) return;
    setSupplierName(data.supplier?.name ?? "");
    setSupplierGstin(data.supplier?.gstin ?? "");
    if (data.document_type === "SUPPLIER_INVOICE") {
      setDocNumber(data.invoice?.invoice_number ?? "");
      setDocDate(data.invoice?.invoice_date ?? "");
      setGrandTotal(data.totals?.grand_total ?? "");
    } else if (data.document_type === "PURCHASE_ORDER") {
      setDocNumber(data.purchase_order?.po_number ?? "");
      setDocDate(data.purchase_order?.order_date ?? "");
      setGrandTotal(data.totals?.grand_total ?? "");
    } else if (data.document_type === "GOODS_RECEIPT_NOTE") {
      setDocNumber(data.goods_receipt?.grn_number ?? "");
      setDocDate(data.goods_receipt?.receipt_date ?? "");
      setGrandTotal("");
    }
  }, []);

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getDocumentDetail(documentId);
      setDetail(data);
      syncFormFromDetail(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load document details");
    } finally {
      setLoading(false);
    }
  }, [documentId, syncFormFromDetail]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  async function handleRunExtraction(force = false) {
    setProcessing(true);
    setError(null);
    setSaveMessage(null);
    try {
      await api.processDocument(documentId, force);
      await loadDetail();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Extraction failed");
    } finally {
      setProcessing(false);
    }
  }

  async function handleSaveCorrection(e: React.FormEvent) {
    e.preventDefault();
    if (!detail?.extraction) return;
    setSaving(true);
    setError(null);
    setSaveMessage(null);

    const updatedPayload = structuredClone(detail.extraction.extracted_data);
    updatedPayload.supplier = {
      ...(updatedPayload.supplier ?? {}),
      name: supplierName.trim() || null,
      gstin: supplierGstin.trim().toUpperCase() || null,
    };

    if (updatedPayload.document_type === "SUPPLIER_INVOICE") {
      updatedPayload.invoice = {
        ...(updatedPayload.invoice ?? {}),
        invoice_number: docNumber.trim() || null,
        invoice_date: docDate.trim() || null,
      };
      updatedPayload.totals = {
        ...(updatedPayload.totals ?? {}),
        grand_total: grandTotal.trim() || null,
      };
    } else if (updatedPayload.document_type === "PURCHASE_ORDER") {
      updatedPayload.purchase_order = {
        ...(updatedPayload.purchase_order ?? {}),
        po_number: docNumber.trim() || null,
        order_date: docDate.trim() || null,
      };
      updatedPayload.totals = {
        ...(updatedPayload.totals ?? {}),
        grand_total: grandTotal.trim() || null,
      };
    } else if (updatedPayload.document_type === "GOODS_RECEIPT_NOTE") {
      updatedPayload.goods_receipt = {
        ...(updatedPayload.goods_receipt ?? {}),
        grn_number: docNumber.trim() || null,
        receipt_date: docDate.trim() || null,
      };
    }

    try {
      await api.correctDocumentExtraction(documentId, reviewerName, updatedPayload);
      setSaveMessage("Manual correction saved and recorded in audit trail.");
      await loadDetail();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save correction");
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <LoadingState label="Loading document intelligence preview..." />;
  if (error && !detail) return <ErrorBanner message={error} onRetry={loadDetail} />;
  if (!detail) return null;

  const extraction = detail.extraction;
  const uncertainSet = new Set(extraction?.uncertain_fields ?? []);
  const data = extraction?.extracted_data ?? {};
  const meta = data.extraction_metadata ?? {};
  const conflicts: Array<Record<string, any>> = Array.isArray(meta.conflicts) ? meta.conflicts : [];
  const sieEntities: Array<Record<string, any>> = Array.isArray(meta.sie_entities) ? meta.sie_entities : [];
  const items: Array<Record<string, any>> = Array.isArray(data.items) ? data.items : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back
          </button>
          <div>
            <h2 className="text-xl font-semibold text-slate-900">{detail.original_filename}</h2>
            <p className="text-xs text-slate-500">
              {detail.detected_mime_type ?? detail.content_type} • {formatBytes(detail.file_size_bytes)} • Uploaded {formatDateTime(detail.created_at)}
            </p>
          </div>
        </div>

        <button
          type="button"
          disabled={processing}
          onClick={() => handleRunExtraction(Boolean(extraction))}
          className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          <Play className="h-4 w-4" />
          {processing ? "Processing..." : extraction ? "Re-run Extraction" : "Run Extraction"}
        </button>
      </div>

      {error && <ErrorBanner message={error} />}
      {saveMessage && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          <span>{saveMessage}</span>
        </div>
      )}

      {!extraction ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          This document has not been processed yet. Click <strong>Run Extraction</strong> to run OCR and structured extraction.
        </div>
      ) : (
        <>
          {extraction.extraction_provider === "MOCK_SIE" ? (
            <div className="rounded-xl border border-cyan-200 bg-cyan-50 px-4 py-3 text-xs text-cyan-900">
              <strong>Development Mock Mode (MOCK_SIE):</strong> Extracted via local parser ({extraction.model_identifier}).
            </div>
          ) : (
            <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs text-blue-900 flex flex-wrap justify-between gap-2">
              <span>
                <strong>SIE Serverless ({extraction.extraction_provider}):</strong> Model{" "}
                <code className="font-mono">{meta.sie_model ?? extraction.model_identifier}</code>
              </span>
              {meta.sie_request_id && (
                <span>
                  Request ID: <code className="font-mono">{meta.sie_request_id}</code>
                </span>
              )}
            </div>
          )}

          {conflicts.length > 0 && (
            <div className="rounded-xl border border-rose-300 bg-rose-50 p-4 space-y-1.5">
              <div className="flex items-center gap-2 text-sm font-semibold text-rose-900">
                <AlertTriangle className="h-4 w-4 text-rose-600" />
                <span>Source Conflicts Detected ({conflicts.length})</span>
              </div>
              <ul className="list-disc pl-5 text-xs text-rose-800 space-y-0.5">
                {conflicts.map((c, idx) => (
                  <li key={idx}>
                    <strong>{c.field}:</strong> Deterministic parser = &ldquo;{String(c.deterministic)}&rdquo; vs SIE = &ldquo;{String(c.sie)}&rdquo;
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Detected Type</p>
              <div className="mt-1">
                <StatusBadge value={extraction.detected_category} />
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Status</p>
              <div className="mt-1">
                <StatusBadge value={extraction.processing_status} />
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">OCR Confidence</p>
              <p className="mt-1 text-sm font-semibold text-slate-900">
                {extraction.confidence_score !== null
                  ? `${(Number(extraction.confidence_score) * 100).toFixed(1)}%`
                  : "Unavailable (N/A)"}
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs text-slate-500">Processing Duration</p>
              <p className="mt-1 text-sm font-semibold text-slate-900">
                {extraction.processing_duration_ms} ms
              </p>
            </div>
          </div>

          {extraction.validation_errors.length > 0 && (
            <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 space-y-1.5">
              <div className="flex items-center gap-2 text-sm font-semibold text-amber-900">
                <AlertTriangle className="h-4 w-4 text-amber-600" />
                <span>Validation Warnings ({extraction.validation_errors.length})</span>
              </div>
              <ul className="list-disc pl-5 text-xs text-amber-800 space-y-0.5">
                {extraction.validation_errors.map((err, i) => (
                  <li key={i}>{err}</li>
                ))}
              </ul>
            </div>
          )}

          <form
            onSubmit={handleSaveCorrection}
            className="rounded-xl border border-slate-200 bg-white p-6 space-y-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Extracted Fields &amp; Manual Verification
                </h3>
                <p className="text-xs text-slate-500">
                  Amber-highlighted fields are missing or uncertain. Saving preserves the original extraction in the audit trail.
                </p>
              </div>
              {extraction.corrected_by && (
                <span className="text-xs text-cyan-700">
                  Last corrected by <strong>{extraction.corrected_by}</strong> on{" "}
                  {formatDateTime(extraction.corrected_at)}
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <div>
                <label className="block text-xs font-medium text-slate-600">Supplier Name</label>
                <input
                  type="text"
                  value={supplierName}
                  onChange={(e) => setSupplierName(e.target.value)}
                  className={`mt-1 w-full rounded-lg border px-3 py-1.5 text-sm ${
                    uncertainSet.has("supplier.name")
                      ? "border-amber-400 bg-amber-50"
                      : "border-slate-300"
                  }`}
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600">Supplier GSTIN</label>
                <input
                  type="text"
                  value={supplierGstin}
                  onChange={(e) => setSupplierGstin(e.target.value)}
                  className={`mt-1 w-full rounded-lg border px-3 py-1.5 text-sm font-mono ${
                    uncertainSet.has("supplier.gstin")
                      ? "border-amber-400 bg-amber-50"
                      : "border-slate-300"
                  }`}
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600">Document Number</label>
                <input
                  type="text"
                  value={docNumber}
                  onChange={(e) => setDocNumber(e.target.value)}
                  className={`mt-1 w-full rounded-lg border px-3 py-1.5 text-sm ${
                    uncertainSet.has("invoice.invoice_number") ||
                    uncertainSet.has("purchase_order.po_number") ||
                    uncertainSet.has("goods_receipt.grn_number")
                      ? "border-amber-400 bg-amber-50"
                      : "border-slate-300"
                  }`}
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600">Document Date (YYYY-MM-DD)</label>
                <input
                  type="text"
                  value={docDate}
                  onChange={(e) => setDocDate(e.target.value)}
                  className={`mt-1 w-full rounded-lg border px-3 py-1.5 text-sm ${
                    uncertainSet.has("invoice.invoice_date")
                      ? "border-amber-400 bg-amber-50"
                      : "border-slate-300"
                  }`}
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600">Grand Total (INR)</label>
                <input
                  type="text"
                  value={grandTotal}
                  onChange={(e) => setGrandTotal(e.target.value)}
                  className={`mt-1 w-full rounded-lg border px-3 py-1.5 text-sm ${
                    uncertainSet.has("totals.grand_total")
                      ? "border-amber-400 bg-amber-50"
                      : "border-slate-300"
                  }`}
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600">Reviewer Identifier</label>
                <input
                  type="text"
                  value={reviewerName}
                  onChange={(e) => setReviewerName(e.target.value)}
                  required
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" />
                {saving ? "Saving..." : "Save Verified Corrections"}
              </button>
            </div>
          </form>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-900">Tax &amp; Totals Breakdown</h3>
              <dl className="mt-3 space-y-2 text-sm">
                <div className="flex justify-between">
                  <dt className="text-slate-500">Subtotal</dt>
                  <dd className="font-medium text-slate-900">
                    {data.totals?.subtotal != null ? formatINR(data.totals.subtotal) : "—"}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-slate-500">Total Tax</dt>
                  <dd className="font-medium text-slate-900">
                    {data.totals?.total_tax != null ? formatINR(data.totals.total_tax) : "—"}
                  </dd>
                </div>
                <div className="flex justify-between border-t border-slate-100 pt-2">
                  <dt className="font-semibold text-slate-700">Grand Total</dt>
                  <dd className="font-semibold text-slate-900">
                    {data.totals?.grand_total != null ? formatINR(data.totals.grand_total) : "—"}
                  </dd>
                </div>
              </dl>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                Line Items ({items.length})
              </h3>
              {items.length === 0 ? (
                <p className="mt-3 text-xs text-slate-400">
                  No line items extracted.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100 text-xs">
                  {items.map((item, idx) => (
                    <li key={idx} className="flex justify-between py-2">
                      <span>{item.description ?? "Unnamed item"}</span>
                      <span className="font-medium">
                        {item.total != null ? formatINR(item.total) : "—"}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          {sieEntities.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                SIE NER Entities ({sieEntities.length})
              </h3>
              <div className="mt-3 flex flex-wrap gap-2">
                {sieEntities.map((ent, idx) => (
                  <span
                    key={idx}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs"
                  >
                    <span className="font-medium text-blue-700">{ent.label}:</span>
                    <span className="text-slate-800">{ent.text}</span>
                    {ent.score != null && (
                      <span className="text-slate-400">({(Number(ent.score) * 100).toFixed(0)}%)</span>
                    )}
                  </span>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
