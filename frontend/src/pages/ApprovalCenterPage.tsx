import { useCallback, useEffect, useState } from "react";
import { Check, Eye, Search, X } from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { ApprovalQueueItem } from "../types";
import { formatDateTime, formatINR } from "../utils/format";

interface ApprovalCenterPageProps {
  userRole?: string;
  onInspectReconciliation: (reconciliationId: string) => void;
}

export function ApprovalCenterPage({
  userRole = "VIEWER",
  onInspectReconciliation,
}: ApprovalCenterPageProps) {
  const [items, setItems] = useState<ApprovalQueueItem[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [outcomeFilter, setOutcomeFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notesById, setNotesById] = useState<Record<string, string>>({});
  const [confirming, setConfirming] = useState<{
    id: string;
    decision: "approved" | "rejected";
  } | null>(null);
  const [submittingId, setSubmittingId] = useState<string | null>(null);

  const canApprove = ["ADMIN", "FINANCE_MANAGER"].includes(userRole.toUpperCase());

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getApprovalQueue({
        status: statusFilter === "all" ? undefined : statusFilter,
        outcome: outcomeFilter === "all" ? undefined : outcomeFilter,
        search: search.trim() || undefined,
      });
      setItems(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load approval queue");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, outcomeFilter, search]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  async function executeDecision(id: string, decision: "approved" | "rejected") {
    setSubmittingId(id);
    setError(null);
    try {
      await api.decideApproval(id, decision, notesById[id]);
      setConfirming(null);
      await loadQueue();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit decision");
    } finally {
      setSubmittingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Human Approval Center</h2>
        <p className="mt-1 text-sm text-slate-500">
          Review reconciled transactions, inspect supporting evidence, and record explicit approve/reject decisions. No automated payments are executed.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by invoice number or supplier..."
            className="w-full rounded-lg border border-slate-300 pl-9 pr-3 py-1.5 text-sm"
          />
        </div>

        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="all">All Statuses</option>
          <option value="pending">Pending</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
        </select>

        <select
          aria-label="Filter by outcome"
          value={outcomeFilter}
          onChange={(e) => setOutcomeFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
        >
          <option value="all">All Outcomes</option>
          <option value="MATCHED">MATCHED</option>
          <option value="PARTIALLY_MATCHED">PARTIALLY_MATCHED</option>
          <option value="NEEDS_REVIEW">NEEDS_REVIEW</option>
          <option value="MISMATCHED">MISMATCHED</option>
        </select>
      </div>

      {!canApprove && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
          Read-only queue: Only <strong>FINANCE_MANAGER</strong> or <strong>ADMIN</strong> roles can approve or reject transactions.
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={loadQueue} />}

      {loading ? (
        <LoadingState label="Loading approval queue..." />
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white py-12 text-center text-sm text-slate-400">
          No approval items match the current filters.
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => {
            const isPending = item.decision === "pending";
            const isConfirmingThis = confirming?.id === item.id;
            return (
              <div
                key={item.id}
                className="rounded-xl border border-slate-200 bg-white p-5 space-y-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">
                        {item.supplier_name ?? "Supplier"}
                      </span>
                      {item.invoice_number && (
                        <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-700">
                          {item.invoice_number}
                        </span>
                      )}
                      <StatusBadge value={item.outcome} />
                      <StatusBadge value={item.risk_level} />
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      Value: <strong className="text-slate-800">{formatINR(item.transaction_value)}</strong> • Discrepancy:{" "}
                      <strong className="text-rose-700">{formatINR(item.discrepancy_amount)}</strong> • Submitted {formatDateTime(item.created_at)}
                    </p>
                  </div>

                  <div className="flex items-center gap-2">
                    <StatusBadge value={item.decision} />
                    <button
                      type="button"
                      onClick={() => onInspectReconciliation(item.reconciliation_id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-50"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      Evidence
                    </button>
                  </div>
                </div>

                {isPending && canApprove ? (
                  isConfirmingThis ? (
                    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs">
                      <span className="font-medium text-amber-950">
                        Confirm permanent <strong>{confirming.decision.toUpperCase()}</strong> decision for{" "}
                        {item.invoice_number ?? item.reconciliation_id.slice(0, 8)}?
                      </span>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={submittingId === item.id}
                          onClick={() => executeDecision(item.id, confirming.decision)}
                          className="rounded-lg bg-slate-900 px-3 py-1 font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                        >
                          {submittingId === item.id ? "Saving..." : "Confirm"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirming(null)}
                          className="rounded-lg border border-slate-300 bg-white px-3 py-1 font-medium text-slate-700"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex flex-col gap-3 pt-1 sm:flex-row sm:items-center">
                      <input
                        type="text"
                        placeholder="Reviewer notes (optional)"
                        value={notesById[item.id] ?? ""}
                        onChange={(e) =>
                          setNotesById((prev) => ({ ...prev, [item.id]: e.target.value }))
                        }
                        className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
                      />
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setConfirming({ id: item.id, decision: "approved" })}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
                        >
                          <Check className="h-3.5 w-3.5" />
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirming({ id: item.id, decision: "rejected" })}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-rose-700"
                        >
                          <X className="h-3.5 w-3.5" />
                          Reject
                        </button>
                      </div>
                    </div>
                  )
                ) : (
                  !isPending && (
                    <div className="text-xs text-slate-500">
                      Decided {formatDateTime(item.decided_at)}
                      {item.reviewed_by ? ` by ${item.reviewed_by}` : ""}
                      {item.notes ? ` — "${item.notes}"` : ""}
                    </div>
                  )
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
