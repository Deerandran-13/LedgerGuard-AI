from app.ai.sie_client import BaseSIEClient, get_sie_client


class EmbeddingsService:
    """Generates semantic embeddings for invoice line items and supplier descriptions."""

    def __init__(self, client: BaseSIEClient | None = None) -> None:
        self.client = client or get_sie_client()

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return self.client.embed(texts=texts)
