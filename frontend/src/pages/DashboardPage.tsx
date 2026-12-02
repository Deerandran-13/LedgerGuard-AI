import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileText,
  IndianRupee,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { MetricCard } from "../components/dashboard/MetricCard";
import { api } from "../services/api";
import type { DashboardSummary } from "../types";
import { formatDateTime, formatINR } from "../utils/format";

export function DashboardPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadSummary = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getDashboardSummary();
      setSummary(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard summary");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSummary();
  }, [loadSummary]);

  if (loading) return <LoadingState label="Loading live financial metrics..." />;
  if (error) return <ErrorBanner message={error} onRetry={loadSummary} />;
  if (!summary) return null;

  const chartData = [
    { name: "Processed", count: summary.total_invoices_processed },
    { name: "Verified", count: summary.verified_transactions },
    { name: "Flagged", count: summary.flagged_transactions },
    { name: "Pending Approval", count: summary.pending_approvals },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Financial Verification Overview</h2>
        <p className="mt-1 text-sm text-slate-500">
          Live reconciliation metrics, risk exposure, and recent audit activity from the backend.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <MetricCard
          title="Invoices Processed"
          value={summary.total_invoices_processed}
          icon={FileText}
          accent="blue"
        />
        <MetricCard
          title="Pending Approvals"
          value={summary.pending_approvals}
          icon={Clock}
          accent="amber"
        />
        <MetricCard
          title="Verified"
          value={summary.verified_transactions}
          icon={CheckCircle2}
          accent="emerald"
        />
        <MetricCard
          title="Flagged"
          value={summary.flagged_transactions}
          icon={AlertTriangle}
          accent="rose"
        />
        <MetricCard
          title="Discrepancy Amount"
          value={formatINR(summary.financial_discrepancy_amount)}
          icon={IndianRupee}
          accent="cyan"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-semibold text-slate-900">Transaction Verification Breakdown</h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Distribution across processed, verified, flagged, and pending records
          </p>
          <div className="mt-4 h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#64748b" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#64748b" }} />
                <Tooltip />
                <Bar dataKey="count" fill="#2563eb" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-semibold text-slate-900">Recent Activity</h3>
          <p className="mt-0.5 text-xs text-slate-500">Latest system and human-approval events</p>
          <div className="mt-4 divide-y divide-slate-100">
            {summary.recent_activity.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-400">
                No activity recorded yet. Upload a document or run reconciliation to begin.
              </p>
            ) : (
              summary.recent_activity.map((log) => (
                <div key={log.id} className="flex items-start justify-between gap-3 py-3 text-sm">
                  <div>
                    <div className="flex items-center gap-2">
                      <StatusBadge value={log.action} />
                      <span className="font-medium text-slate-800">{log.entity_type}</span>
                    </div>
                    {log.details && (
                      <p className="mt-1 text-xs text-slate-500">{log.details}</p>
                    )}
                  </div>
                  <span className="shrink-0 text-xs text-slate-400">
                    {formatDateTime(log.created_at)}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
