# Superlinked Inference Engine (SIE) Integration Architecture & Status

## Current Account & Integration Status

- **Status:** Mock Adapter Active (`SIE_MODE=mock`)
- **Blocker:** Superlinked signup verification is currently rejected for this developer account.
- **Policy:** No SIE credentials are assumed, no SIE endpoints are invented, and no live SIE API responses are fabricated.

## Architecture (`backend/app/ai/`)

All AI capabilities are isolated behind the `BaseSIEClient` interface in `backend/app/ai/sie_client.py`:

1. `MockSIEClient` (`SIE_MODE=mock`): Clearly labelled local development adapter (`adapter: "MOCK_SIE"`) used for unit testing and local development without credentials.
2. `ProductionSIEClient` (`SIE_MODE=production`): Strict production placeholder that raises `SIEAccessBlockedError` (HTTP 503) until verified SIE account access and the official Superlinked SIE SDK are available.

### Integration Points Prepared

| Module | Purpose |
| --- | --- |
| `extractor.py` | Structured field extraction from PO, GRN, and Supplier GST Invoices |
| `embeddings.py` | Semantic vector embeddings for line items and supplier descriptions |
| `reranker.py` | Candidate product reference reranking across PO/GRN/Invoice |
| `classifier.py` | Document category and discrepancy risk classification |
| `guardrails.py` | Financial safety guardrails ensuring human-in-the-loop approval |

## Activating Production SIE

Once Superlinked account verification is approved:
1. Install the official Superlinked SIE SDK in `backend/requirements.txt`.
2. Implement the SDK calls inside `ProductionSIEClient` in `backend/app/ai/sie_client.py`.
3. Set `SIE_MODE=production` and `SIE_API_KEY=<your_key>` in `.env`.
