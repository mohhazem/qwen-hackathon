import asyncio

import pytest

from app.players.circuit_breaker import CircuitBreaker
from app.players.qwen_client import QwenClient
from app.players.qwen_errors import QwenTerminalError


class FakeStatusError(Exception):
    def __init__(self, status_code, code):
        super().__init__("api error")
        self.status_code = status_code
        self.code = code


class FakeTransport:
    """Async transport double. Scripted outcomes: str -> returned, Exception -> raised,
    'sleep' -> sleeps forever. New signature carries model + extra_body."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0
        self.models: list[str] = []

    async def __call__(self, messages, temperature, response_format, model, extra_body):
        self.calls += 1
        self.models.append(model)
        outcome = self.outcomes[min(self.calls - 1, len(self.outcomes) - 1)]
        if outcome == "sleep":
            await asyncio.sleep(3600)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


async def _noop_sleep(_seconds):
    return None


def _client(transport, **kw):
    kw.setdefault("sleep", _noop_sleep)
    kw.setdefault("rand", lambda: 1.0)
    return QwenClient(transport, **kw)


async def test_complete_returns_transport_output_and_passes_model():
    t = FakeTransport(['{"ok": true}'])
    out = await _client(t).complete([], temperature=0.2, model="qwen-flash")
    assert out == '{"ok": true}'
    assert t.models == ["qwen-flash"]


async def test_retryable_error_retries_then_succeeds():
    t = FakeTransport([FakeStatusError(503, "InternalError"), "ok"])
    out = await _client(t, max_retries=4).complete([], temperature=0.2, model="m")
    assert out == "ok"
    assert t.calls == 2


async def test_terminal_quota_error_is_not_retried():
    t = FakeTransport([FakeStatusError(429, "AllocationQuota"), "ok"])
    with pytest.raises(QwenTerminalError):
        await _client(t, max_retries=4).complete([], temperature=0.2, model="m")
    assert t.calls == 1  # terminal -> no retry


async def test_retryable_exhausts_then_reraises_last():
    t = FakeTransport([FakeStatusError(503, "InternalError")])
    with pytest.raises(Exception) as ei:
        await _client(t, max_retries=2).complete([], temperature=0.2, model="m")
    assert not isinstance(ei.value, QwenTerminalError)  # transient, not terminal
    assert t.calls == 3  # 1 initial + 2 retries


async def test_open_circuit_short_circuits_without_calling_transport():
    cb = CircuitBreaker(threshold=1)
    cb.record_failure("m", terminal=True)
    t = FakeTransport(["unused"])
    with pytest.raises(QwenTerminalError):
        await _client(t, breaker=cb).complete([], temperature=0.2, model="m")
    assert t.calls == 0


async def test_timeout_is_retryable():
    t = FakeTransport(["sleep", "ok"])
    out = await _client(t, timeout=0.01, max_retries=2).complete([], temperature=0.2, model="m")
    assert out == "ok"
    assert t.calls == 2
