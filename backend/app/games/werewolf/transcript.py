"""Accumulates emitted events tagged by audience, then replays a visibility-scoped
slice for one agent. The public WS stream is the spectator god-view (sees everything);
an agent's observation transcript is scoped to what that agent is entitled to know."""
from app.games.werewolf.state import GameState


class Transcript:
    def __init__(self) -> None:
        self._entries: list[tuple[str, dict]] = []  # (audience, event)

    def add_public(self, event: dict) -> None:
        self._entries.append(("public", event))

    def add_wolves(self, event: dict) -> None:
        self._entries.append(("wolves", event))

    def add_seer(self, seer_id: str, event: dict) -> None:
        self._entries.append((f"seer:{seer_id}", event))

    def visible_to(self, state: GameState, agent_id: str) -> list[dict]:
        is_wolf = state.faction_of(agent_id) == "werewolves"
        own_seer = f"seer:{agent_id}"
        out: list[dict] = []
        for audience, event in self._entries:
            if audience == "public" or (audience == "wolves" and is_wolf) or audience == own_seer:
                out.append(event)
        return out
