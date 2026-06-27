import json

import pytest

from app.games.werewolf.beliefs import BeliefState
from app.games.werewolf.observation import ActionSpace, Observation, RosterEntry
from app.players.qwen_player import QwenPlayer
from app.players.qwen_errors import QwenTerminalError
from tests.fakes import FakeClient


def _obs(self_role="villager", phase="day_vote"):
    return Observation(
        self_id="bram", self_role=self_role, phase=phase, round=1,
        roster=[RosterEntry(id="aldric", name="Aldric", alive=True),
                RosterEntry(id="bram", name="Bram", alive=True)],
        allies=[], transcript=[],
    )


def _space(action_type="day_vote", targets=("aldric",), allow_abstain=True):
    return ActionSpace(action_type=action_type, targets=list(targets), allow_abstain=allow_abstain)


async def test_decide_parses_action_and_message_and_forces_type():
    reply = json.dumps({
        "private_reasoning": "aldric is sketchy",
        "updated_beliefs": {"suspicion": {"aldric": 0.9}},
        "action": {"type": "speak", "target": "aldric"},  # wrong type on purpose
        "message": "I vote Aldric.",
    })
    player = QwenPlayer("bram", FakeClient(reply))
    decision = await player.decide(_obs(), _space("day_vote"))
    assert decision.message == "I vote Aldric."
    assert decision.action == {"type": "day_vote", "target": "aldric"}  # type forced to asked
    assert decision.telemetry["fallback"] is False
    assert decision.telemetry["private_reasoning"] == "aldric is sketchy"
    assert decision.telemetry["beliefs"]["suspicion"] == {"aldric": 0.9}


async def test_decide_talk_action_has_no_action_target():
    reply = json.dumps({"updated_beliefs": {}, "message": "Good morning."})
    player = QwenPlayer("bram", FakeClient(reply))
    decision = await player.decide(_obs(phase="day_discussion"), _space("speak", targets=()))
    assert decision.message == "Good morning."
    assert decision.action is None


async def test_beliefs_persist_across_calls():
    player = QwenPlayer("bram", FakeClient(json.dumps(
        {"updated_beliefs": {"suspicion": {"aldric": 0.7}, "notes": "watch aldric"}, "message": "hm"})))
    await player.decide(_obs(phase="day_discussion"), _space("speak", targets=()))
    assert player.beliefs.suspicion == {"aldric": 0.7}
    assert player.beliefs.notes == "watch aldric"
    # the next prompt must include the persisted beliefs
    await player.decide(_obs(), _space("day_vote"))
    second_user_prompt = player._client.calls[1]["messages"][1]["content"]
    assert "watch aldric" in second_user_prompt


async def test_fallback_on_unparseable_json():
    player = QwenPlayer("bram", FakeClient("this is not json"), beliefs=BeliefState(notes="keep"))
    decision = await player.decide(_obs(), _space("day_vote"))
    assert decision.telemetry["fallback"] is True
    assert decision.action == {"type": "day_vote", "target": None}  # engine will clamp
    assert decision.message is None
    assert player.beliefs.notes == "keep"  # beliefs untouched on fallback


async def test_fallback_on_client_error():
    player = QwenPlayer("bram", FakeClient(TimeoutError("slow")))
    decision = await player.decide(_obs(), _space("day_vote"))
    assert decision.telemetry["fallback"] is True


async def test_first_object_extraction_when_json_has_prose():
    reply = "Sure! Here you go:\n{\"updated_beliefs\": {}, \"action\": {\"target\": \"aldric\"}, \"message\": \"ok\"}\nDone."
    player = QwenPlayer("bram", FakeClient(reply))
    decision = await player.decide(_obs(), _space("day_vote"))
    assert decision.telemetry["fallback"] is False
    assert decision.action == {"type": "day_vote", "target": "aldric"}


class RaisingClient:
    def __init__(self, exc): self.exc = exc; self.calls = []
    async def complete(self, messages, *, temperature, model=None, response_format=None, extra_body=None):
        self.calls.append(model)
        raise self.exc


async def test_speak_routes_to_discussion_model_non_thinking():
    player = QwenPlayer("bram", FakeClient('{"message": "hi"}'),
                        discussion_model="disc-model", action_model="act-model")
    await player.decide(_obs(phase="day_discussion"), _space("speak", targets=()))
    call = player._client.calls[0]
    assert call["model"] == "disc-model"
    assert call["extra_body"] == {"enable_thinking": False}


async def test_vote_routes_to_action_model():
    player = QwenPlayer("bram", FakeClient('{"action": {"target": "aldric"}, "message": "x"}'),
                        discussion_model="disc-model", action_model="act-model")
    await player.decide(_obs(), _space("day_vote"))
    assert player._client.calls[0]["model"] == "act-model"


async def test_terminal_error_propagates_not_fallback():
    player = QwenPlayer("bram", RaisingClient(QwenTerminalError("quota", code="AllocationQuota")))
    with pytest.raises(QwenTerminalError):
        await player.decide(_obs(), _space("day_vote"))


async def test_transient_error_still_falls_back():
    player = QwenPlayer("bram", RaisingClient(RuntimeError("blip")))
    decision = await player.decide(_obs(), _space("day_vote"))
    assert decision.telemetry["fallback"] is True
