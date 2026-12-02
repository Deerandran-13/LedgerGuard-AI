import { useCallback, useEffect, useState } from "react";
import { Check, X } from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { ApprovalRecord } from "../types";
import { formatDateTime } from "../utils/format";

export function ApprovalCenterPage() {
  const [approvals, setApprovals] = useState<ApprovalRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notesById, setNotesById] = useState<Record<string, string>>({});
  const [submittingId, setSubmittingId] = useState<string | null>(null);

  const loadApprovals = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getApprovals();
      setApprovals(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load approvals");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadApprovals();
  }, [loadApprovals]);

  async function handleDecision(id: string, decision: "approved" | "rejected") {
    setSubmittingId(id);
    setError(null);
    try {
      await api.decideApproval(id, decision, notesById[id]);
      await loadApprovals();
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
          Review reconciled transactions and record explicit approve/reject decisions. No automated payments are executed.
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadApprovals} />}

      {loading ? (
        <LoadingState label="Loading approval queue..." />
      ) : approvals.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white py-12 text-center text-sm text-slate-400">
          No transactions awaiting approval.
        </div>
      ) : (
        <div className="space-y-4">
          {approvals.map((item) => {
            const isPending = item.decision === "pending";
            return (
              <div
                key={item.id}
                className="rounded-xl border border-slate-200 bg-white p-5 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      Reconciliation{" "}
                      <span className="font-mono text-xs text-slate-500">
                        {item.reconciliation_id.slice(0, 8)}…
                      </span>
                    </p>
                    <p className="text-xs text-slate-500">
                      Created {formatDateTime(item.created_at)}
                    </p>
                  </div>
                  <StatusBadge value={item.decision} />
                </div>

                {isPending ? (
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
                        disabled={submittingId === item.id}
                        onClick={() => handleDecision(item.id, "approved")}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Approve
                      </button>
                      <button
                        type="button"
                        disabled={submittingId === item.id}
                        onClick={() => handleDecision(item.id, "rejected")}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-rose-700 disabled:opacity-50"
                      >
                        <X className="h-3.5 w-3.5" />
                        Reject
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-slate-500">
                    Decided {formatDateTime(item.decided_at)}
                    {item.notes ? ` — "${item.notes}"` : ""}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
