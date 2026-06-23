from typing import Callable

from app.engine.base import GameDefinition
from app.games.demo.game import DemoGame

_REGISTRY: dict[str, Callable[[], GameDefinition]] = {}


def register(game_type: str, factory: Callable[[], GameDefinition]) -> None:
    _REGISTRY[game_type] = factory


def is_registered(game_type: str) -> bool:
    return game_type in _REGISTRY


def create_game(game_type: str) -> GameDefinition:
    if game_type not in _REGISTRY:
        raise KeyError(game_type)
    return _REGISTRY[game_type]()


register("werewolf", DemoGame)  # M1 placeholder; replaced by the real engine in M2
