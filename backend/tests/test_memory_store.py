from app.events.schemas import GameSummary
from app.store.memory_store import (
    MemoryDecisionStore,
    MemoryEventStore,
    MemoryGameRepo,
    MemoryTruthStore,
)


async def test_next_seq_is_monotonic_per_game():
    s = MemoryEventStore()
    assert [await s.next_seq("g") for _ in range(3)] == [1, 2, 3]
    assert await s.next_seq("h") == 1


async def test_append_and_range_after_seq():
    s = MemoryEventStore()
    await s.append("g", {"seq": 1})
    await s.append("g", {"seq": 2})
    assert [e["seq"] for e in await s.range("g")] == [1, 2]
    assert [e["seq"] for e in await s.range("g", 1)] == [2]


async def test_subscribe_yields_live_then_stops_on_close():
    s = MemoryEventStore()
    got = []
    async with s.subscribe("g") as live:
        await s.append("g", {"seq": 1})
        await s.close("g")
        async for ev in live:
            got.append(ev)
    assert got == [{"seq": 1}]


async def test_subscribe_after_close_ends_immediately():
    s = MemoryEventStore()
    await s.close("g")
    async with s.subscribe("g") as live:
        got = [ev async for ev in live]
    assert got == []


async def test_repo_list_newest_first_and_status_filter():
    r = MemoryGameRepo()
    await r.create(GameSummary(game_id="a", game_type="werewolf", status="ended", created_at="2026-01-01"))
    await r.create(GameSummary(game_id="b", game_type="werewolf", status="running", created_at="2026-01-02"))
    assert [g.game_id for g in await r.list()] == ["b", "a"]
    assert [g.game_id for g in await r.list(status="ended")] == ["a"]
    await r.set_status("b", "ended")
    assert (await r.get("b")).status == "ended"


async def test_truth_and_decision_stores():
    t = MemoryTruthStore()
    await t.set("g", "role:a", "werewolf")
    assert await t.get("g", "role:a") == "werewolf"
    d = MemoryDecisionStore()
    await d.record("g", {"agent_id": "a"})
    assert await d.all("g") == [{"agent_id": "a"}]


from app.events import audience as aud


async def test_append_defaults_to_public_audience():
    store = MemoryEventStore()
    await store.append("g", {"seq": 1, "game_id": "g", "type": "x", "ts": "t", "payload": {}})
    assert store.audience_for("g", 1) == aud.PUBLIC


async def test_append_stores_explicit_audience():
    store = MemoryEventStore()
    a = aud.shared("alice")
    await store.append("g", {"seq": 1, "game_id": "g", "type": "x", "ts": "t", "payload": {}}, a)
    assert store.audience_for("g", 1) == a
    assert store.audience_for("g", 99) == aud.PUBLIC  # unknown seq -> public
