from app.games.werewolf.roster import ROSTER
from app.games.werewolf.roles import ROLES, NIGHT_ORDER, WEREWOLF, SEER, VILLAGER


def test_roster_is_eight_unique_personas():
    assert len(ROSTER) == 8
    ids = [a.id for a in ROSTER]
    assert len(set(ids)) == 8
    assert ids[0] == "aldric" and ids[-1] == "hollis"
    assert all(a.name and a.persona for a in ROSTER)


def test_role_factions():
    assert WEREWOLF.faction == "werewolves"
    assert SEER.faction == "village"
    assert VILLAGER.faction == "village"
    assert set(ROLES) == {"villager", "werewolf", "seer"}


def test_night_order_excludes_plain_villager():
    assert NIGHT_ORDER == ["werewolf", "seer"]
