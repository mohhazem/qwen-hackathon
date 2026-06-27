"""Per-event audience descriptors + the WS visibility predicate.

An audience is a resolved snapshot computed by the producer (the engine knows the
wolf seats): a set of seat ids that may see the event, plus whether the god-view
spectator may. The WS predicate is therefore game-agnostic — it never looks up
roles or factions.
"""

PUBLIC: dict = {"public": True}


def shared(*seats: str) -> dict:
    """Those seats AND the spectator (wolf chat, seer visions)."""
    return {"seats": frozenset(seats), "spectator": True}


def spectator_only() -> dict:
    """The god-view spectator only — no player (agent beliefs)."""
    return {"seats": frozenset(), "spectator": True}


def private_to(seat: str) -> dict:
    """Exactly one seat, NOT the spectator (role reveal, turn prompt)."""
    return {"seats": frozenset({seat}), "spectator": False}


def is_visible(audience: dict, viewer_seat: str | None) -> bool:
    """viewer_seat=None is the god-view spectator."""
    if audience.get("public"):
        return True
    if viewer_seat is None:
        return bool(audience.get("spectator"))
    return viewer_seat in audience.get("seats", frozenset())
