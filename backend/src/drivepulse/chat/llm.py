"""LLM client construction."""

import anthropic

from drivepulse.config import Settings


def create_client(settings: Settings) -> anthropic.Anthropic:
    """Build the Anthropic client. The API key stays on the backend."""
    return anthropic.Anthropic(api_key=settings.anthropic_api_key.get_secret_value())
