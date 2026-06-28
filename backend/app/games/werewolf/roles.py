"""Role data + night-action ordering. Adding Witch/Guard later = append to NIGHT_ORDER
and register a night action; never edit hardcoded offsets."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Role:
    name: str
    faction: str  # "village" | "werewolves"


VILLAGER = Role("villager", "village")
WEREWOLF = Role("werewolf", "werewolves")
SEER = Role("seer", "village")

ROLES: dict[str, Role] = {r.name: r for r in (VILLAGER, WEREWOLF, SEER)}

# Roles that take a night action, in the order they act. Plain villager has none.
NIGHT_ORDER: list[str] = ["werewolf", "seer"]
