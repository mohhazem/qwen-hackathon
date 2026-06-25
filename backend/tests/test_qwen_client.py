import asyncio

import pytest

from app.players.qwen_client import QwenClient


class FakeTransport:
    """Async transport double. Plays a scripted list of outcomes: a str is
    returned, an Exception subclass instance is raised, 'sleep' sleeps forever."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    async def __call__(self, messages, temperature, response_format):
        self.calls += 1
        outcome = self.outcomes[min(self.calls - 1, len(self.outcomes) - 1)]
        if outcome == "sleep":
            await asyncio.sleep(3600)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


async def test_complete_returns_transport_output():
    client = QwenClient(FakeTransport(["{\"ok\": true}"]))
    out = await client.complete([{"role": "user", "content": "hi"}], temperature=0.2)
    assert out == "{\"ok\": true}"


async def test_complete_retries_then_succeeds():
    transport = FakeTransport([RuntimeError("boom"), RuntimeError("boom"), "ok"])
    client = QwenClient(transport, max_retries=2)
    out = await client.complete([], temperature=0.2)
    assert out == "ok"
    assert transport.calls == 3  # 1 initial + 2 retries


async def test_complete_raises_after_exhausting_retries():
    transport = FakeTransport([RuntimeError("boom")])
    client = QwenClient(transport, max_retries=2)
    with pytest.raises(RuntimeError):
        await client.complete([], temperature=0.2)
    assert transport.calls == 3


async def test_complete_times_out():
    client = QwenClient(FakeTransport(["sleep"]), timeout=0.01, max_retries=0)
    with pytest.raises(asyncio.TimeoutError):
        await client.complete([], temperature=0.2)
