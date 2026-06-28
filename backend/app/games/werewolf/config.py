"""Game config + role assignment. Defaults give a random shuffle each real game;
a fixed `seed` or an explicit `roles` map pin it for tests. Request-driven config
(counts/seed in the POST body) is a documented seam — not built in M2."""
import random

from pydantic import BaseModel, Field, model_validator

from app.events.schemas import AgentInfo
from app.games.werewolf.roster import ROSTER

DEFAULT_COUNTS: dict[str, int] = {"werewolf": 2, "seer": 1, "villager": 5}


class WerewolfConfig(BaseModel):
    roster: list[AgentInfo] = Field(default_factory=lambda: list(ROSTER))
    counts: dict[str, int] = Field(default_factory=lambda: dict(DEFAULT_COUNTS))
    seed: int | None = None
    roles: dict[str, str] | None = None  # explicit agent_id -> role name (test override)
    max_rounds: int = 20

    @model_validator(mode="after")
    def _validate_census(self) -> "WerewolfConfig":
        ids = {a.id for a in self.roster}
        if self.roles is not None:
            if set(self.roles) != ids:
                raise ValueError("explicit roles must cover exactly the roster ids")
        elif sum(self.counts.values()) != len(self.roster):
            raise ValueError("counts must sum to the roster size")
        return self


def assign_roles_with_human(config: "WerewolfConfig", human_seat: str, human_role: str) -> dict[str, str]:
    """Pin the human seat's role, shuffle the rest among the other seats. Honors counts."""
    pool: list[str] = []
    for role_name, n in config.counts.items():
        pool += [role_name] * n
    if human_role not in pool:
        raise ValueError(f"no '{human_role}' seat available in counts")
    pool.remove(human_role)
    rng = random.Random(config.seed)
    rng.shuffle(pool)
    others = [a.id for a in config.roster if a.id != human_seat]
    roles = {human_seat: human_role}
    roles.update(dict(zip(others, pool, strict=True)))
    return roles


def assign_roles(config: WerewolfConfig) -> dict[str, str]:
    """Return agent_id -> role name. Explicit roles win; otherwise a seeded shuffle."""
    if config.roles is not None:
        return dict(config.roles)
    pool: list[str] = []
    for role_name, n in config.counts.items():
        pool += [role_name] * n
    rng = random.Random(config.seed)
    rng.shuffle(pool)
    return {a.id: role for a, role in zip(config.roster, pool, strict=True)}
