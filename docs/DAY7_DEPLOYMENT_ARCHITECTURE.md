# LedgerGuard AI — Day 7 Deployment Architecture

## Target Production Topology

```text
Browser
  └──▶ React + Vite Static Hosting (Vercel / Netlify)
         │  HTTPS + VITE_API_BASE_URL (no backend secrets)
         ▼
FastAPI Backend (Railway / Render / Container)
  ├──▶ PostgreSQL 16 Managed Database (DATABASE_URL, pooled SQLAlchemy + Alembic)
  ├──▶ Persistent Volume / Object Storage (UPLOAD_DIR mounted volume)
  ├──▶ Superlinked Inference Engine (SIE Serverless API, SIE_API_KEY backend-only)
  └──▶ Gemini API (GEMINI_API_KEY backend-only, deterministic fallback enabled)
```

## Security & Configuration Separation

| Setting | Development | Production |
| :--- | :--- | :--- |
| `ENVIRONMENT` | `development` | `production` |
| `DEBUG` | `true` / `false` | `false` (enforced) |
| `JWT_SECRET_KEY` | Dev placeholder allowed | Must be >= 32 chars and not default placeholder |
| `CORS_ORIGINS` | `http://localhost:5173`, `http://127.0.0.1:5173` | Explicit HTTPS frontend origins only (no `*`) |
| `DATABASE_URL` | `sqlite:///./ledgerguard_dev.db` or local PG16 | Managed `postgresql+psycopg://...` with pooling |
| `UPLOAD_DIR` | Local `./uploads` | Persistent disk mount (e.g., `/data/uploads`) |
| Secrets | Stored in `backend/.env` (gitignored) | Platform secret manager (backend-only) |
