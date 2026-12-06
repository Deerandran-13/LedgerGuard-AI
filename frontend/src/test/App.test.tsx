import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

function jsonResponse(body: unknown, status = 200) {
  return Promise.resolve(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    })
  );
}

describe("LedgerGuard AI App", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    if (!globalThis.ResizeObserver) {
      globalThis.ResizeObserver = class ResizeObserver {
        observe() { }
        unobserve() { }
        disconnect() { }
      };
    }
  });

  it("renders LoginPage when unauthenticated", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "healthy",
          service: "LedgerGuard AI",
          version: "0.1.0",
          database: "connected",
          sie_mode: "production",
          timestamp: new Date().toISOString(),
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    render(<App />);
    expect(screen.getByText("Register Organization")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
  });

  it("renders Financial Intelligence Dashboard, Supplier Intelligence, and Approval Center RBAC for ACCOUNTANT", async () => {
    window.localStorage.setItem("ledgerguard_access_token", "test-jwt");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return jsonResponse({
          id: "u1",
          organization_id: "o1",
          email: "acct@msme.in",
          full_name: "Rohan Accountant",
          role: "ACCOUNTANT",
          is_active: true,
          created_at: new Date().toISOString(),
        });
      }
      if (url.endsWith("/health")) {
        return jsonResponse({
          status: "healthy",
          service: "LedgerGuard AI",
          version: "0.1.0",
          database: "connected",
          sie_mode: "production",
          timestamp: new Date().toISOString(),
        });
      }
      if (url.includes("/analytics/overview")) {
        return jsonResponse({
          total_invoice_value_processed: "540000.00",
          total_documents_processed: 12,
          total_reconciliations: 4,
          matched_transactions: 2,
          review_required_transactions: 2,
          potential_discrepancy_value: "18500.00",
          pending_approvals: 2,
          completed_approvals: 2,
          outcome_distribution: [
            { outcome: "MATCHED", count: 2 },
            { outcome: "PRICE_MISMATCH", count: 2 },
          ],
          monthly_processing: [
            {
              month: "2026-11",
              invoice_value: "540000.00",
              review_value: "180000.00",
              discrepancy_value: "18500.00",
            },
          ],
          discrepancy_distribution: [
            { category: "PRICE_MISMATCH", label: "Price Mismatch", count: 2 },
          ],
          approval_workflow: { pending: 2, approved: 1, rejected: 1 },
        });
      }
      if (url.includes("/suppliers/intelligence")) {
        return jsonResponse([
          {
            supplier_key: "27AABCB1234F1Z5",
            supplier_name: "[DEMO] Bharat Precision Components",
            gstin: "27AABCB1234F1Z5",
            invoices_processed: 3,
            total_invoice_value: "320000.00",
            successful_reconciliations: 2,
            discrepancy_count: 1,
            pending_review_count: 1,
            historical_discrepancy_amount: "4500.00",
            last_activity_at: new Date().toISOString(),
            risk_indicator: {
              level: "ELEVATED",
              observed_discrepancy_rate: "33.33",
              formula: "discrepancy_reconciliations / total_reconciliations",
              factors: ["1 reconciliation flagged with discrepancies out of 3"],
            },
          },
        ]);
      }
      if (url.includes("/approvals/queue")) {
        return jsonResponse([
          {
            id: "app-1",
            reconciliation_id: "rec-1",
            decision: "pending",
            notes: null,
            decided_at: null,
            created_at: new Date().toISOString(),
            invoice_number: "INV-DEMO-101",
            supplier_name: "[DEMO] Bharat Precision Components",
            transaction_value: "118000.00",
            discrepancy_amount: "4500.00",
            outcome: "PRICE_MISMATCH",
            risk_level: "high",
            reviewed_by: null,
          },
        ]);
      }
      if (url.endsWith("/dashboard/summary")) {
        return jsonResponse({
          total_invoices_processed: 4,
          pending_approvals: 2,
          verified_transactions: 2,
          flagged_transactions: 2,
          financial_discrepancy_amount: "18500.00",
          recent_activity: [],
        });
      }
      if (url.includes("/intelligence/exposure")) {
        return jsonResponse({
          currency: "INR",
          potential_exposure: "18500.00",
          human_confirmed_discrepancy: "4500.00",
          approved_correction_amount: "0.00",
          rejected_finding_amount: "0.00",
          total_supported_exposure: "23000.00",
          methodology_note: "Potential exposure represents unreviewed risk, not money saved.",
          by_category: [],
          items: [],
        });
      }
      if (url.includes("/intelligence/duplicates")) {
        return jsonResponse([
          {
            pair_key: "d1:d2",
            primary_document_id: "d1",
            duplicate_document_id: "d2",
            primary_filename: "inv1.pdf",
            duplicate_filename: "inv1_dup.pdf",
            supplier_name: "[DEMO] Bharat Precision",
            supplier_gstin: "27AABCB1234F1Z5",
            primary_invoice_number: "INV-0042",
            duplicate_invoice_number: "INV/42",
            primary_total: "11800.00",
            duplicate_total: "11800.00",
            confidence_category: "HIGH_SIMILARITY",
            signal_score: 85,
            signals: ["SAME_SUPPLIER_GSTIN", "FORMATTING_VARIANT_INVOICE_NUMBER"],
            reasons: ["Normalized invoice numbers match."],
            requires_human_review: true,
            detected_at: new Date().toISOString(),
          },
        ]);
      }
      if (url.includes("/intelligence/priorities")) {
        return jsonResponse([
          {
            reconciliation_id: "rec-99",
            invoice_number: "INV-99",
            supplier_name: "[DEMO] Bharat Precision",
            priority_level: "CRITICAL",
            priority_score: 75,
            discrepancy_amount: "4500.00",
            invoice_total_amount: "118000.00",
            outcome: "MISMATCHED",
            review_status: "pending",
            reasons: ["Invoice unit price exceeds Purchase Order price."],
            created_at: new Date().toISOString(),
          },
        ]);
      }
      if (url.includes("/whatsapp/status")) {
        return jsonResponse({
          configured: false,
          mode: "mock_unconfigured",
          api_version: "v21.0",
          webhook_verify_configured: false,
          signature_verification_configured: false,
          missing_env_vars: ["WHATSAPP_ACCESS_TOKEN"],
        });
      }
      if (url.includes("/agent/conversations")) {
        return jsonResponse([
          {
            id: "conv-1",
            channel: "whatsapp",
            external_contact_id: "919876543210",
            preferred_language: "ta",
            status: "awaiting_clarification",
            linked_document_id: null,
            linked_reconciliation_id: null,
            normalized_payload: { invoice_number: "INV-TA-1" },
            last_guard_decision: { safe: true, adapter: "DETERMINISTIC_POLICY_GUARD" },
            messages: [
              {
                id: "m1",
                conversation_id: "conv-1",
                direction: "inbound",
                channel: "whatsapp",
                input_format: "text",
                language: "ta",
                raw_text: "பொருள்: எஃகு தண்டு",
                transcript: null,
                transcription_confidence: null,
                media_filename: null,
                media_mime_type: null,
                guard_passed: null,
                guard_details: null,
                created_at: new Date().toISOString(),
              },
            ],
            clarifications: [
              {
                id: "clar-1",
                conversation_id: "conv-1",
                field_name: "supplier_gstin",
                reason: "Missing GSTIN",
                question_en: "Please confirm GSTIN.",
                question_ta: "சப்ளையர் GSTIN எண்ணை உறுதிப்படுத்தவும்.",
                question_sent: "சப்ளையர் GSTIN எண்ணை உறுதிப்படுத்தவும்.",
                status: "pending",
                answer_text: null,
                validated_value: null,
                answered_by: null,
                answered_at: null,
                created_at: new Date().toISOString(),
              },
            ],
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
        ]);
      }
      return jsonResponse([]);
    });

    render(<App />);

    await waitFor(
      () => {
        expect(screen.getByText("Online")).toBeInTheDocument();
        expect(screen.getByText("Financial Verification Overview")).toBeInTheDocument();
        expect(screen.getByText("Total Invoice Value")).toBeInTheDocument();
        expect(screen.getByText("Rohan Accountant")).toBeInTheDocument();
      },
      { timeout: 5000 }
    );

    fireEvent.click(screen.getByText("Supplier Intelligence"));
    await waitFor(
      () => {
        expect(screen.getByText("[DEMO] Bharat Precision Components")).toBeInTheDocument();
      },
      { timeout: 5000 }
    );

    fireEvent.click(screen.getByText("Exposure & Priority"));
    await waitFor(
      () => {
        expect(screen.getByText(/Potential Exposure \(Unreviewed\)/i)).toBeInTheDocument();
        expect(screen.getByText(/Duplicate Invoice Evidence/i)).toBeInTheDocument();
        expect(screen.getByText("CRITICAL")).toBeInTheDocument();
        expect(screen.getByText(/Export CSV/i)).toBeInTheDocument();
      },
      { timeout: 5000 }
    );

    fireEvent.click(screen.getByText("Multi-Channel Agent"));
    await waitFor(
      () => {
        expect(screen.getByText(/Multi-Channel Agent Intake/i)).toBeInTheDocument();
        expect(screen.getByText(/Record Mic/i)).toBeInTheDocument();
        expect(screen.getByText(/Not Configured/i)).toBeInTheDocument();
        expect(screen.getByText(/Pending Clarification Questions/i)).toBeInTheDocument();
      },
      { timeout: 5000 }
    );

    fireEvent.click(screen.getByText("Approval Center"));
    await waitFor(
      () => {
        expect(screen.getByText("INV-DEMO-101")).toBeInTheDocument();
        expect(screen.getByText(/Read-only queue:/i)).toBeInTheDocument();
      },
      { timeout: 5000 }
    );

    fireEvent.click(screen.getByText("Document Upload"));
    await waitFor(
      () => {
        expect(screen.getByText("Document Upload & Ingestion")).toBeInTheDocument();
      },
      { timeout: 5000 }
    );

    expect(fetchMock).toHaveBeenCalled();
  });

  it("handles empty organization analytics cleanly", async () => {
    window.localStorage.setItem("ledgerguard_access_token", "test-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return jsonResponse({
          id: "u2",
          organization_id: "o2",
          email: "viewer@msme.in",
          full_name: "Ananya Viewer",
          role: "VIEWER",
          is_active: true,
          created_at: new Date().toISOString(),
        });
      }
      if (url.endsWith("/health")) {
        return jsonResponse({
          status: "healthy",
          service: "LedgerGuard AI",
          version: "0.1.0",
          database: "connected",
          sie_mode: "production",
          timestamp: new Date().toISOString(),
        });
      }
      if (url.includes("/analytics/overview")) {
        return jsonResponse({
          total_invoice_value_processed: "0.00",
          total_documents_processed: 0,
          total_reconciliations: 0,
          matched_transactions: 0,
          review_required_transactions: 0,
          potential_discrepancy_value: "0.00",
          pending_approvals: 0,
          completed_approvals: 0,
          outcome_distribution: [],
          monthly_processing: [],
          discrepancy_distribution: [],
          approval_workflow: { pending: 0, approved: 0, rejected: 0 },
        });
      }
      if (url.endsWith("/dashboard/summary")) {
        return jsonResponse({
          total_invoices_processed: 0,
          pending_approvals: 0,
          verified_transactions: 0,
          flagged_transactions: 0,
          financial_discrepancy_amount: "0.00",
          recent_activity: [],
        });
      }
      if (url.includes("/intelligence/exposure")) {
        return jsonResponse({
          currency: "INR",
          potential_exposure: "18500.00",
          human_confirmed_discrepancy: "4500.00",
          approved_correction_amount: "0.00",
          rejected_finding_amount: "0.00",
          total_supported_exposure: "23000.00",
          methodology_note: "Potential exposure represents unreviewed risk, not money saved.",
          by_category: [],
          items: [],
        });
      }
      if (url.includes("/intelligence/duplicates")) {
        return jsonResponse([
          {
            pair_key: "d1:d2",
            primary_document_id: "d1",
            duplicate_document_id: "d2",
            primary_filename: "inv1.pdf",
            duplicate_filename: "inv1_dup.pdf",
            supplier_name: "[DEMO] Bharat Precision",
            supplier_gstin: "27AABCB1234F1Z5",
            primary_invoice_number: "INV-0042",
            duplicate_invoice_number: "INV/42",
            primary_total: "11800.00",
            duplicate_total: "11800.00",
            confidence_category: "HIGH_SIMILARITY",
            signal_score: 85,
            signals: ["SAME_SUPPLIER_GSTIN", "FORMATTING_VARIANT_INVOICE_NUMBER"],
            reasons: ["Normalized invoice numbers match."],
            requires_human_review: true,
            detected_at: new Date().toISOString(),
          },
        ]);
      }
      if (url.includes("/intelligence/priorities")) {
        return jsonResponse([
          {
            reconciliation_id: "rec-99",
            invoice_number: "INV-99",
            supplier_name: "[DEMO] Bharat Precision",
            priority_level: "CRITICAL",
            priority_score: 75,
            discrepancy_amount: "4500.00",
            invoice_total_amount: "118000.00",
            outcome: "MISMATCHED",
            review_status: "pending",
            reasons: ["Invoice unit price exceeds Purchase Order price."],
            created_at: new Date().toISOString(),
          },
        ]);
      }
      if (url.includes("/whatsapp/status")) {
        return jsonResponse({
          configured: false,
          mode: "mock_unconfigured",
          api_version: "v21.0",
          webhook_verify_configured: false,
          signature_verification_configured: false,
          missing_env_vars: ["WHATSAPP_ACCESS_TOKEN"],
        });
      }
      if (url.includes("/agent/conversations")) {
        return jsonResponse([
          {
            id: "conv-1",
            channel: "whatsapp",
            external_contact_id: "919876543210",
            preferred_language: "ta",
            status: "awaiting_clarification",
            linked_document_id: null,
            linked_reconciliation_id: null,
            normalized_payload: { invoice_number: "INV-TA-1" },
            last_guard_decision: { safe: true, adapter: "DETERMINISTIC_POLICY_GUARD" },
            messages: [
              {
                id: "m1",
                conversation_id: "conv-1",
                direction: "inbound",
                channel: "whatsapp",
                input_format: "text",
                language: "ta",
                raw_text: "பொருள்: எஃகு தண்டு",
                transcript: null,
                transcription_confidence: null,
                media_filename: null,
                media_mime_type: null,
                guard_passed: null,
                guard_details: null,
                created_at: new Date().toISOString(),
              },
            ],
            clarifications: [
              {
                id: "clar-1",
                conversation_id: "conv-1",
                field_name: "supplier_gstin",
                reason: "Missing GSTIN",
                question_en: "Please confirm GSTIN.",
                question_ta: "சப்ளையர் GSTIN எண்ணை உறுதிப்படுத்தவும்.",
                question_sent: "சப்ளையர் GSTIN எண்ணை உறுதிப்படுத்தவும்.",
                status: "pending",
                answer_text: null,
                validated_value: null,
                answered_by: null,
                answered_at: null,
                created_at: new Date().toISOString(),
              },
            ],
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
        ]);
      }
      return jsonResponse([]);
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText("Financial Verification Overview")).toBeInTheDocument();
      expect(screen.getByText(/No monthly processing data in selected range/i)).toBeInTheDocument();
    });
  });

  it("handles expired session (401) and API error banners cleanly", async () => {
    window.localStorage.setItem("ledgerguard_access_token", "expired-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return jsonResponse({ detail: "Access token has expired." }, 401);
      }
      return jsonResponse({ status: "healthy" });
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText("Register Organization")).toBeInTheDocument();
    });
  });

  it("supports FINANCE_MANAGER evidence navigation, three-doc comparison, and approval decision", async () => {
    window.localStorage.setItem("ledgerguard_access_token", "mgr-jwt");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return jsonResponse({
          id: "u-mgr",
          organization_id: "o1",
          email: "demo-manager@msme.in",
          full_name: "Anita Sharma",
          role: "FINANCE_MANAGER",
          is_active: true,
          created_at: new Date().toISOString(),
        });
      }
      if (url.endsWith("/health")) {
        return jsonResponse({ status: "healthy", sie_mode: "production" });
      }
      if (url.includes("/analytics/overview")) {
        return jsonResponse({ detail: "Simulated analytics outage" }, 500);
      }
      if (url.endsWith("/dashboard/summary")) {
        return jsonResponse({
          total_invoices_processed: 1,
          pending_approvals: 1,
          verified_transactions: 0,
          flagged_transactions: 1,
          financial_discrepancy_amount: "4500.00",
          recent_activity: [],
        });
      }
      if (url.includes("/approvals/queue")) {
        return jsonResponse([
          {
            id: "app-99",
            reconciliation_id: "rec-99",
            decision: "pending",
            notes: null,
            decided_at: null,
            created_at: new Date().toISOString(),
            invoice_number: "INV-99",
            supplier_name: "[DEMO] Bharat Precision",
            transaction_value: "118000.00",
            discrepancy_amount: "4500.00",
            outcome: "MISMATCHED",
            risk_level: "high",
            reviewed_by: null,
          },
        ]);
      }
      if (url.endsWith("/approvals/app-99/decision") && init?.method === "POST") {
        return jsonResponse({
          id: "app-99",
          reconciliation_id: "rec-99",
          decision: "approved",
          notes: "Approved after evidence review",
          decided_at: new Date().toISOString(),
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        });
      }
      if (url.endsWith("/documents")) {
        return jsonResponse([
          {
            id: "doc-po",
            category: "PO",
            original_filename: "PO-DEMO.pdf",
            stored_filename: "po.pdf",
            content_type: "application/pdf",
            file_size_bytes: 1000,
            sha256_checksum: "a",
            extraction_status: "completed",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
          {
            id: "doc-grn",
            category: "GRN",
            original_filename: "GRN-DEMO.pdf",
            stored_filename: "grn.pdf",
            content_type: "application/pdf",
            file_size_bytes: 1000,
            sha256_checksum: "b",
            extraction_status: "completed",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
          {
            id: "doc-inv",
            category: "INVOICE",
            original_filename: "INV-DEMO.pdf",
            stored_filename: "inv.pdf",
            content_type: "application/pdf",
            file_size_bytes: 1000,
            sha256_checksum: "c",
            extraction_status: "completed",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
        ]);
      }
      if (url.endsWith("/reconciliation")) {
        return jsonResponse([
          {
            id: "rec-99",
            invoice_id: null,
            purchase_order_id: null,
            goods_receipt_id: null,
            po_document_id: "doc-po",
            grn_document_id: "doc-grn",
            invoice_document_id: "doc-inv",
            status: "flagged",
            outcome: "MISMATCHED",
            risk_level: "high",
            risk_score: "45.00",
            po_total_amount: "113500.00",
            invoice_total_amount: "118000.00",
            discrepancy_amount: "4500.00",
            summary: "Price mismatch detected.",
            line_item_matches: [],
            sie_provider: "PRODUCTION_SIE",
            risk_explanation: {
              summary: "Invoice unit price exceeds PO price.",
              matched_successfully: [],
              discrepancy_explanations: ["Price variance Rs 4,500."],
              manual_verification_steps: ["Confirm rate amendment with supplier."],
              provider: "GEMINI",
              model_identifier: "gemini-3.5-flash-lite",
              duration_ms: 120,
              status: "generated",
            },
            discrepancies: [
              {
                id: "disc-1",
                reconciliation_id: "rec-99",
                category: "price_mismatch",
                severity: "high",
                field_name: "items[0].unit_price",
                expected_value: "1000.00",
                actual_value: "1150.00",
                variance_amount: "4500.00",
                explanation: "Unit price mismatch.",
                source_references: { invoice_number: "INV-99" },
                created_at: new Date().toISOString(),
              },
            ],
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
        ]);
      }
      if (url.includes("/intelligence/exposure")) {
        return jsonResponse({
          currency: "INR",
          potential_exposure: "18500.00",
          human_confirmed_discrepancy: "4500.00",
          approved_correction_amount: "0.00",
          rejected_finding_amount: "0.00",
          total_supported_exposure: "23000.00",
          methodology_note: "Potential exposure represents unreviewed risk, not money saved.",
          by_category: [],
          items: [],
        });
      }
      if (url.includes("/intelligence/duplicates")) {
        return jsonResponse([
          {
            pair_key: "d1:d2",
            primary_document_id: "d1",
            duplicate_document_id: "d2",
            primary_filename: "inv1.pdf",
            duplicate_filename: "inv1_dup.pdf",
            supplier_name: "[DEMO] Bharat Precision",
            supplier_gstin: "27AABCB1234F1Z5",
            primary_invoice_number: "INV-0042",
            duplicate_invoice_number: "INV/42",
            primary_total: "11800.00",
            duplicate_total: "11800.00",
            confidence_category: "HIGH_SIMILARITY",
            signal_score: 85,
            signals: ["SAME_SUPPLIER_GSTIN", "FORMATTING_VARIANT_INVOICE_NUMBER"],
            reasons: ["Normalized invoice numbers match."],
            requires_human_review: true,
            detected_at: new Date().toISOString(),
          },
        ]);
      }
      if (url.includes("/intelligence/priorities")) {
        return jsonResponse([
          {
            reconciliation_id: "rec-99",
            invoice_number: "INV-99",
            supplier_name: "[DEMO] Bharat Precision",
            priority_level: "CRITICAL",
            priority_score: 75,
            discrepancy_amount: "4500.00",
            invoice_total_amount: "118000.00",
            outcome: "MISMATCHED",
            review_status: "pending",
            reasons: ["Invoice unit price exceeds Purchase Order price."],
            created_at: new Date().toISOString(),
          },
        ]);
      }
      if (url.includes("/whatsapp/status")) {
        return jsonResponse({
          configured: false,
          mode: "mock_unconfigured",
          api_version: "v21.0",
          webhook_verify_configured: false,
          signature_verification_configured: false,
          missing_env_vars: ["WHATSAPP_ACCESS_TOKEN"],
        });
      }
      if (url.includes("/agent/conversations")) {
        return jsonResponse([
          {
            id: "conv-1",
            channel: "whatsapp",
            external_contact_id: "919876543210",
            preferred_language: "ta",
            status: "awaiting_clarification",
            linked_document_id: null,
            linked_reconciliation_id: null,
            normalized_payload: { invoice_number: "INV-TA-1" },
            last_guard_decision: { safe: true, adapter: "DETERMINISTIC_POLICY_GUARD" },
            messages: [
              {
                id: "m1",
                conversation_id: "conv-1",
                direction: "inbound",
                channel: "whatsapp",
                input_format: "text",
                language: "ta",
                raw_text: "பொருள்: எஃகு தண்டு",
                transcript: null,
                transcription_confidence: null,
                media_filename: null,
                media_mime_type: null,
                guard_passed: null,
                guard_details: null,
                created_at: new Date().toISOString(),
              },
            ],
            clarifications: [
              {
                id: "clar-1",
                conversation_id: "conv-1",
                field_name: "supplier_gstin",
                reason: "Missing GSTIN",
                question_en: "Please confirm GSTIN.",
                question_ta: "சப்ளையர் GSTIN எண்ணை உறுதிப்படுத்தவும்.",
                question_sent: "சப்ளையர் GSTIN எண்ணை உறுதிப்படுத்தவும்.",
                status: "pending",
                answer_text: null,
                validated_value: null,
                answered_by: null,
                answered_at: null,
                created_at: new Date().toISOString(),
              },
            ],
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
        ]);
      }
      return jsonResponse([]);
    });

    render(<App />);

    // Error banner shown on 500 analytics failure
    await waitFor(() => {
      expect(screen.getByText(/Simulated analytics outage/i)).toBeInTheDocument();
    });

    // Approval Center -> Evidence -> ReconciliationPage
    fireEvent.click(screen.getByText("Exposure & Priority"));
    await waitFor(
      () => {
        expect(screen.getByText(/Potential Exposure \(Unreviewed\)/i)).toBeInTheDocument();
        expect(screen.getByText(/Duplicate Invoice Evidence/i)).toBeInTheDocument();
        expect(screen.getByText("CRITICAL")).toBeInTheDocument();
        expect(screen.getByText(/Export CSV/i)).toBeInTheDocument();
      },
      { timeout: 5000 }
    );

    fireEvent.click(screen.getByText("Multi-Channel Agent"));
    await waitFor(
      () => {
        expect(screen.getByText(/Multi-Channel Agent Intake/i)).toBeInTheDocument();
        expect(screen.getByText(/Record Mic/i)).toBeInTheDocument();
        expect(screen.getByText(/Not Configured/i)).toBeInTheDocument();
        expect(screen.getByText(/Pending Clarification Questions/i)).toBeInTheDocument();
      },
      { timeout: 5000 }
    );

    fireEvent.click(screen.getByText("Approval Center"));
    await waitFor(() => {
      expect(screen.getByText("INV-99")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Approve"));
    fireEvent.click(screen.getByText("Confirm"));
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([u]) => String(u).endsWith("/approvals/app-99/decision"))
      ).toBe(true);
    });

    fireEvent.click(screen.getByText("Evidence"));
    await waitFor(
      () => {
        expect(screen.getByText("Three-Document Summary Comparison")).toBeInTheDocument();
        expect(screen.getByText("PO-DEMO.pdf")).toBeInTheDocument();
        expect(screen.getByText("GRN-DEMO.pdf")).toBeInTheDocument();
        expect(screen.getByText("INV-DEMO.pdf")).toBeInTheDocument();
        expect(screen.getByText(/Invoice unit price exceeds PO price/i)).toBeInTheDocument();
      },
      { timeout: 5000 }
    );
  });
});
