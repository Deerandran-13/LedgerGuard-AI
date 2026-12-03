# LedgerGuard AI

**Intelligent Invoice Reconciliation & Financial Risk Prevention Platform for Indian MSMEs**  
*Built for Infer-a-Thon by Superlinked × GeekRoom*

---

## Problem Statement

Indian MSMEs frequently lose working capital to invoice overbilling, unverified GST charges, duplicate supplier invoices, and slow manual matching across **Purchase Orders (PO)**, **Goods Receipt Notes (GRN)**, and **Supplier GST Invoices**. Traditional keyword scripts break when product descriptions vary across documents, while naive LLM-only pipelines risk arithmetic hallucinations.

---

## Solution Overview

LedgerGuard AI separates **AI understanding** from **deterministic financial verification**:

1. **Multi-Format Document Intelligence:** Securely ingests PDFs (digital and scanned) and images (`PNG`, `JPG`, `JPEG`) using magic-byte validation, PyMuPDF text/table extraction, Pillow preprocessing, and RapidOCR.
2. **Hybrid Entity Extraction:** Combines **Superlinked Inference Engine (SIE) Serverless** (`urchade/gliner_multi-v2.1`) with deterministic Indian GST/INR parsing and strict Pydantic v2 validation—preserving missing fields as `null` and flagging source conflicts for human review.
3. **Three-Way Financial Reconciliation:** Uses **SIE Serverless embeddings** (`Snowflake/snowflake-arctic-embed-l-v2.0`) and **reranking** (`Qwen/Qwen3-Reranker-0.6B`) to match equivalent product descriptions across PO, GRN, and Invoice, while **Python `Decimal` arithmetic** authoritatively verifies quantities, unit prices, HSN/SAC codes, CGST/SGST/IGST, and grand totals.
4. **Supplementary Risk Explanation:** Uses **Gemini (`gemini-3.5-flash-lite`)** (with a deterministic fallback) to translate deterministic discrepancies into clear audit narratives—without ever altering amounts, outcomes, or executing payments.
5. **Enterprise Security & Human-in-the-Loop Control:** Enforces JWT authentication, `bcrypt` password hashing, multi-tenant organization isolation, Role-Based Access Control (`ADMIN`, `FINANCE_MANAGER`, `ACCOUNTANT`, `VIEWER`), locked human-verified corrections, and an immutable audit trail.

---

## End-to-End Workflow

```text
1. Upload & Validate        2. Extract & Validate         3. Three-Way Match
   PO / GRN / Invoice  ───▶    PyMuPDF + RapidOCR    ───▶    SIE Embeddings & Rerank
   (Magic-byte & size          + SIE GLiNER + Decimal        + Deterministic Decimal
    checks, UUID store)         GSTIN / Total Checks          Qty, Price & GST Checks
                                                                       │
6. Immutable Audit Log      5. Human Review (RBAC)        4. Risk Narrative
   Tracks uploads, AI  ◀───    FINANCE_MANAGER /     ◀───    Gemini Risk Explanation
   runs & human decisions      ADMIN Approve / Reject        (with safe fallback)
```

### Reconciliation Outcomes
- `MATCHED`: All document references, line items, quantities, prices, and GST totals match.
- `MATCHED_WITH_TOLERANCE`: Variance falls within configured price/amount tolerance thresholds.
- `PARTIALLY_MATCHED`: Partial delivery or partial invoicing with no overbilling or tax errors.
- `NEEDS_REVIEW`: Uncertain semantic match, missing fields, or extraction conflicts requiring human verification.
- `MISMATCHED`: Quantity exceeds GRN, unit-price/GST mismatch, duplicate invoice, or missing PO/GRN.
- `INSUFFICIENT_DOCUMENTS`: Fewer than two documents or missing Supplier Invoice.

---

## Technology Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS v4, Lucide React, Recharts
- **Backend:** Python 3.14, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
- **Database:** PostgreSQL 16 (Docker Compose) with SQLite supported for local development/testing
- **AI & Document Intelligence:**
  - **Superlinked Inference Engine (SIE) Serverless** (`sie-sdk`): `Snowflake/snowflake-arctic-embed-l-v2.0`, `Qwen/Qwen3-Reranker-0.6B`, `urchade/gliner_multi-v2.1` (with `mock` adapter fallback)
  - **Gemini API** (`google-genai`): `gemini-3.5-flash-lite` (with deterministic fallback)
  - **PDF & OCR:** PyMuPDF (`pymupdf`), `pypdf`, Pillow, RapidOCR (`rapidocr-onnxruntime`)
