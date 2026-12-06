# LedgerGuard AI — Day 6 Codebase Audit

## Scope Reviewed
- Backend API endpoints (`auth.py`, `documents.py`, `reconciliation.py`, `approvals.py`, `analytics.py`, `suppliers.py`, `dashboard.py`, `audit_logs.py`, `health.py`)
- Security & RBAC (`app/core/security.py`, `app/utils/file_security.py`, `app/document_processing/file_validator.py`)
- SQLAlchemy models & Alembic migrations (`app/db/models/*`, `alembic/versions/*`)
- Three-way financial matching (`app/engines/three_way_matcher.py`)
- AI integration (`app/ai/sie_client.py`, `app/ai/gemini_explainer.py`)
- Frontend routing & API integration (`src/App.tsx`, `src/services/api.ts`, `src/pages/*`)

---

## Findings & Fixes Applied

| # | Area | Finding | Severity | Action Taken |
| :- | :--- | :--- | :--- | :--- |
| 1 | `dashboard.py` (`GET /api/v1/dashboard/summary`) | `total_invoices_processed` queried `func.count(Invoice.id)` without `organization_id` scoping because the legacy `invoices` table has no `organization_id`. | Medium (Cross-org metric leak) | Scoped `total_invoices_processed` to `Document` (`organization_id == org_id`, `category == "INVOICE"`) when `org_id` is present. |
| 2 | `reconciliation.py` (`GET /api/v1/reconciliation`) | Unbounded list query with no `limit`/`offset` pagination. | Low (Performance) | Added bounded `limit` (default `100`, max `500`) and `offset` query parameters. |
| 3 | `approvals.py` (`GET /api/v1/approvals`) | Legacy `GET /api/v1/approvals` endpoint has no `limit` (while `/approvals/queue` and `/approvals/pending` already paginate). | Low | Left untouched to preserve Day 1 API contract; UI uses `/approvals/queue`. |
| 4 | `suppliers.py` (`GET /api/v1/suppliers`) | Legacy `GET /api/v1/suppliers` lists the shared `suppliers` master table without org scoping; Day 5 `GET /api/v1/suppliers/intelligence` and `/{key}/analytics` are strictly scoped to `current_user.organization_id`. | Info | Preserved legacy endpoint for backward compatibility; UI uses `/suppliers/intelligence`. |
| 5 | `three_way_matcher.py` & `gemini_explainer.py` | Deterministic `Decimal` arithmetic is isolated from SIE and Gemini; Gemini receives only structured summary facts without GSTINs, personal identifiers, or API keys. | Verified Safe | Covered in Day 6 Financial & AI Reliability tests. |
| 6 | Database Indexes | `organization_id`, `category`, `sha256_checksum`, `extraction_status`, `status`, `outcome`, `risk_level`, `reconciliation_id`, `actor_id`, `action`, `entity_id` are all indexed in SQLAlchemy models. | Verified Safe | No missing critical indexes found. |
