# LedgerGuard AI

**Intelligent Invoice Reconciliation & Financial Risk Prevention Platform for Indian MSMEs**  
*Built for Infer-a-Thon by Superlinked × GeekRoom*

---

## Problem Statement

Indian MSMEs frequently lose working capital to invoice overbilling, unverified GST charges, duplicate supplier invoices, and manual three-way matching bottlenecks across Purchase Orders (PO), Goods Receipt Notes (GRN), and Supplier GST Invoices.

## Proposed Solution

LedgerGuard AI automates document intake, deterministic three-way matching (using exact `Decimal` arithmetic), discrepancy detection, duplicate warning generation, and human-in-the-loop approval workflows—with an immutable audit trail and zero autonomous payment execution.

---

## Technology Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS v4, Lucide React, Recharts
- **Backend:** Python, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
- **Database:** PostgreSQL 16 (via Docker Compose; SQLite supported for isolated local testing)
- **AI Architecture:** Superlinked Inference Engine (SIE) adapter (`mock` / `production`), Gemini API integration planned for Day 2 supplementary reasoning
- **Testing:** Pytest, Vitest, React Testing Library

---

## Architecture & Folder Structure

```text
LEDGERGUARD AI/
├── frontend/
│   ├── src/
│   │   ├── components/       # Reusable UI (common, dashboard, etc.)
│   │   ├── hooks/            # Live backend health polling hook
│   │   ├── pages/            # Dashboard, Document Upload, Reconciliation, Risk, Approvals, Audit Logs
│   │   ├── services/         # Typed REST client connected to FastAPI
│   │   ├── types/            # TypeScript interfaces
│   │   └── utils/            # INR currency & date formatters
│   └── package.json
├── backend/
│   ├── alembic/              # Database migrations
│   ├── app/
│   │   ├── ai/               # SIE client adapter & AI service abstractions
│   │   ├── api/v1/endpoints/ # Versioned FastAPI routes
│   │   ├── core/             # Settings, structured JSON logging, exception handlers
│   │   ├── db/models/        # 13 SQLAlchemy models (12 core + Document)
│   │   ├── engines/          # Deterministic Decimal three-way matching engine
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   ├── services/         # Business logic & audit logging
│   │   └── utils/            # Secure file upload & path traversal prevention
│   ├── scripts/              # Demonstration data seeder
│   ├── tests/                # Pytest suite
│   └── requirements.txt
├── sample_data/              # Demonstration JSON fixtures
├── docs/                     # SIE integration documentation
├── docker-compose.yml        # PostgreSQL 16 service
└── .env.example
```

---

## Day 1 Status: Completed vs. Planned

### Completed (Day 1)
- Monorepo structure with strict separation of frontend, backend, AI adapters, and DB models.
- SQLAlchemy 2.0 schema with UUID primary keys, timestamps, indexes, unique constraints, and `Numeric` financial columns, plus initial Alembic migration.
- FastAPI v1 endpoints: `/health`, `/dashboard/summary`, `/documents/upload`, `/documents`, `/suppliers`, `/reconciliation`, `/reconciliation/run`, `/approvals`, `/approvals/{id}/decision`, `/audit-logs`.
- Secure file upload validation (extension whitelist, 10 MB limit, filename sanitization, path traversal guard, SHA-256 checksum).
- React + TypeScript fintech dashboard connected to live backend APIs with loading/error states and live API health indicator.
- SIE adapter architecture (`MockSIEClient` and `ProductionSIEClient` strictly separated).
- Automated backend (Pytest) and frontend (Vitest + RTL) test suites.

### Planned (Day 2+)
- Live Superlinked Inference Engine (SIE) SDK integration once account verification is granted.
- Real PDF/image/XLSX OCR & structured line-item extraction pipeline.
- Gemini API supplementary risk explanation layer.
- User authentication & RBAC.

---

## SIE Integration Status

> **Important:** Superlinked signup verification is currently rejected for this developer account.  
> `SIE_MODE=mock` is active for local development. See [docs/sie_integration.md](docs/sie_integration.md) for full details.

---

## Setup & Startup Instructions

### 1. Environment Configuration
Copy `.env.example` to `.env` and adjust values as needed:
```bash
cp .env.example .env
```

### 2. Database Setup (PostgreSQL via Docker Compose)
```bash
docker compose up -d postgres
```
Run Alembic migrations from `backend/`:
```bash
cd backend
alembic upgrade head
```

### 3. Backend Startup
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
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
Backend:
```bash
cd backend
pytest -v
```
Frontend:
```bash
cd frontend
npm test
```
