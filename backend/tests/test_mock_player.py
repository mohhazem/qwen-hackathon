from app.players.base import AgentDecision
from app.players.mock import MockPlayer


async def test_returns_scripted_decisions_in_order():
    p = MockPlayer("a", [AgentDecision(message="one"), AgentDecision(message="two")])
    assert (await p.decide(None, None)).message == "one"
    assert (await p.decide(None, None)).message == "two"


async def test_fallback_after_exhaustion():
    p = MockPlayer("a", [])
    d = await p.decide(None, None)
    assert isinstance(d, AgentDecision)


def test_player_exposes_id():
    assert MockPlayer("ada", []).id == "ada"


def test_decision_action_optional():
    d = AgentDecision(message="x", action={"type": "vote", "target": "b"})
    assert d.action["target"] == "b"
    assert AgentDecision().message is None
