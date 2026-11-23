"""LLM client construction."""

import anthropic

from drivepulse.config import Settings


def create_client(settings: Settings) -> anthropic.Anthropic:
    """Build the Anthropic client. The API key stays on the backend."""
    from drivepulse.chat.api.spending import BudgetedMessages, project_ledger
    ledger = project_ledger()
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value(), max_retries=0, timeout=120)
    client.messages = BudgetedMessages(client.messages, ledger)
    return client
