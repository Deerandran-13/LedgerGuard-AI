export type DocumentCategory = "PO" | "GRN" | "INVOICE";

export type PageKey =
  | "dashboard"
  | "documents"
  | "reconciliation"
  | "risk"
  | "approvals"
  | "audit";

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  database: string;
  sie_mode: string;
  timestamp: string;
}

export interface DocumentRecord {
  id: string;
  category: DocumentCategory | string;
  original_filename: string;
  stored_filename: string;
  content_type: string;
  file_size_bytes: number;
  sha256_checksum: string;
  extraction_status: string;
  created_at: string;
  updated_at: string;
}

export interface SupplierRecord {
  id: string;
  name: string;
  gstin: string;
  pan: string | null;
  email: string | null;
  phone: string | null;
  address: string | null;
  is_verified: boolean;
  created_at: string;
  updated_at: string;
}

export interface DiscrepancyRecord {
  id: string;
  reconciliation_id: string;
  category: string;
  severity: string;
  field_name: string | null;
  expected_value: string | null;
  actual_value: string | null;
  variance_amount: string;
  explanation: string;
  created_at: string;
}

export interface ReconciliationRecord {
  id: string;
  invoice_id: string;
  purchase_order_id: string | null;
  goods_receipt_id: string | null;
  status: string;
  risk_level: string;
  risk_score: string;
  po_total_amount: string;
  invoice_total_amount: string;
  discrepancy_amount: string;
  summary: string | null;
  discrepancies: DiscrepancyRecord[];
  created_at: string;
  updated_at: string;
}

export interface ApprovalRecord {
  id: string;
  reconciliation_id: string;
  reviewer_id: string | null;
  decision: "pending" | "approved" | "rejected" | string;
  notes: string | null;
  decided_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AuditLogRecord {
  id: string;
  actor_id: string | null;
  actor_name: string;
  action: string;
  entity_type: string;
  entity_id: string;
  details: string | null;
  created_at: string;
}

export interface DashboardSummary {
  total_invoices_processed: number;
  pending_approvals: number;
  verified_transactions: number;
  flagged_transactions: number;
  financial_discrepancy_amount: string;
  recent_activity: AuditLogRecord[];
}
