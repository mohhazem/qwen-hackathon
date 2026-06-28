from collections.abc import Callable

from app.engine.base import GameDefinition
from app.games.werewolf.engine import WerewolfGame

_REGISTRY: dict[str, Callable[[], GameDefinition]] = {}


def register(game_type: str, factory: Callable[[], GameDefinition]) -> None:
    _REGISTRY[game_type] = factory


def is_registered(game_type: str) -> bool:
    return game_type in _REGISTRY


def create_game(game_type: str, **opts) -> GameDefinition:
    if game_type not in _REGISTRY:
        raise KeyError(game_type)
    return _REGISTRY[game_type](**opts)


register("werewolf", WerewolfGame)  # M2: the real engine replaces the M1 DemoGame placeholder
