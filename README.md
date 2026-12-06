Workflow: Indian MSME accounts payable and finance teams manually cross-check Purchase Orders (PO), Goods Receipt Notes (GRN), and Supplier GST Invoices in spreadsheets and email/WhatsApp threads—causing slow approvals, missed overbilling, and GST errors.  
Input: PO, GRN, and Supplier GST Invoice documents (digital/scanned PDF, PNG, JPG, JPEG) plus multi-channel intake via Web Text, Voice/Audio (English & Tamil), and WhatsApp Cloud API.  
Action: LedgerGuard AI extracts structured invoice fields with SIE (`urchade/gliner_multi-v2.1`), matches varied product descriptions across PO/GRN/Invoice using SIE embeddings and reranking (`Snowflake/snowflake-arctic-embed-l-v2.0`, `Qwen/Qwen3-Reranker-0.6B`), verifies quantities/prices/GST deterministically with Python `Decimal`, generates Gemini risk narratives, safety-guards outbound replies (`Qwen/Qwen3Guard-Gen-4B` + policy guard), and routes flagged items to Finance Manager approval.  
Proof: Side-by-side PO/GRN/Invoice comparison, exact `Decimal` discrepancy cards, SIE provider/model metadata, immutable Audit Logs, and automated Pytest/Vitest verification suites (including the 5-case multi-channel suite).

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

## System Architecture

```mermaid
flowchart LR
  UI["React + TypeScript + Recharts UI"] -->|JWT Bearer| API["FastAPI Backend"]
  API --> ORG["Org Isolation & RBAC"]
  API --> DOC["PyMuPDF + RapidOCR + SIE GLiNER"]
  API --> MATCH["Three-Way Engine (SIE Embed + Rerank + Decimal Checks)"]
  API --> GEM["Gemini Risk Narrator (Fallback-Safe)"]
  API --> DB[("PostgreSQL 16 / SQLite")]
  API --> AUDIT["Immutable Audit Trail"]
```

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
Backend (35 Pytest tests):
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

---

## Demo Accounts & Synthetic Dataset

Running `python scripts/seed_demo.py` (idempotent) creates a dedicated `[DEMO] Sahyadri MSME Manufacturing Ltd` organization (`27AABLD0000D1Z5`) with 5 fictional `[DEMO]` suppliers, 8 three-way reconciliation scenarios (matched, price/quantity/GST mismatches, partial delivery, duplicate invoice, uncertain semantic match), and 4 RBAC accounts:

| Role | Email | Password | Capabilities |
| :--- | :--- | :--- | :--- |
| **Admin** | `demo-admin@msme.in` | `AdminPass123!` | Full org admin, user management, upload, reconciliation, approvals |
| **Finance Manager** | `demo-manager@msme.in` | `ManagerPass123!` | Upload, reconciliation, approve/reject decisions |
| **Accountant** | `demo-accountant@msme.in` | `Accountant123!` | Upload, correct extractions, run reconciliation (read-only approvals) |
| **Viewer** | `demo-viewer@msme.in` | `ViewerPass123!` | Read-only dashboards, supplier intelligence, and audit trail |

---

## Presentation Demo Script (3–5 Minutes)

1. **Financial Intelligence Dashboard (45s):** Sign in as `demo-manager@msme.in`. Highlight the 8 organization-scoped KPIs (total invoice value processed, discrepancy exposure, pending approvals), date-range filtering, and the 4 Recharts charts (outcome distribution, monthly value vs. discrepancy exposure, discrepancy categories, and approval workflow).
2. **Supplier Intelligence (45s):** Open **Supplier Intelligence**, sort by discrepancies/value, and explain the transparent rule-based `observed_discrepancy_rate` indicator (`INSUFFICIENT_DATA` when fewer than 2 reconciliations exist—never an opaque AI score or unverified fraud claim). Click into a supplier to inspect transaction history and mismatch trends.
3. **Evidence-Based Reconciliation (60s):** Open **Reconciliation** from a flagged item. Show the Three-Document Summary Comparison (PO vs. GRN vs. Invoice), SIE semantic line-item matching, deterministic `Decimal` discrepancy cards with source references, and the separate Gemini Risk Explanation panel.
4. **Human-in-the-Loop Approval & RBAC (45s):** Open **Approval Center**, filter by `pending`, click **Evidence** to verify, and approve/reject with audit notes. Optionally sign in as `demo-accountant@msme.in` to show RBAC enforcement blocking unauthorized approval actions.

---

## Known Limitations

