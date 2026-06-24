from app.games.werewolf.state import GameState, check_winner
from app.events.schemas import AgentInfo

ROSTER = [AgentInfo(id=i, name=i.upper(), persona="p") for i in ("a", "b", "c", "d")]
ROLES = {"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"}


def _state():
    return GameState.new(ROSTER, ROLES)


def test_living_is_roster_order_and_kill_removes():
    s = _state()
    assert s.living() == ["a", "b", "c", "d"]
    s.kill("b")
    assert s.living() == ["a", "c", "d"]
    assert not s.is_alive("b")


def test_faction_partitions():
    s = _state()
    assert s.wolves_alive() == ["a"]
    assert s.non_wolves_alive() == ["b", "c", "d"]
    assert s.faction_of("c") == "village"


def test_check_winner_none_when_balanced():
    assert check_winner(_state()) is None  # 1 wolf vs 3 non-wolves


def test_village_wins_when_no_wolves():
    s = _state()
    s.kill("a")
    assert check_winner(s) == "village"


def test_werewolves_win_at_parity():
    s = _state()
    s.kill("b")
    s.kill("c")  # alive: a (wolf), d (villager) -> 1 >= 1
    assert check_winner(s) == "werewolves"
