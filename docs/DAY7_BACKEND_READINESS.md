# LedgerGuard AI — Day 7 Backend Production Readiness

## Startup & Health Checks
- **Production Command:**
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 2
  ```
- **Liveness Probe:** `GET /api/v1/health`
- **Readiness Probe:** `GET /api/v1/health/ready` (verifies `SELECT 1` on database and `UPLOAD_DIR` directory availability).

## Security Hardening (`ENVIRONMENT=production`)
- Enforced in `backend/app/core/config.py`:
  - `DEBUG` must be `false`.
  - `JWT_SECRET_KEY` must be at least 32 characters and must not equal the development default.
  - `CORS_ORIGINS` must list explicit origins and cannot contain `*`.
  - OpenAPI/Swagger UI (`/docs`, `/openapi.json`) disabled automatically in production when `DEBUG=false`.
- Passwords hashed with `bcrypt`; error handlers return structured JSON without stack traces or secret values.

## Database & Persistent Storage
- SQLAlchemy uses `pool_pre_ping=True`, `pool_size=10`, `max_overflow=20`, and `pool_recycle=1800` for PostgreSQL 16.
- Schema changes are managed exclusively through Alembic (`alembic upgrade head`).
- `UPLOAD_DIR` stores validated PDF/image files using UUID filenames and SHA-256 checksums. On ephemeral container platforms (e.g., Railway/Render), mount a persistent disk volume to `UPLOAD_DIR` (e.g., `/data/uploads`) so uploaded source documents survive restarts.

## AI Service Resilience
- Missing `SIE_API_KEY` or `GEMINI_API_KEY` triggers deterministic fallbacks without crashing document extraction or three-way reconciliation.
- Timeouts (`SIE_TIMEOUT_S=30.0`, `GEMINI_TIMEOUT_S=30.0`) are configurable; Gemini prompts exclude supplier GSTINs, personal data, and secrets.
