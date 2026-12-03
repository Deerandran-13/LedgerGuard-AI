# Superlinked Inference Engine (SIE) Integration Architecture & Status

## Current Account & Integration Status

- **Status:** Connected to **SIE Serverless** (`https://api.superlinked.com`) via `sie-sdk==0.11.5`.
- **Modes:**
  - `SIE_MODE=production` (`ProductionSIEClient`): Live inference via `SIEClient` using `SIE_API_KEY` from backend environment.
  - `SIE_MODE=mock` (`MockSIEClient`): Local development & unit-test fallback without credentials.

## Verified Live Serverless Models (from `client.list_models()`, 54 models available)

| LedgerGuard AI Capability | SIE Operation | Verified Model ID |
| --- | --- | --- |
| Semantic Embeddings | `client.encode()` | `Snowflake/snowflake-arctic-embed-l-v2.0` (1024-dim dense) / `BAAI/bge-m3` |
| Product Match Reranking | `client.score()` | `Qwen/Qwen3-Reranker-0.6B` / `Qwen/Qwen3-Reranker-4B` |
| Structured Field Extraction (NER) | `client.extract()` | `urchade/gliner_multi-v2.1` / `fastino/gliner2-large-v1` |
| Document Classification | `client.extract()` | `MoritzLaurer/deberta-v3-large-zeroshot-v2.0` |
| Document Layout / OCR (Serverless) | `client.extract()` | `docling`, `docling:ocr`, `lightonai/LightOnOCR-3-4B` |

## Safety & Financial Integrity

- `SIE_API_KEY` is read exclusively by the Python backend from environment variables / `.env` and is never logged or exposed to the React frontend.
- Deterministic Python `Decimal` validation remains responsible for GST calculations, quantities, totals, and financial correctness.
- SIE inference never independently approves payments or declares fraud.
