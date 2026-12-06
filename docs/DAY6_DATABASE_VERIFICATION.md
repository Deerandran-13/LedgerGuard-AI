# LedgerGuard AI — Day 6 Database & PostgreSQL Verification

## Environment Status
- **PostgreSQL 16 Runtime Verification:** **BLOCKED** — Neither `docker` nor `psql` is installed on this Windows host (`Get-Command docker`, `Get-Command psql` returned empty).
- **SQLite Development Database (`backend/ledgerguard_dev.db`):** **VERIFIED** — Preserved intact with Alembic at `667238299af2 (head)`.

## Alembic Migration Chain Verified
1. `c8017fe2c4e3` — `initial_schema`
2. `a39763d8bd64` — `day2_document_extraction`
3. `c45f5aacd8fc` — `day3_three_way_reconciliation`
4. `667238299af2 (head)` — `day4_auth_org_gemini_risk`

## PostgreSQL 16 Schema Compatibility
- All JSON columns use `JSON().with_variant(JSONB(), "postgresql")` (`DocumentExtraction`, `Reconciliation`, `Discrepancy`).
- All primary keys and foreign keys use `Uuid(as_uuid=True)`.
- All monetary columns use `Numeric(14, 2)` / `Numeric(12, 3)` / `Numeric(5, 2)`.

## Exact Commands to Verify on a PostgreSQL 16 Host
```bash
docker compose up -d postgres
cd backend
export DATABASE_URL="postgresql+psycopg://ledgerguard:ledgerguard@localhost:5432/ledgerguard_test"
alembic upgrade head
python -m scripts.seed_demo
pytest -v
```
