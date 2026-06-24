# backend/tests/test_werewolf_observation.py
from app.games.werewolf.state import GameState
from app.games.werewolf.transcript import Transcript
from app.games.werewolf.observation import legal_targets, build_observation
from app.events.schemas import AgentInfo

ROSTER = [AgentInfo(id=i, name=i.upper(), persona="p") for i in ("a", "b", "c", "d")]
ROLES = {"a": "werewolf", "b": "villager", "c": "seer", "d": "werewolf"}


def _state():
    return GameState.new(ROSTER, ROLES)


def test_transcript_visibility_scoping():
    tx = Transcript()
    tx.add_public({"e": "public"})
    tx.add_wolves({"e": "wolf-chat"})
    tx.add_seer("c", {"e": "seer-result"})
    s = _state()
    assert tx.visible_to(s, "b") == [{"e": "public"}]                       # villager: public only
    assert tx.visible_to(s, "a") == [{"e": "public"}, {"e": "wolf-chat"}]   # wolf: + wolf chat
    assert tx.visible_to(s, "c") == [{"e": "public"}, {"e": "seer-result"}] # seer: + own result


def test_legal_targets_per_action():
    s = _state()
    assert set(legal_targets(s, "night_kill_vote", "a")) == {"b", "c"}  # living non-wolves
    assert set(legal_targets(s, "seer_check", "c")) == {"a", "b", "d"}  # living others
    assert set(legal_targets(s, "day_vote", "b")) == {"a", "c", "d"}    # living others
    assert legal_targets(s, "speak", "a") == []


def test_build_observation_hides_roles_and_scopes_transcript():
    s = _state()
    s.phase, s.round = "night", 1
    obs = build_observation(s, "a", [{"e": "wolf-chat"}])
    assert obs.self_id == "a" and obs.self_role == "werewolf"
    assert obs.phase == "night" and obs.round == 1
    assert set(obs.allies) == {"d"}  # fellow living wolf, excluding self
    assert obs.transcript == [{"e": "wolf-chat"}]
    # roster entries expose name + alive, never role
    entry = next(e for e in obs.roster if e.id == "b")
    assert entry.name == "B" and entry.alive is True
    assert not hasattr(entry, "role")
