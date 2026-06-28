"""The network seam for LLM calls: ONE retry layer with full-jitter backoff, DashScope
error-code classification, and a per-model circuit breaker. The OpenAI SDK's own retries
are disabled (max_retries=0) so requests aren't multiplied. Terminal failures (quota/auth)
and an open circuit raise QwenTerminalError, which propagates past the per-turn fallback so
the engine can abort. The transport is injected, so retry logic is testable with zero network."""
import asyncio
import logging
import random
from collections.abc import Awaitable, Callable

from app.players.circuit_breaker import CircuitBreaker
from app.players.qwen_errors import QwenTerminalError, extract_status_and_code, is_terminal

logger = logging.getLogger(__name__)

Transport = Callable[..., Awaitable[str]]


class QwenClient:
    def __init__(self, transport: Transport, *, timeout: float = 30.0, max_retries: int = 4,
                 base_delay: float = 0.5, max_delay: float = 30.0,
                 breaker: CircuitBreaker | None = None,
                 sleep: Callable[[float], Awaitable] = asyncio.sleep,
                 rand: Callable[[], float] = random.random) -> None:
        self._transport = transport
        self._timeout = timeout
        self._max_retries = max_retries
        self._base_delay = base_delay
        self._max_delay = max_delay
        self._breaker = breaker
        self._sleep = sleep
        self._rand = rand

    async def complete(self, messages: list[dict], *, temperature: float, model: str,
                       response_format: dict | None = None, extra_body: dict | None = None) -> str:
        rf = response_format or {"type": "json_object"}
        if self._breaker is not None and not self._breaker.allow(model):
            raise QwenTerminalError(f"circuit open for model {model}", code="circuit_open")

        last: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                out = await asyncio.wait_for(
                    self._transport(messages, temperature, rf, model, extra_body), self._timeout)
                if self._breaker is not None:
                    self._breaker.record_success(model)
                return out
            except asyncio.TimeoutError as exc:
                last = exc  # timeout is retryable
                if self._breaker is not None:
                    self._breaker.record_failure(model)
            except Exception as exc:
                status, code = extract_status_and_code(exc)
                if is_terminal(status, code):
                    if self._breaker is not None:
                        self._breaker.record_failure(model, terminal=True)
                    raise QwenTerminalError(str(exc), code=code) from exc
                last = exc
                if self._breaker is not None:
                    self._breaker.record_failure(model)
            if attempt < self._max_retries:
                await self._sleep(self._backoff(attempt))
        assert last is not None
        raise last

    def _backoff(self, attempt: int) -> float:
        # full jitter: random(0, min(cap, base * 2**attempt))
        ceil = min(self._max_delay, self._base_delay * (2 ** attempt))
        return self._rand() * ceil


def build_openai_transport(*, api_key: str, base_url: str) -> Transport:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=api_key, base_url=base_url, max_retries=0)  # we own retries

    async def transport(messages, temperature, response_format, model, extra_body) -> str:
        resp = await client.chat.completions.create(
            model=model, messages=messages, temperature=temperature,
            response_format=response_format, extra_body=extra_body or {},
        )
        _log_cache_usage(model, resp)
        return resp.choices[0].message.content or ""

    return transport


def _log_cache_usage(model: str, resp) -> None:
    try:
        details = getattr(resp.usage, "prompt_tokens_details", None)
        cached = getattr(details, "cached_tokens", None)
        if cached is not None:
            logger.info("qwen cache: model=%s prompt=%s cached=%s",
                        model, resp.usage.prompt_tokens, cached)
    except Exception:  # instrumentation must never break a call
        pass
