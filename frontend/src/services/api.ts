import type {
  AgentConversation,
  AnalyticsOverview,
  ApprovalQueueItem,
  ApprovalRecord,
  AuditLogRecord,
  AuthOrganization,
  AuthUser,
  DashboardSummary,
  DocumentCategory,
  DocumentDetailRecord,
  DocumentExtractionRecord,
  DocumentRecord,
  DuplicateFinding,
  FinancialExposure,
  HealthStatus,
  PriorityItem,
  ReconciliationRecord,
  SupplierDetail,
  SupplierIntelligence,
  SupplierRecord,
  WhatsAppStatus,
} from "../types";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

const TOKEN_STORAGE_KEY = "ledgerguard_access_token";

export function getStoredToken(): string | null {
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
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
  login: (email: string, password: string) =>
    request<{
      access_token: string;
      token_type: string;
      user: AuthUser;
      organization: AuthOrganization | null;
    }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: {
    organization_name: string;
    organization_gstin?: string;
    email: string;
    full_name: string;
    password: string;
  }) =>
    request<{
      access_token: string;
      token_type: string;
      user: AuthUser;
      organization: AuthOrganization | null;
    }>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getMe: () => request<AuthUser>("/auth/me"),
  getDashboardSummary: () => request<DashboardSummary>("/dashboard/summary"),
  getAnalyticsOverview: (startDate?: string, endDate?: string) => {
    const params = new URLSearchParams();
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    const qs = params.toString();
    return request<AnalyticsOverview>(`/analytics/overview${qs ? `?${qs}` : ""}`);
  },
  getSupplierIntelligence: (sortBy = "value") =>
    request<SupplierIntelligence[]>(`/suppliers/intelligence?sort_by=${sortBy}`),
  getSupplierDetail: (supplierKey: string) =>
    request<SupplierDetail>(`/suppliers/${encodeURIComponent(supplierKey)}/analytics`),
  getApprovalQueue: (params?: { status?: string; outcome?: string; search?: string }) => {
    const q = new URLSearchParams();
    if (params?.status) q.set("status", params.status);
    if (params?.outcome) q.set("outcome", params.outcome);
    if (params?.search) q.set("search", params.search);
    const qs = q.toString();
    return request<ApprovalQueueItem[]>(`/approvals/queue${qs ? `?${qs}` : ""}`);
  },
  getDocuments: () => request<DocumentRecord[]>("/documents"),
  getDocumentDetail: (documentId: string) =>
    request<DocumentDetailRecord>(`/documents/${documentId}`),
  uploadDocument: (category: DocumentCategory, file: File) => {
    const formData = new FormData();
    formData.append("category", category);
    formData.append("file", file);
    return request<DocumentRecord>("/documents/upload", {
      method: "POST",
      body: formData,
    });
  },
  uploadDocumentsBatch: (category: DocumentCategory, files: File[]) => {
    const formData = new FormData();
    formData.append("category", category);
    files.forEach((f) => formData.append("files", f));
    return request<{ uploaded_count: number; documents: DocumentRecord[] }>(
      "/documents/upload-batch",
      {
        method: "POST",
        body: formData,
      }
    );
  },
  processDocument: (documentId: string, force = false) =>
    request<DocumentExtractionRecord>(
      `/documents/${documentId}/process?force=${force}`,
      { method: "POST" }
    ),
  getDocumentExtraction: (documentId: string) =>
    request<DocumentExtractionRecord>(`/documents/${documentId}/extraction`),
  correctDocumentExtraction: (
    documentId: string,
    correctedBy: string,
    extractedData: Record<string, unknown>
  ) =>
    request<DocumentExtractionRecord>(`/documents/${documentId}/extraction`, {
      method: "PATCH",
      body: JSON.stringify({
        corrected_by: correctedBy,
        extracted_data: extractedData,
      }),
    }),
  getSuppliers: () => request<SupplierRecord[]>("/suppliers"),
  getReconciliations: () => request<ReconciliationRecord[]>("/reconciliation"),
  getReconciliation: (reconciliationId: string) =>
    request<ReconciliationRecord>(`/reconciliation/${reconciliationId}`),
  runReconciliation: (payload?: {
    invoice_id?: string;
    po_document_id?: string;
    grn_document_id?: string;
    invoice_document_id?: string;
    use_sie?: boolean;
  }) =>
    request<{ processed_count: number; reconciliations: ReconciliationRecord[] }>(
      "/reconciliation/run",
      {
        method: "POST",
        body: JSON.stringify(payload ?? {}),
      }
    ),
  reviewReconciliation: (
    reconciliationId: string,
    reviewerName: string,
    decision: "approved" | "rejected" | "needs_more_info",
    notes?: string
  ) =>
    request<ReconciliationRecord>(`/reconciliation/${reconciliationId}/review`, {
      method: "POST",
      body: JSON.stringify({
        reviewer_name: reviewerName,
        decision,
        notes: notes || null,
      }),
    }),
  getApprovals: () => request<ApprovalRecord[]>("/approvals"),
  decideApproval: (approvalId: string, decision: "approved" | "rejected", notes?: string) =>
    request<ApprovalRecord>(`/approvals/${approvalId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, notes: notes || null }),
    }),
  getAuditLogs: () => request<AuditLogRecord[]>("/audit-logs"),
  getDuplicateInvoices: () => request<DuplicateFinding[]>("/intelligence/duplicates"),
  getFinancialExposure: (params?: { start_date?: string; end_date?: string }) => {
    const qs = new URLSearchParams();
    if (params?.start_date) qs.set("start_date", params.start_date);
    if (params?.end_date) qs.set("end_date", params.end_date);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<FinancialExposure>(`/intelligence/exposure${suffix}`);
  },
  getReviewPriorities: (params?: { start_date?: string; end_date?: string }) => {
    const qs = new URLSearchParams();
    if (params?.start_date) qs.set("start_date", params.start_date);
    if (params?.end_date) qs.set("end_date", params.end_date);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<PriorityItem[]>(`/intelligence/priorities${suffix}`);
  },
  downloadFinancialReportCsv: async (
    reportType: string,
    params?: { start_date?: string; end_date?: string }
  ): Promise<{ blob: Blob; filename: string }> => {
    const qs = new URLSearchParams({ report_type: reportType });
    if (params?.start_date) qs.set("start_date", params.start_date);
    if (params?.end_date) qs.set("end_date", params.end_date);
    const token = getStoredToken();
    const res = await fetch(`${API_BASE_URL}/intelligence/reports/export?${qs.toString()}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new Error(`Report export failed (${res.status})`);
    }
    const disp = res.headers.get("Content-Disposition") || "";
    const match = /filename="([^"]+)"/.exec(disp);
    return {
      blob: await res.blob(),
      filename: match?.[1] ?? `ledgerguard_${reportType}.csv`,
    };
  },
  getWhatsAppStatus: () => request<WhatsAppStatus>("/whatsapp/status"),
  getAgentConversations: () => request<AgentConversation[]>("/agent/conversations"),
  submitAgentText: (payload: {
    text: string;
    channel?: "web_text" | "whatsapp";
    preferred_language?: "en" | "ta" | "auto";
    conversation_id?: string;
  }) =>
    request<AgentConversation>("/agent/intake/text", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  submitAgentVoice: async (
    file: File,
    preferredLanguage: "en" | "ta" | "auto",
    transcriptOverride?: string
  ): Promise<AgentConversation> => {
    const form = new FormData();
    form.append("file", file);
    form.append("preferred_language", preferredLanguage);
    if (transcriptOverride) form.append("transcript_override", transcriptOverride);
    const token = getStoredToken();
    const res = await fetch(`${API_BASE_URL}/agent/intake/voice`, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
    });
    if (!res.ok) throw new Error(`Voice intake failed (${res.status})`);
    return (await res.json()) as AgentConversation;
  },
  answerClarification: (
    clarificationId: string,
    answerText: string,
    preferredLanguage: "en" | "ta" | "auto" = "auto"
  ) =>
    request<AgentConversation>(`/agent/clarifications/${clarificationId}/answer`, {
      method: "POST",
      body: JSON.stringify({ answer_text: answerText, preferred_language: preferredLanguage }),
    }),
};
