import asyncio

import pytest

from app.games.werewolf.observation import ActionSpace
from app.players.base import AgentDecision
from app.players.human import HumanPlayer
from app.store.human_sessions import HumanSessions


def _space(action_type="day_vote", targets=("bram", "casimir"), allow_abstain=True):
    return ActionSpace(action_type=action_type, targets=list(targets), allow_abstain=allow_abstain)


def test_sessions_create_returns_unique_tokens():
    s = HumanSessions()
    a = s.create("g", "aldric")
    b = s.create("g", "bram")
    assert a.token != b.token
    assert s.get(a.token).seat == "aldric"
    assert s.get("nope") is None


async def test_decide_resolves_when_a_decision_is_submitted():
    sessions = HumanSessions()
    sess = sessions.create("g", "aldric")
    player = HumanPlayer("aldric", sess.token, sessions, timeout=5)
    space = _space()
    player.arm(space)  # ctx.ask arms before announcing (Task 5)

    async def submit():
        await asyncio.sleep(0)  # let decide start awaiting
        sess.pending.future.set_result(AgentDecision(action={"type": "day_vote", "target": "bram"}))

    decision, _ = await asyncio.gather(player.decide(None, space), submit())
    assert decision.action == {"type": "day_vote", "target": "bram"}
    assert sess.pending is None  # cleared after the turn


async def test_decide_times_out_to_abstain_when_allowed():
    sessions = HumanSessions()
    sess = sessions.create("g", "aldric")
    player = HumanPlayer("aldric", sess.token, sessions, timeout=0.01)
    decision = await player.decide(None, _space(allow_abstain=True))
    assert decision.action == {"type": "day_vote", "target": None}  # abstained


async def test_decide_times_out_to_first_legal_when_abstain_forbidden():
    sessions = HumanSessions()
    sess = sessions.create("g", "aldric")
    player = HumanPlayer("aldric", sess.token, sessions, timeout=0.01)
    decision = await player.decide(None, _space(action_type="night_kill_vote",
                                                targets=("bram",), allow_abstain=False))
    assert decision.action == {"type": "night_kill_vote", "target": "bram"}


async def test_decide_times_out_to_silence_for_speak():
    sessions = HumanSessions()
    sess = sessions.create("g", "aldric")
    player = HumanPlayer("aldric", sess.token, sessions, timeout=0.01)
    decision = await player.decide(None, _space(action_type="speak", targets=(), allow_abstain=False))
    assert decision.action is None and decision.message