- **PostgreSQL 16 Verification:** `docker-compose.yml` and Alembic migrations target PostgreSQL 16 (`JSONB`), but live PostgreSQL execution could not be verified on this Windows host because `docker` and `psql` are not installed; local development and tests run on SQLite.
- **Automated Browser UI QA:** Live interactive Chrome DevTools verification could not run because Chrome remote debugging (`DevToolsActivePort`) was unavailable on this host; frontend behavior is covered by `tsc -b`, `vite build`, and Vitest + React Testing Library.
- **Live WhatsApp & Tamil Audio:** WhatsApp Business Cloud API (`WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`) is implemented as an official Graph API adapter with webhook signature + SSRF checks and `mock_unconfigured` fallback; live Meta delivery and live recorded Tamil audio transcription require external credentials and live audio verification.

---

## Multi-Channel Intake, Languages, Guard & Five-Case Suite

- **Supported Channels:** Web Text, Voice/Audio (`wav`, `mp3`, `ogg`, `m4a`, `webm`), WhatsApp Business Cloud API webhook, and Paper Documents (`PDF`, `PNG`, `JPG`, `JPEG`).
- **Supported Languages:** English (`en`) and Tamil (`ta`, Unicode detection + manual switcher), preserving numbers, GSTINs, dates, quantities, and monetary amounts verbatim.
- **Outgoing Guard:** Fail-closed deterministic policy guard blocking unauthorized payment claims, GSTIN/secret leakage, and unverified currency amounts, with optional `SIE_GUARD_MODEL=Qwen/Qwen3Guard-Gen-4B` integration.
- **Five-Case Suite (`backend/tests/test_day11_multichannel_and_five_cases.py`):** Covers (1) English text `MATCHED`, (2) messy product reference SIE matching, (3) unclear Tamil voice clarification, (4) scanned rule violation + WhatsApp HMAC/SSRF security, and (5) authorized human approval + guarded response.
- **Provider Setup:** See [DAY11_PROVIDER_SETUP.md](docs/DAY11_PROVIDER_SETUP.md) for `SIE_API_KEY`, `GEMINI_API_KEY`, and WhatsApp environment variables.

---

## Superlinked Inference Engine (SIE): Where It Is Used, Models & How It Helps

**How SIE Helps:** Indian MSME suppliers rarely use identical item names across POs, GRNs, and GST Invoices (e.g., `"12mm Steel Rod"` vs `"TMT Bar 12mm"`), and invoices arrive across PDFs, scans, chat, and WhatsApp. LedgerGuard AI uses **SIE Serverless (`sie-sdk`)** for **semantic understanding, entity extraction, and safety screening**, while keeping **100% of financial arithmetic in deterministic Python `Decimal`**—eliminating both brittle keyword failures and LLM math hallucinations.

| UI Interface Page | SIE Model ID | SIE SDK Method | Where Used in Codebase | How It Helps |
| :--- | :--- | :--- | :--- | :--- |
| **Document Upload & Document Preview** | `urchade/gliner_multi-v2.1` | `SIEClient.extract(...)` | [sie_client.py](backend/app/ai/sie_client.py#L461), [extraction_pipeline.py](backend/app/document_processing/extraction_pipeline.py) | Extracts structured entities (GSTIN, invoice/PO/GRN numbers, supplier, dates, line items) from OCR/PDF text |
| **Reconciliation Workspace** | `Snowflake/snowflake-arctic-embed-l-v2.0` | `SIEClient.encode(...)` | [sie_client.py](backend/app/ai/sie_client.py#L389), [three_way_matcher.py](backend/app/engines/three_way_matcher.py) | Encodes product descriptions into dense semantic vectors to retrieve candidate line-item matches across PO, GRN, and Invoice |
| **Reconciliation Workspace** | `Qwen/Qwen3-Reranker-0.6B` | `SIEClient.score(...)` | [sie_client.py](backend/app/ai/sie_client.py#L419), [three_way_matcher.py](backend/app/engines/three_way_matcher.py) | Cross-encoder reranking of messy/non-identical product descriptions before deterministic `Decimal` quantity, price, and GST checks |
| **Multi-Channel Agent** *(Web, Voice, WhatsApp)* | `Qwen/Qwen3Guard-Gen-4B` *(+ `urchade/gliner_multi-v2.1`)* | `SIEClient.generate(...)` | [guardrails.py](backend/app/ai/guardrails.py#L107), [agent_orchestrator.py](backend/app/services/agent_orchestrator.py) | Extracts invoice details from chat/voice/WhatsApp messages and safety-screens outgoing replies alongside the fail-closed deterministic policy guard |
| **Audit Logs** | `sie_provider` & `model_identifier` | Logged metadata | [extraction_pipeline.py](backend/app/document_processing/extraction_pipeline.py#L148-L167), [reconciliation_service.py](backend/app/services/reconciliation_service.py#L260-L262) | Records whether `SIE` or `mock` ran and which exact models were used for every extraction and reconciliation |
