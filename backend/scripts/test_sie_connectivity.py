"""Live connectivity test for Superlinked SIE Serverless using the official quickstart example.

Reads SIE_API_KEY from environment/.env without ever printing or exposing the key.
"""

import os
import sys
import time

from sie_sdk import SIEClient
from sie_sdk.types import Item

from app.core.config import get_settings


def main() -> int:
    settings = get_settings()
    api_key = os.environ.get("SIE_API_KEY") or settings.SIE_API_KEY
    if not api_key:
        print("AUTH_STATUS: MISSING_KEY — Set SIE_API_KEY in environment or .env before running.")
        return 2

    base_url = settings.SIE_BASE_URL
    model = settings.SIE_EMBED_MODEL
    print(f"Connecting to SIE Serverless ({base_url}) with model '{model}'...")

    client = SIEClient(base_url, api_key=api_key, timeout_s=settings.SIE_TIMEOUT_S)
    started = time.perf_counter()
    try:
        result = client.encode(model, [Item(text="hello, agents")])
        duration_ms = int((time.perf_counter() - started) * 1000)
        first = result[0] if isinstance(result, list) else result
        dense = first["dense"] if isinstance(first, dict) else getattr(first, "dense", None)
        req_meta = getattr(first, "request", None)
        req_id = getattr(req_meta, "request_id", None) or getattr(req_meta, "id", None)

        print("AUTH_STATUS: SUCCESS")
        print(f"MODEL: {model}")
        print(f"REQUEST_ID: {req_id}")
        print(f"DURATION_MS: {duration_ms}")
        print(f"EMBEDDING_DIM: {len(dense)}")
        print(f"FIRST_5_DIMS: {dense[:5].tolist() if hasattr(dense, 'tolist') else list(dense[:5])}")

        models = client.list_models()
        print(f"AVAILABLE_MODELS_COUNT: {len(models)}")
        for m in models[:15]:
            print(f"  - {getattr(m, 'id', getattr(m, 'name', str(m)))}")
        return 0
    except Exception as exc:
        print(f"CONNECTIVITY_ERROR ({type(exc).__name__}): {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
