from typing import Any

from app.ai.sie_client import BaseSIEClient, get_sie_client


class RerankerService:
    """Reranks candidate product reference matches across PO, GRN, and Invoice lines."""

    def __init__(self, client: BaseSIEClient | None = None) -> None:
        self.client = client or get_sie_client()

    def rerank_candidates(
        self, query: str, candidates: list[str], top_k: int = 5
    ) -> list[dict[str, Any]]:
        return self.client.rerank(query=query, candidates=candidates, top_k=top_k)
