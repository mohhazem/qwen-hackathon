import pytest
from pydantic import ValidationError

from app.games.werewolf.config import WerewolfConfig, assign_roles, DEFAULT_COUNTS
from app.events.schemas import AgentInfo


def test_default_config_census_ok():
    cfg = WerewolfConfig()
    assert sum(cfg.counts.values()) == len(cfg.roster) == 8
    assert DEFAULT_COUNTS == {"werewolf": 2, "seer": 1, "villager": 5}


def test_bad_counts_rejected():
    with pytest.raises(ValidationError):
        WerewolfConfig(counts={"werewolf": 1, "seer": 1, "villager": 1})  # sums to 3, not 8


def test_seed_makes_assignment_reproducible():
    a = assign_roles(WerewolfConfig(seed=7))
    b = assign_roles(WerewolfConfig(seed=7))
    assert a == b
    # every role slot is filled exactly per counts
    counts = {r: list(a.values()).count(r) for r in ("werewolf", "seer", "villager")}
    assert counts == {"werewolf": 2, "seer": 1, "villager": 5}


def test_explicit_roles_override_wins():
    roster = [AgentInfo(id="x", name="X", persona="p"), AgentInfo(id="y", name="Y", persona="q")]
    cfg = WerewolfConfig(roster=roster, roles={"x": "werewolf", "y": "villager"})
    assert assign_roles(cfg) == {"x": "werewolf", "y": "villager"}


def test_explicit_roles_must_cover_roster():
    roster = [AgentInfo(id="x", name="X", persona="p"), AgentInfo(id="y", name="Y", persona="q")]
    with pytest.raises(ValidationError):
        WerewolfConfig(roster=roster, roles={"x": "werewolf"})  # missing y
