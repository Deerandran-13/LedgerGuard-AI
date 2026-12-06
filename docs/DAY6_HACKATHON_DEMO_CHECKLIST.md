# LedgerGuard AI — Hackathon Demo Checklist

## Pre-Demo Readiness Checklist (Development / Demo Only)
- [x] Dedicated isolated `[DEMO]` organization (`[DEMO] Sahyadri MSME Manufacturing Ltd`, GSTIN `27AABLD0000D1Z5`)
- [x] Idempotent seeder (`python -m scripts.seed_demo`) populates 8 scenarios across 5 `[DEMO]` suppliers
- [x] Demo scenarios include:
  1. Fully matched transaction (`MATCHED`)
  2. Invoice unit price mismatch (`MISMATCHED`)
  3. Partial goods receipt (`PARTIALLY_MATCHED`)
  4. Supplier GSTIN mismatch (`MISMATCHED`)
  5. Uncertain semantic line-item match (`NEEDS_REVIEW`)
- [x] RBAC demo accounts (`demo-admin@msme.in`, `demo-manager@msme.in`, `demo-accountant@msme.in`, `demo-viewer@msme.in`) — **development/demo only**
- [x] No API keys, JWT secrets, or real supplier records exposed in UI or repository

---

## 3–5 Minute Live Demo Sequence

1. **Financial Intelligence Dashboard (45s)**
   - Sign in as `demo-manager@msme.in` (`ManagerPass123!`).
   - Show the 8 organization-scoped KPIs (`Total Invoice Value`, `Documents Processed`, `Total Reconciliations`, `Matched Transactions`, `Requiring Review`, `Discrepancy Exposure`, `Pending Approvals`, `Completed Approvals`) and 4 Recharts visualizations.
2. **Supplier Intelligence (45s)**
   - Open **Supplier Intelligence**, sort by `Discrepancies`, and highlight the transparent rule-based `observed_discrepancy_rate` indicator (`INSUFFICIENT_DATA` when `< 2` reconciliations).
   - Click into a `[DEMO]` supplier to show transaction history and mismatch trends.
3. **Evidence-Based Three-Way Reconciliation (60s)**
   - Open **Reconciliation**, show the **Three-Document Summary Comparison** (PO vs. GRN vs. Invoice), SIE semantic line-item matching, deterministic `Decimal` discrepancy cards with source references, and the separate Gemini Risk Explanation panel.
4. **Approval Center & RBAC Enforcement (45s)**
   - Open **Approval Center**, filter by `pending`, click **Evidence** to verify, and approve/reject with audit notes.
   - Optionally sign in as `demo-accountant@msme.in` (`Accountant123!`) to demonstrate read-only approval enforcement.
5. **Audit Trail (20s)**
   - Open **Audit Trail** to show immutable upload, extraction, reconciliation, and approval logs.
