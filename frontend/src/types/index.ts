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
  | "suppliers"
  | "intelligence"
  | "agent"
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

export interface AnalyticsOverview {
  total_invoice_value_processed: string;
  total_documents_processed: number;
  total_reconciliations: number;
  matched_transactions: number;
  review_required_transactions: number;
  potential_discrepancy_value: string;
  pending_approvals: number;
  completed_approvals: number;
  outcome_distribution: { outcome: string; count: number }[];
  monthly_processing: {
    month: string;
    invoice_value: string;
    review_value: string;
    discrepancy_value: string;
  }[];
  discrepancy_distribution: { category: string; label: string; count: number }[];
  approval_workflow: { pending: number; approved: number; rejected: number };
}

export interface SupplierIntelligence {
  supplier_key: string;
  supplier_name: string;
  gstin: string | null;
  invoices_processed: number;
  total_invoice_value: string;
  successful_reconciliations: number;
  discrepancy_count: number;
  repeated_discrepancy_categories?: string[];
  pending_review_count: number;
  historical_discrepancy_amount: string;
  last_activity_at: string | null;
  risk_indicator: {
    level: string;
    indicator_label?: string;
    minimum_evidence_note?: string;
    observed_discrepancy_rate: string | null;
    formula: string;
    factors: string[];
  };
}

export interface SupplierDetail {
  summary: SupplierIntelligence;
  outcome_distribution: { outcome: string; count: number }[];
  discrepancy_breakdown: Record<string, number>;
  monthly_trend?: {
    month: string;
    reconciliations: number;
    invoice_value: string;
    discrepancy_value: string;
  }[];
  transactions: {
    reconciliation_id: string;
    invoice_number: string | null;
    outcome: string;
    risk_level: string;
    invoice_total_amount: string;
    discrepancy_amount: string;
    review_decision: string | null;
    created_at: string;
  }[];
  recent_audit_activity: {
    id: string;
    action: string;
    actor_name: string;
    details: string | null;
    created_at: string;
  }[];
}

export interface DuplicateFinding {
  pair_key: string;
  primary_document_id: string;
  duplicate_document_id: string;
  primary_filename: string;
  duplicate_filename: string;
  supplier_name: string | null;
  supplier_gstin: string | null;
  primary_invoice_number: string | null;
  duplicate_invoice_number: string | null;
  primary_total: string;
  duplicate_total: string;
  confidence_category: string;
  signal_score: number;
  signals: string[];
  reasons: string[];
  requires_human_review: boolean;
  detected_at: string;
}

export interface FinancialExposure {
  currency: string;
  potential_exposure: string;
  human_confirmed_discrepancy: string;
  approved_correction_amount: string;
  rejected_finding_amount: string;
  total_supported_exposure: string;
  methodology_note: string;
  by_category: {
    category: string;
    label: string;
    finding_count: number;
    total_exposure: string;
  }[];
  items: {
    reconciliation_id: string;
    supplier_name: string | null;
    invoice_number: string | null;
    category: string;
    expected_amount: string;
    actual_amount: string;
    difference_amount: string;
    currency: string;
    exposure_bucket: string;
    review_status: string;
    source_references: Record<string, any>;
    explanation: string;
  }[];
}

export interface PriorityItem {
  reconciliation_id: string;
  invoice_number: string | null;
  supplier_name: string | null;
  priority_level: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | string;
  priority_score: number;
  discrepancy_amount: string;
  invoice_total_amount: string;
  outcome: string;
  review_status: string;
  reasons: string[];
  created_at: string;
}

export interface AgentMessage {
  id: string;
  conversation_id: string;
  direction: string;
  channel: string;
  input_format: string;
  language: string;
  raw_text: string | null;
  transcript: string | null;
  transcription_confidence: string | null;
  media_filename: string | null;
  media_mime_type: string | null;
  guard_passed: boolean | null;
  guard_details: Record<string, any> | null;
  created_at: string;
}

export interface PendingClarification {
  id: string;
  conversation_id: string;
  field_name: string;
  reason: string;
  question_en: string;
  question_ta: string;
  question_sent: string;
  status: string;
  answer_text: string | null;
  validated_value: string | null;
  answered_by: string | null;
  answered_at: string | null;
  created_at: string;
}

export interface AgentConversation {
  id: string;
  channel: string;
  external_contact_id: string | null;
  preferred_language: string;
  status: string;
  linked_document_id: string | null;
  linked_reconciliation_id: string | null;
  normalized_payload: Record<string, any>;
  last_guard_decision: Record<string, any> | null;
  messages: AgentMessage[];
  clarifications: PendingClarification[];
  created_at: string;
  updated_at: string;
}

export interface WhatsAppStatus {
  configured: boolean;
  mode: string;
  api_version: string;
  webhook_verify_configured: boolean;
  signature_verification_configured: boolean;
  missing_env_vars: string[];
}

export interface ApprovalQueueItem {
  id: string;
  reconciliation_id: string;
  decision: string;
  notes: string | null;
  decided_at: string | null;
  created_at: string;
  invoice_number: string | null;
  supplier_name: string | null;
  transaction_value: string;
  discrepancy_amount: string;
  outcome: string;
  risk_level: string;
  reviewed_by: string | null;
}