- **Security:** `bcrypt` password hashing, `PyJWT` (`HS256`) Bearer tokens, RBAC, organization-level isolation
- **Testing:** Pytest, Vitest, React Testing Library

---

## Architecture & Folder Structure

```text
LEDGERGUARD AI/
├── frontend/
│   ├── src/
│   │   ├── components/         # Reusable UI (Sidebar, StatusBadge, MetricCard, ErrorBanner)
│   │   ├── hooks/              # Live backend health polling hook
│   │   ├── pages/              # Login, Dashboard, Document Upload, Document Preview,
│   │   │                       # Reconciliation Workspace, Risk Analysis, Approval Center, Audit Logs
│   │   ├── services/           # Authenticated REST client
│   │   ├── types/              # TypeScript interfaces
│   │   └── utils/              # INR currency & date formatters
│   └── package.json
├── backend/
│   ├── alembic/                # Database schema migrations
│   ├── app/
│   │   ├── ai/                 # SIE Serverless adapter, Gemini risk explainer & guardrails
│   │   ├── api/v1/endpoints/   # Auth, Health, Dashboard, Documents, Reconciliation, Approvals, Audit Logs
│   │   ├── core/               # Settings, JWT/RBAC security, structured JSON logging, error handlers
│   │   ├── db/models/          # SQLAlchemy ORM models (Organization, User, Supplier, PO/GRN/Invoice,
│   │   │                       # Document, DocumentExtraction, Reconciliation, Discrepancy, Approval, AuditLog)
│   │   ├── document_processing/# File validator, PDF/table extractor, image preprocessor, OCR, classifier, schema validator
│   │   ├── engines/            # Three-way reconciliation engine (SIE semantic + Decimal checks)
│   │   ├── schemas/            # Pydantic request/response schemas
│   │   └── services/           # Reconciliation orchestration & audit logging
│   ├── scripts/                # Demo seeder, SIE connectivity check, synthetic benchmark, PostgreSQL verifier
│   ├── tests/                  # Pytest suite (31 tests)
│   └── requirements.txt
├── sample_data/                # Demonstration JSON fixtures
├── docs/                       # SIE integration documentation
├── docker-compose.yml          # PostgreSQL 16 service
└── .env.example
```

---

## Role-Based Access Control (RBAC)

| Role | Capabilities |
| --- | --- |
| `ADMIN` | Organization & user management, document upload/extraction, reconciliation, and final review/approval |
| `FINANCE_MANAGER` | Document upload/extraction, reconciliation, and final approve/reject decisions |
| `ACCOUNTANT` | Document upload/extraction, manual field correction, and running three-way reconciliation |
| `VIEWER` | Read-only access to dashboards, documents, reconciliations, and audit logs |

---

## Setup & Startup Instructions

### 1. Environment Configuration
Copy `.env.example` to `backend/.env` and configure your keys:
```bash
cp .env.example backend/.env
```
Key variables:
- `DATABASE_URL` (PostgreSQL 16 or local SQLite)
- `SIE_MODE` (`production` or `mock`) and `SIE_API_KEY`
- `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-3.5-flash-lite`
- `JWT_SECRET_KEY`

### 2. Database Setup (PostgreSQL 16 via Docker Compose)
```bash
docker compose up -d postgres
cd backend
alembic upgrade head
```
*(For local SQLite development without Docker, set `DATABASE_URL=sqlite:///./ledgerguard_dev.db` before running `alembic upgrade head`.)*

### 3. Backend Startup
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/seed_demo.py
uvicorn app.main:app --reload --port 8000
```

### 4. Frontend Startup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 5. Running Tests
Backend (31 Pytest tests):
```bash
cd backend
pytest -v
```
Frontend (TypeScript build + Vitest):
```bash
cd frontend
npm run build
npm test
```
