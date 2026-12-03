export type UserRole = "ADMIN" | "FINANCE_MANAGER" | "ACCOUNTANT" | "VIEWER";

export interface AuthOrganization {
  id: string;
  name: string;
  gstin: string | null;
  is_active: boolean;
}

export interface AuthUser {
  id: string;
  organization_id: string | null;
  email: string;
  full_name: string;
  role: UserRole | string;
  is_active: boolean;
  created_at: string;
}

export interface RiskExplanation {
  summary: string;
  matched_successfully: string[];
  discrepancy_explanations: string[];
  manual_verification_steps: string[];
  provider: string;
  model_identifier: string | null;
  duration_ms: number;
  status: string;
  error: string | null;
}

export type DocumentCategory =
  | "SUPPLIER_INVOICE"
  | "PURCHASE_ORDER"
  | "GOODS_RECEIPT_NOTE"
  | "UNKNOWN"
  | "PO"
  | "GRN"
  | "INVOICE";

export type PageKey =
  | "dashboard"
  | "documents"
  | "document-preview"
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
  detected_mime_type?: string | null;
  file_size_bytes: number;
  sha256_checksum: string;
  extraction_status: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentExtractionRecord {
  id: string;
  document_id: string;
  detected_category: string;
  processing_status: string;
  extraction_provider: string;
  model_identifier: string | null;
  processing_duration_ms: number;
  confidence_score: string | null;
  extracted_data: Record<string, any>;
  original_extracted_data: Record<string, any> | null;
  uncertain_fields: string[];
  validation_errors: string[];
  corrected_by: string | null;
  corrected_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentDetailRecord extends DocumentRecord {
  extraction: DocumentExtractionRecord | null;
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
  source_references?: Record<string, any>;
  created_at: string;
}

export interface LineItemMatchRecord {
  invoice_item_index: number;
  invoice_description: string | null;
  po_description: string | null;
  grn_description: string | null;
  match_method: string;
  semantic_score: number;
  uncertain: boolean;
  po_quantity: string | null;
  grn_quantity: string | null;
  invoice_quantity: string | null;
  po_unit_price: string | null;
  invoice_unit_price: string | null;
  po_gst_rate: string | null;
  invoice_gst_rate: string | null;
  status: string;
  explanation: string;
}

export interface ReconciliationRecord {
  id: string;
  invoice_id: string | null;
  purchase_order_id: string | null;
  goods_receipt_id: string | null;
  po_document_id?: string | null;
  grn_document_id?: string | null;
  invoice_document_id?: string | null;
  status: string;
  outcome: string;
  risk_level: string;
  risk_score: string;
  po_total_amount: string;
  invoice_total_amount: string;
  discrepancy_amount: string;
  summary: string | null;
  line_item_matches: LineItemMatchRecord[];
  sie_provider?: string | null;
  sie_embed_model?: string | null;
  sie_rerank_model?: string | null;
  processing_duration_ms?: number;
  reviewed_by?: string | null;
  review_decision?: string | null;
  review_notes?: string | null;
  reviewed_at?: string | null;
  risk_explanation?: RiskExplanation | null;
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
