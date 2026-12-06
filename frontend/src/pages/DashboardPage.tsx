import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  CheckSquare,
  Clock,
  FileCheck2,
  FileText,
  GitCompare,
  IndianRupee,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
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
import type { AnalyticsOverview, DashboardSummary } from "../types";
import { formatDateTime, formatINR } from "../utils/format";

type DatePreset = "all" | "30d" | "90d";

const OUTCOME_COLORS: Record<string, string> = {
  MATCHED: "#10b981",
  MATCHED_WITH_TOLERANCE: "#06b6d4",
  PARTIALLY_MATCHED: "#f59e0b",
  NEEDS_REVIEW: "#f97316",
  MISMATCHED: "#ef4444",
  INSUFFICIENT_DOCUMENTS: "#64748b",
};

function computeDateRange(preset: DatePreset): { start?: string; end?: string } {
  if (preset === "all") return {};
  const end = new Date();
  const start = new Date();
  start.setDate(end.getDate() - (preset === "30d" ? 30 : 90));
  return {
    start: start.toISOString().slice(0, 10),
    end: end.toISOString().slice(0, 10),
  };
}

export function DashboardPage() {
  const [preset, setPreset] = useState<DatePreset>("all");
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const { start, end } = computeDateRange(preset);
      const [ov, sum] = await Promise.all([
        api.getAnalyticsOverview(start, end),
        api.getDashboardSummary(),
      ]);
      setOverview(ov);
      setSummary(sum);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load financial analytics");
    } finally {
      setLoading(false);
    }
  }, [preset]);

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  if (loading) return <LoadingState label="Loading financial intelligence..." />;
  if (error) return <ErrorBanner message={error} onRetry={loadAnalytics} />;
  if (!overview) return null;

  const monthlyData = overview.monthly_processing.map((m) => ({
    month: m.month,
    "Invoice Value": Number(m.invoice_value),
    "Review Value": Number(m.review_value),
    "Discrepancy Value": Number(m.discrepancy_value),
  }));

  const approvalData = [
    { name: "Pending", count: overview.approval_workflow.pending, fill: "#f59e0b" },
    { name: "Approved", count: overview.approval_workflow.approved, fill: "#10b981" },
    { name: "Rejected", count: overview.approval_workflow.rejected, fill: "#ef4444" },
  ];

  const nonZeroOutcomes = overview.outcome_distribution.filter((o) => o.count > 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">Financial Verification Overview</h2>
          <p className="mt-1 text-sm text-slate-500">
            Live organization-scoped accounts payable metrics, discrepancy exposure, and approval status.
          </p>
        </div>

        <div className="flex items-center gap-1 rounded-lg border border-slate-200 bg-white p-1 text-xs font-medium">
          {(
            [
              { key: "all", label: "All Time" },
              { key: "30d", label: "Last 30 Days" },
              { key: "90d", label: "Last 90 Days" },
            ] as const
          ).map((opt) => (
            <button
              key={opt.key}
              type="button"
              onClick={() => setPreset(opt.key)}
              className={`rounded-md px-3 py-1.5 transition-colors ${
                preset === opt.key
                  ? "bg-blue-600 text-white"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          title="Total Invoice Value"
          value={formatINR(overview.total_invoice_value_processed)}
          icon={IndianRupee}
          accent="blue"
        />
        <MetricCard
          title="Documents Processed"
          value={overview.total_documents_processed}
          icon={FileText}
          accent="cyan"
        />
        <MetricCard
          title="Total Reconciliations"
          value={overview.total_reconciliations}
          icon={GitCompare}
          accent="blue"
        />
        <MetricCard
          title="Matched Transactions"
          value={overview.matched_transactions}
          icon={CheckCircle2}
          accent="emerald"
        />
        <MetricCard
          title="Requiring Review"
          value={overview.review_required_transactions}
          icon={AlertTriangle}
          accent="amber"
        />
        <MetricCard
          title="Potential Discrepancy"
          value={formatINR(overview.potential_discrepancy_value)}
          icon={IndianRupee}
          accent="rose"
        />
        <MetricCard
          title="Pending Approvals"
          value={overview.pending_approvals}
          icon={Clock}
          accent="amber"
        />
        <MetricCard
          title="Completed Approvals"
          value={overview.completed_approvals}
          icon={CheckSquare}
          accent="emerald"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-semibold text-slate-900">
            Reconciliation Outcome Distribution
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Breakdown by deterministic three-way match outcome
          </p>
          <div className="mt-4 h-64 w-full">
            {nonZeroOutcomes.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-slate-400">
                No reconciliation data in selected range.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={nonZeroOutcomes}
                    dataKey="count"
                    nameKey="outcome"
                    cx="50%"
                    cy="50%"
                    innerRadius={50}
                    outerRadius={85}
                  >
                    {nonZeroOutcomes.map((entry) => (
                      <Cell
                        key={entry.outcome}
                        fill={OUTCOME_COLORS[entry.outcome] ?? "#3b82f6"}
                      />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                </PieChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-semibold text-slate-900">
            Monthly Financial Processing (INR)
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Invoice value processed vs. value requiring review and discrepancy exposure
          </p>
          <div className="mt-4 h-64 w-full">
            {monthlyData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-slate-400">
                No monthly processing data in selected range.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={monthlyData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#64748b" }} />
                  <Tooltip formatter={(v) => formatINR(Number(v))} />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Bar dataKey="Invoice Value" fill="#2563eb" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Review Value" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Discrepancy Value" fill="#ef4444" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-semibold text-slate-900">
            Discrepancy Category Distribution
          </h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Count of findings across quantity, price, GST, duplicate, and missing goods
          </p>
          <div className="mt-4 h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={overview.discrepancy_distribution} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} />
                <YAxis
                  type="category"
                  dataKey="label"
                  width={130}
                  tick={{ fontSize: 11, fill: "#475569" }}
                />
                <Tooltip />
                <Bar dataKey="count" fill="#0891b2" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h3 className="text-sm font-semibold text-slate-900">Approval Workflow</h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Human-in-the-loop review status across organization transactions
          </p>
          <div className="mt-4 h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={approvalData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#64748b" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#64748b" }} />
                <Tooltip />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {approvalData.map((entry) => (
                    <Cell key={entry.name} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {summary && (
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2">
            <FileCheck2 className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-semibold text-slate-900">Recent Audit Activity</h3>
          </div>
          <div className="mt-3 divide-y divide-slate-100">
            {(summary.recent_activity ?? []).length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-400">
                No activity recorded yet.
              </p>
            ) : (
              summary.recent_activity.slice(0, 5).map((log) => (
                <div key={log.id} className="flex items-start justify-between gap-3 py-2.5 text-xs">
                  <div>
                    <div className="flex items-center gap-2">
                      <StatusBadge value={log.action} />
                      <span className="font-medium text-slate-800">{log.actor_name}</span>
                    </div>
                    {log.details && <p className="mt-1 text-slate-500">{log.details}</p>}
                  </div>
                  <span className="shrink-0 text-slate-400">
                    {formatDateTime(log.created_at)}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
