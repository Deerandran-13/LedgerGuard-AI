# LedgerGuard AI — Hackathon Presentation Package

## A. Problem
Indian MSMEs often process Purchase Orders (PO), Goods Receipt Notes (GRN), and Supplier GST Invoices separately, making quantity overbilling, unit-price drift, GSTIN mismatches, and duplicate invoices difficult to detect before payment.

## B. Solution
LedgerGuard AI performs evidence-backed three-way verification across PO, GRN, and Supplier GST Invoices—combining OCR/PDF extraction, Superlinked Inference Engine (SIE) semantic matching, deterministic `Decimal` checks, Gemini risk narratives, and RBAC-gated human approvals.

## C. Technical Innovation
- **SIE Semantic Matching:** `Snowflake/snowflake-arctic-embed-l-v2.0` + `Qwen/Qwen3-Reranker-0.6B` match equivalent line-item descriptions across documents regardless of row order or wording differences.
- **Deterministic Financial Verification:** Python `Decimal` arithmetic authoritatively verifies quantities, unit prices, HSN/SAC codes, CGST/SGST/IGST, and grand totals.
- **Gemini Explanations:** `gemini-3.5-flash-lite` translates verified structured facts into plain-language audit narratives without ever altering amounts or outcomes.
- **Organization-Level Isolation & RBAC:** Multi-tenant JWT + `bcrypt` authentication with `ADMIN`, `FINANCE_MANAGER`, `ACCOUNTANT`, and `VIEWER` roles.
- **Auditable Decisions:** Immutable audit logs and locked human-verified extraction corrections.

## D. Differentiation
LedgerGuard AI is not a standalone OCR tool, a generic invoice tracker, a chatbot, or a naive diff viewer—AI never decides financial correctness, payments are never auto-executed, and every flagged discrepancy links back to exact expected/actual figures and source document references.

## E. 3–5 Minute Demo Script
1. **Problem Introduction (30s):** Explain MSME working-capital leakage across disconnected POs, GRNs, and GST invoices.
2. **Dashboard & Supplier Intelligence (60s):** Sign in as `demo-manager@msme.in`, show the 8 organization-scoped KPIs, Recharts trends, and transparent rule-based supplier discrepancy rates.
3. **Upload & Extraction Review (45s):** Upload a PO/GRN/Invoice, inspect extracted fields, and show manual correction preservation.
4. **Three-Way Reconciliation & AI Explanation (60s):** Inspect a `MATCHED` case and a `MISMATCHED` / `NEEDS_REVIEW` case showing SIE semantic matching, deterministic `Decimal` discrepancy cards, and the Gemini explanation panel.
5. **Human Approval & Audit Trail (45s):** Contrast `ACCOUNTANT` (read-only approvals) with `FINANCE_MANAGER` approving/rejecting with audit notes, then show the immutable Audit Trail.

## F. Architecture

```mermaid
flowchart LR
  Browser["Browser (React + TypeScript + Recharts)"] -->|HTTPS + VITE_API_BASE_URL| API["FastAPI Backend"]
  API --> Auth["JWT + bcrypt + Org Isolation + RBAC"]
  API --> OCR["PyMuPDF + RapidOCR + SIE GLiNER"]
  API --> Match["Three-Way Engine (SIE Embed/Rerank + Decimal)"]
  API --> Gem["Gemini Risk Narrator (Fallback-Safe)"]
  API --> DB[("PostgreSQL 16 / SQLite")]
  API --> Store["Persistent Document Storage"]
```

## G. Limitations
- Live PostgreSQL 16 runtime verification and live cloud deployment were not executed in this environment (`docker`/`psql` absent on local host; cloud deployment intentionally deferred).
- Automated live Chrome browser QA was blocked by missing `DevToolsActivePort`; frontend flows are verified via `tsc -b`, `vite build`, and Vitest + React Testing Library.
