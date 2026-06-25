"""The network seam for LLM calls: a per-call timeout + bounded retries around an
injected async transport. The real transport (over AsyncOpenAI -> DashScope) is built
lazily by build_openai_transport, so this module imports without `openai` installed and
the retry logic is testable with a fake transport (zero network)."""
import asyncio
from typing import Awaitable, Callable

Transport = Callable[[list[dict], float, "dict | None"], Awaitable[str]]


class QwenClient:
    def __init__(self, transport: Transport, *, timeout: float = 20.0, max_retries: int = 2) -> None:
        self._transport = transport
        self._timeout = timeout
        self._max_retries = max_retries

    async def complete(self, messages: list[dict], *, temperature: float,
                       response_format: dict | None = None) -> str:
        rf = response_format or {"type": "json_object"}
        last: Exception | None = None
        for _ in range(self._max_retries + 1):
            try:
                return await asyncio.wait_for(self._transport(messages, temperature, rf), self._timeout)
            except Exception as exc:  # timeout / transient API error -> retry, then surface
                last = exc
        assert last is not None
        raise last


def build_openai_transport(*, api_key: str, base_url: str, model: str) -> Transport:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    async def transport(messages: list[dict], temperature: float, response_format: dict | None) -> str:
        resp = await client.chat.completions.create(
            model=model, messages=messages, temperature=temperature, response_format=response_format,
        )
        return resp.choices[0].message.content or ""

    return transport
