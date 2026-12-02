import type {
  ApprovalRecord,
  AuditLogRecord,
  DashboardSummary,
  DocumentCategory,
  DocumentRecord,
  HealthStatus,
  ReconciliationRecord,
  SupplierRecord,
} from "../types";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (errBody?.detail) {
        message = typeof errBody.detail === "string" ? errBody.detail : JSON.stringify(errBody.detail);
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(message);
  }

  return (await response.json()) as T;
}

export const api = {
  getHealth: () => request<HealthStatus>("/health"),
  getDashboardSummary: () => request<DashboardSummary>("/dashboard/summary"),
  getDocuments: () => request<DocumentRecord[]>("/documents"),
  uploadDocument: (category: DocumentCategory, file: File) => {
    const formData = new FormData();
    formData.append("category", category);
    formData.append("file", file);
    return request<DocumentRecord>("/documents/upload", {
      method: "POST",
      body: formData,
    });
  },
  getSuppliers: () => request<SupplierRecord[]>("/suppliers"),
  getReconciliations: () => request<ReconciliationRecord[]>("/reconciliation"),
  runReconciliation: (invoiceId?: string) =>
    request<{ processed_count: number; reconciliations: ReconciliationRecord[] }>(
      "/reconciliation/run",
      {
        method: "POST",
        body: JSON.stringify(invoiceId ? { invoice_id: invoiceId } : {}),
      }
    ),
  getApprovals: () => request<ApprovalRecord[]>("/approvals"),
  decideApproval: (approvalId: string, decision: "approved" | "rejected", notes?: string) =>
    request<ApprovalRecord>(`/approvals/${approvalId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, notes: notes || null }),
    }),
  getAuditLogs: () => request<AuditLogRecord[]>("/audit-logs"),
};
