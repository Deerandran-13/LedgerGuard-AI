from typing import Any

from app.ai.sie_client import BaseSIEClient, get_sie_client


class GuardrailsService:
    """Validates AI outputs to ensure human-in-the-loop financial safety."""

    def __init__(self, client: BaseSIEClient | None = None) -> None:
        self.client = client or get_sie_client()

    def validate_message(self, message: str) -> dict[str, Any]:
        return self.client.check_guardrails(message=message)
