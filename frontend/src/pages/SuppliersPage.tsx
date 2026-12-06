import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Building2, Info } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { SupplierDetail, SupplierIntelligence } from "../types";
import { formatDateTime, formatINR } from "../utils/format";

type SortKey = "value" | "discrepancies" | "pending" | "recent";

interface SuppliersPageProps {
  onOpenReconciliation: (reconciliationId: string) => void;
}

export function SuppliersPage({ onOpenReconciliation }: SuppliersPageProps) {
  const [sortBy, setSortBy] = useState<SortKey>("value");
  const [suppliers, setSuppliers] = useState<SupplierIntelligence[]>([]);
  const [detail, setDetail] = useState<SupplierDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSuppliers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getSupplierIntelligence(sortBy);
      setSuppliers(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load supplier intelligence");
    } finally {
      setLoading(false);
    }
  }, [sortBy]);

  useEffect(() => {
    void loadSuppliers();
  }, [loadSuppliers]);

  async function openDetail(supplierKey: string) {
    setDetailLoading(true);
    setError(null);
    try {
      const d = await api.getSupplierDetail(supplierKey);
      setDetail(d);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load supplier detail");
    } finally {
      setDetailLoading(false);
    }
  }

  if (detailLoading) return <LoadingState label="Loading supplier history..." />;

  if (detail) {
    const s = detail.summary;
    return (
      <div className="space-y-6">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setDetail(null)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All Suppliers
          </button>
          <div>
            <h2 className="text-xl font-semibold text-slate-900">{s.supplier_name}</h2>
            <p className="text-xs text-slate-500">
              GSTIN: <span className="font-mono">{s.gstin ?? "Unavailable"}</span> •{" "}
              {s.invoices_processed} transaction(s)
            </p>
          </div>
        </div>

        <div className="rounded-xl border border-blue-200 bg-blue-50 p-4 text-xs text-blue-950 space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="font-semibold">
              Observed Discrepancy Indicator: {s.risk_indicator.level}
            </span>
            {s.risk_indicator.observed_discrepancy_rate !== null && (
              <span>
                Observed Rate:{" "}
                <strong>
                  {(Number(s.risk_indicator.observed_discrepancy_rate) * 100).toFixed(1)}%
                </strong>
              </span>
            )}
          </div>
          <p className="text-blue-800">
            Formula: <code className="font-mono">{s.risk_indicator.formula}</code>
          </p>
          <ul className="list-disc pl-4 text-blue-900">
            {s.risk_indicator.factors.map((f, idx) => (
              <li key={idx}>{f}</li>
            ))}
          </ul>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">Total Invoice Value</p>
            <p className="mt-1 text-lg font-semibold text-slate-900">
              {formatINR(s.total_invoice_value)}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">Historical Discrepancy</p>
            <p className="mt-1 text-lg font-semibold text-rose-700">
              {formatINR(s.historical_discrepancy_amount)}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">Qty / Price / GST Mismatches</p>
            <p className="mt-1 text-sm font-semibold text-slate-800">
              Qty: {detail.discrepancy_breakdown.quantity ?? 0} • Price:{" "}
              {detail.discrepancy_breakdown.price ?? 0} • GST:{" "}
              {detail.discrepancy_breakdown.gst ?? 0}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-xs text-slate-500">Pending Reviews</p>
            <p className="mt-1 text-lg font-semibold text-amber-700">{s.pending_review_count}</p>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
          <div className="border-b border-slate-200 px-5 py-3 text-sm font-semibold text-slate-900">
            Supplier Transaction History
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase">
                <tr>
                  <th className="px-4 py-3">Invoice</th>
                  <th className="px-4 py-3">Outcome</th>
                  <th className="px-4 py-3">Invoice Value</th>
                  <th className="px-4 py-3">Discrepancy</th>
                  <th className="px-4 py-3">Review</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3 text-right">Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {detail.transactions.map((tx) => (
                  <tr key={tx.reconciliation_id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-medium text-slate-800">
                      {tx.invoice_number ?? tx.reconciliation_id.slice(0, 8)}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={tx.outcome} />
                    </td>
                    <td className="px-4 py-3">{formatINR(tx.invoice_total_amount)}</td>
                    <td className="px-4 py-3 text-rose-700">{formatINR(tx.discrepancy_amount)}</td>
                    <td className="px-4 py-3">
                      <StatusBadge value={tx.review_decision ?? "pending"} />
                    </td>
                    <td className="px-4 py-3 text-slate-500">{formatDateTime(tx.created_at)}</td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => onOpenReconciliation(tx.reconciliation_id)}
                        className="rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-50"
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {(detail.summary.repeated_discrepancy_categories?.length ?? 0) > 0 && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
            <strong>Repeated Discrepancy Categories:</strong>{" "}
            {detail.summary.repeated_discrepancy_categories?.map((c) => c.replace(/_/g, " ")).join(", ")}
          </div>
        )}

        {(detail.monthly_trend?.length ?? 0) > 0 && (
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <h3 className="text-sm font-semibold text-slate-900">
              Supplier Monthly Value &amp; Discrepancy Trend (INR)
            </h3>
            <div className="mt-3 h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={detail.monthly_trend?.map((m) => ({
                    month: m.month,
                    "Invoice Value": Number(m.invoice_value),
                    "Discrepancy Value": Number(m.discrepancy_value),
                  }))}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#64748b" }} />
                  <Tooltip formatter={(v) => formatINR(Number(v))} />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Bar dataKey="Invoice Value" fill="#2563eb" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Discrepancy Value" fill="#ef4444" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Supplier Intelligence</h2>
          <p className="mt-1 text-sm text-slate-500">
            Observed discrepancy rates and historical transaction metrics derived from persisted reconciliations.
          </p>
        </div>

        <select
          aria-label="Sort suppliers"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as SortKey)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700"
        >
          <option value="value">Sort: Highest Transaction Value</option>
          <option value="discrepancies">Sort: Most Discrepancies</option>
          <option value="pending">Sort: Most Pending Reviews</option>
          <option value="recent">Sort: Most Recent Activity</option>
        </select>
      </div>

      <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs text-slate-600">
        <Info className="h-4 w-4 shrink-0 text-blue-600" />
        <span>
          Supplier indicators reflect <strong>observed historical discrepancy rates</strong> (flagged / total reconciliations), not fraud probability. Suppliers with fewer than 2 reconciliations are marked <strong>INSUFFICIENT_DATA</strong>.
        </span>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadSuppliers} />}

      {loading ? (
        <LoadingState label="Aggregating supplier intelligence..." />
      ) : suppliers.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white py-12 text-center text-sm text-slate-400">
          No supplier reconciliation history recorded yet.
        </div>
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-medium">Supplier</th>
                  <th className="px-5 py-3 font-medium">Invoices</th>
                  <th className="px-5 py-3 font-medium">Total Value</th>
                  <th className="px-5 py-3 font-medium">Matched</th>
                  <th className="px-5 py-3 font-medium">Discrepancies</th>
                  <th className="px-5 py-3 font-medium">Discrepancy Value</th>
                  <th className="px-5 py-3 font-medium">Indicator</th>
                  <th className="px-5 py-3 font-medium text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {suppliers.map((sup) => (
                  <tr key={sup.supplier_key} className="hover:bg-slate-50">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-2">
                        <Building2 className="h-4 w-4 text-slate-400" />
                        <div>
                          <p className="font-medium text-slate-900">{sup.supplier_name}</p>
                          <p className="font-mono text-xs text-slate-500">
                            {sup.gstin ?? "No GSTIN"}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-5 py-3 text-slate-700">{sup.invoices_processed}</td>
                    <td className="px-5 py-3 font-medium text-slate-900">
                      {formatINR(sup.total_invoice_value)}
                    </td>
                    <td className="px-5 py-3 text-emerald-700">{sup.successful_reconciliations}</td>
                    <td className="px-5 py-3 text-rose-700">{sup.discrepancy_count}</td>
                    <td className="px-5 py-3 font-medium text-rose-700">
                      {formatINR(sup.historical_discrepancy_amount)}
                    </td>
                    <td className="px-5 py-3">
                      <StatusBadge value={sup.risk_indicator.level} />
                    </td>
                    <td className="px-5 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => openDetail(sup.supplier_key)}
                        className="rounded-lg border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-blue-700 hover:bg-blue-50"
                      >
                        View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
