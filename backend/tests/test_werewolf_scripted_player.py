from app.games.werewolf.observation import ActionSpace, Observation, RosterEntry
from app.players.mock import ScriptedPlayer, random_legal_policy


def _space(action_type, targets):
    return ActionSpace(action_type=action_type, targets=targets, allow_abstain=True)


def _obs(self_id="a"):
    return Observation(self_id=self_id, self_role="werewolf", phase="night", round=1,
                       roster=[RosterEntry(id="a", name="A", alive=True),
                               RosterEntry(id="b", name="B", alive=True)],
                       allies=[], transcript=[])


async def test_mapping_policy_keys_off_action_type():
    p = ScriptedPlayer("a", {"night_kill_vote": {"target": "b"}, "speak": {"message": "hello"}})
    d = await p.decide(_obs(), _space("night_kill_vote", ["b"]))
    assert d.action == {"type": "night_kill_vote", "target": "b"}
    d2 = await p.decide(_obs(), _space("speak", []))
    assert d2.message == "hello" and d2.action is None


async def test_unspecified_action_returns_bare_decision():
    p = ScriptedPlayer("a", {})
    d = await p.decide(_obs(), _space("day_vote", ["b"]))
    assert d.action == {"type": "day_vote", "target": None}  # engine will clamp


async def test_callable_policy_used_directly():
    from app.players.base import AgentDecision
    p = ScriptedPlayer("a", lambda obs, space: AgentDecision(action={"type": space.action_type, "target": space.targets[0]}))
    d = await p.decide(_obs(), _space("day_vote", ["b"]))
    assert d.action == {"type": "day_vote", "target": "b"}


async def test_random_legal_policy_picks_only_legal_targets():
    policy = random_legal_policy(seed=1)
    p = ScriptedPlayer("a", policy)
    for _ in range(20):
        d = await p.decide(_obs(), _space("day_vote", ["b"]))
        assert d.action["target"] == "b"
    msg = await p.decide(_obs(), _space("speak", []))
    assert isinstance(msg.message, str) and msg.message
