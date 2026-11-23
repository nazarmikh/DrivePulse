"""Replaceable cancellable streaming provider. No provider is contacted at import."""
from typing import Protocol, Callable, Awaitable


class StreamingProvider(Protocol):
    async def generate(self, request: dict, on_text: Callable[[str], Awaitable[None]]): ...
    async def close(self): ...


class AnthropicProvider:
    """Async SDK stream; cancellation leaves its context and closes the response."""
    def __init__(self, api_key, *, ledger=None):
        from anthropic import AsyncAnthropic
        from .spending import project_ledger
        self.ledger = ledger if ledger is not None else project_ledger()
        self.client = AsyncAnthropic(api_key=api_key, max_retries=0, timeout=120)

    async def generate(self, request, on_text):
        from .spending import BudgetedProvider
        return await BudgetedProvider(_SDKStream(self.client), self.ledger).generate(request,on_text)

    async def close(self):
        await self.client.close()


class _SDKStream:
    """Internal unguarded transport; public clients always use the shared allowance."""
    def __init__(self, client): self.client = client

    async def generate(self, request, on_text):
        async with self.client.messages.stream(**request) as stream:
            async for event in stream:
                # Never forward thinking deltas, signatures or raw provider events.
                if event.type == 'content_block_delta' and event.delta.type == 'text_delta':
                    await on_text(event.delta.text)
            return await stream.get_final_message()

    async def close(self):
        await self.client.close()
