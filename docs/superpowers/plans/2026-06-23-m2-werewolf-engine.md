# M2 — Werewolf Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the M1 `DemoGame` placeholder with the real Werewolf engine — a deterministic moderator that runs the night/day loop on a scripted, action-aware mock player and emits the existing 6-event contract — with zero LLM calls.

**Architecture:** A new `app/games/werewolf/` package: pure data (`roster`, `roles`), `config` + role assignment, internal `state`, the `observation`/`action_space` contract (the M3 seam) with a visibility-scoped `transcript`, and the `WerewolfGame(GameDefinition)` engine. Players are injected for tests and default to seeded-random-legal `ScriptedPlayer`s for the REST autostart path. `GameContext` is unchanged — the engine drives everything through the existing `emit / set_phase / ask / truth / record_decision`.

**Tech Stack:** Python 3, FastAPI, Pydantic v2, `asyncio`, `pytest` (+ `pytest-asyncio` in auto mode — test functions are `async def` with **no** decorator, matching the existing suite). In-memory stores from M1.

## Global Constraints

- **Event contract is frozen.** M2 adds **no** new event types and does **not** edit `events/schemas.py` or `frontend/app/types/events.ts`. Only the 6 M1 events are emitted.
- **Zero LLM, no network** in all M2 code and tests (spec AC10). Every player is deterministic.
- **Hidden-role safety (structural):** roles appear as structured data **only** in `game.ended.reveals`; `game.created.agents` carries no role field; ground truth lives in the `TruthStore` (spec AC2).
- **Default role split:** 8 agents = `{werewolf: 2, seer: 1, villager: 5}`.
- **`winner` ∈ `{"village", "werewolves", "stalemate"}`** (spec §6).
- **Determinism:** living agents speak and day-vote in **roster order**; role shuffle is seeded; **ties → no action** (night-kill tie → no kill, day-vote tie → no elimination).
- **Faction mapping:** `villager`→`village`, `seer`→`village`, `werewolf`→`werewolves`.
- **Conventions:** tests live flat in `backend/tests/` as `test_werewolf_*.py`; run from `backend/` with `python -m pytest`. Work on branch `feat/werewolf-backend`; commit after every task.

---

### Task 1: Roster + roles (pure data)

**Files:**
- Create: `backend/app/games/werewolf/__init__.py` (empty)
- Create: `backend/app/games/werewolf/roster.py`
- Create: `backend/app/games/werewolf/roles.py`
- Test: `backend/tests/test_werewolf_roles.py`

**Interfaces:**
- Produces: `ROSTER: list[AgentInfo]` (8 personas); `Role(name: str, faction: str)`; `VILLAGER, WEREWOLF, SEER`; `ROLES: dict[str, Role]`; `NIGHT_ORDER: list[str]` (roles that act at night, in order).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_werewolf_roles.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_werewolf_roles.py -v`
Expected: FAIL — `ModuleNotFoundError: app.games.werewolf.roster`

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/games/werewolf/__init__.py
```

```python
# backend/app/games/werewolf/roster.py
"""The 8 fixed personas, mirroring the names the frontend renders
(frontend/app/mocks/scripts.ts). Roles are NOT fixed here — assigned per game."""
from app.events.schemas import AgentInfo

ROSTER: list[AgentInfo] = [
    AgentInfo(id="aldric", name="Aldric", persona="stern logician; trusts patterns, not people"),
    AgentInfo(id="bram", name="Bram", persona="jovial storyteller; deflects with charm"),
    AgentInfo(id="casimir", name="Casimir", persona="paranoid; counts everyone's words"),
    AgentInfo(id="delphine", name="Delphine", persona="soft-spoken; dreams more than she says"),
    AgentInfo(id="edda", name="Edda", persona="blunt accuser; never retracts"),
    AgentInfo(id="felix", name="Felix", persona="nervous optimist; follows the crowd"),
    AgentInfo(id="greta", name="Greta", persona="cold strategist; speaks in odds"),
    AgentInfo(id="hollis", name="Hollis", persona="old skeptic; doubts even the moon"),
]
```

```python
# backend/app/games/werewolf/roles.py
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_werewolf_roles.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add backend/app/games/werewolf/__init__.py backend/app/games/werewolf/roster.py backend/app/games/werewolf/roles.py backend/tests/test_werewolf_roles.py
git commit -m "feat(werewolf): roster + role data + night-action order"
```

---

### Task 2: Config + role assignment

**Files:**
- Create: `backend/app/games/werewolf/config.py`
- Test: `backend/tests/test_werewolf_config.py`

**Interfaces:**
- Consumes: `ROSTER` (Task 1), `AgentInfo`.
- Produces: `DEFAULT_COUNTS: dict[str, int]`; `WerewolfConfig` (pydantic; fields `roster: list[AgentInfo]`, `counts: dict[str, int]`, `seed: int | None`, `roles: dict[str, str] | None`, `max_rounds: int`); `assign_roles(config: WerewolfConfig) -> dict[str, str]` (agent_id → role name).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_werewolf_config.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_werewolf_config.py -v`
Expected: FAIL — `ModuleNotFoundError: app.games.werewolf.config`

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/games/werewolf/config.py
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


def assign_roles(config: WerewolfConfig) -> dict[str, str]:
    """Return agent_id -> role name. Explicit roles win; otherwise a seeded shuffle."""
    if config.roles is not None:
        return dict(config.roles)
    pool: list[str] = []
    for role_name, n in config.counts.items():
        pool += [role_name] * n
    rng = random.Random(config.seed)
    rng.shuffle(pool)
    return {a.id: role for a, role in zip(config.roster, pool)}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_werewolf_config.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add backend/app/games/werewolf/config.py backend/tests/test_werewolf_config.py
git commit -m "feat(werewolf): config + seeded/explicit role assignment with census validation"
```

---

### Task 3: Game state + win conditions

**Files:**
- Create: `backend/app/games/werewolf/state.py`
- Test: `backend/tests/test_werewolf_state.py`

**Interfaces:**
- Consumes: `ROLES` (Task 1), `AgentInfo`.
- Produces: `GameState` (dataclass; `.new(roster, roles)`, attrs `roster`, `roles`, `alive: set[str]`, `round: int`, `phase: str`; methods `is_alive(id)`, `living() -> list[str]` (roster order), `role_of(id)`, `faction_of(id)`, `wolves_alive() -> list[str]`, `non_wolves_alive() -> list[str]`, `kill(id)`); `check_winner(state) -> str | None`.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_werewolf_state.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_werewolf_state.py -v`
Expected: FAIL — `ModuleNotFoundError: app.games.werewolf.state`

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/games/werewolf/state.py
"""Internal, mutable game state. NEVER serialized to the event stream;
ground-truth roles live in the TruthStore."""
from dataclasses import dataclass

from app.events.schemas import AgentInfo
from app.games.werewolf.roles import ROLES


@dataclass
class GameState:
    roster: list[AgentInfo]
    roles: dict[str, str]
    alive: set[str]
    round: int = 0
    phase: str = ""

    @classmethod
    def new(cls, roster: list[AgentInfo], roles: dict[str, str]) -> "GameState":
        return cls(roster=roster, roles=roles, alive={a.id for a in roster})

    def is_alive(self, agent_id: str) -> bool:
        return agent_id in self.alive

    def living(self) -> list[str]:
        return [a.id for a in self.roster if a.id in self.alive]

    def role_of(self, agent_id: str) -> str:
        return self.roles[agent_id]

    def faction_of(self, agent_id: str) -> str:
        return ROLES[self.roles[agent_id]].faction

    def wolves_alive(self) -> list[str]:
        return [i for i in self.living() if self.faction_of(i) == "werewolves"]

    def non_wolves_alive(self) -> list[str]:
        return [i for i in self.living() if self.faction_of(i) != "werewolves"]

    def kill(self, agent_id: str) -> None:
        self.alive.discard(agent_id)


def check_winner(state: GameState) -> str | None:
    wolves = len(state.wolves_alive())
    non_wolves = len(state.non_wolves_alive())
    if wolves == 0:
        return "village"
    if wolves >= non_wolves:
        return "werewolves"
    return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_werewolf_state.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add backend/app/games/werewolf/state.py backend/tests/test_werewolf_state.py
git commit -m "feat(werewolf): game state + parity win conditions"
```

---

### Task 4: Observation / action_space contract + visibility-scoped transcript

**Files:**
- Create: `backend/app/games/werewolf/transcript.py`
- Create: `backend/app/games/werewolf/observation.py`
- Test: `backend/tests/test_werewolf_observation.py`

**Interfaces:**
- Consumes: `GameState` (Task 3).
- Produces:
  - `Transcript` (`.add_public(event)`, `.add_wolves(event)`, `.add_seer(seer_id, event)`, `.visible_to(state, agent_id) -> list[dict]`).
  - `ActionType = Literal["speak", "wolf_chat", "night_kill_vote", "seer_check", "day_vote"]`; `RosterEntry`, `Observation`, `ActionSpace` (pydantic).
  - `legal_targets(state, action_type, agent_id) -> list[str]`; `build_observation(state, agent_id, transcript: list[dict]) -> Observation`.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_werewolf_observation.py
from app.games.werewolf.state import GameState
from app.games.werewolf.transcript import Transcript
from app.games.werewolf.observation import legal_targets, build_observation
from app.events.schemas import AgentInfo

ROSTER = [AgentInfo(id=i, name=i.upper(), persona="p") for i in ("a", "b", "c", "d")]
ROLES = {"a": "werewolf", "b": "villager", "c": "seer", "d": "werewolf"}


def _state():
    return GameState.new(ROSTER, ROLES)


def test_transcript_visibility_scoping():
    tx = Transcript()
    tx.add_public({"e": "public"})
    tx.add_wolves({"e": "wolf-chat"})
    tx.add_seer("c", {"e": "seer-result"})
    s = _state()
    assert tx.visible_to(s, "b") == [{"e": "public"}]                       # villager: public only
    assert tx.visible_to(s, "a") == [{"e": "public"}, {"e": "wolf-chat"}]   # wolf: + wolf chat
    assert tx.visible_to(s, "c") == [{"e": "public"}, {"e": "seer-result"}] # seer: + own result


def test_legal_targets_per_action():
    s = _state()
    assert set(legal_targets(s, "night_kill_vote", "a")) == {"b", "c"}  # living non-wolves
    assert set(legal_targets(s, "seer_check", "c")) == {"a", "b", "d"}  # living others
    assert set(legal_targets(s, "day_vote", "b")) == {"a", "c", "d"}    # living others
    assert legal_targets(s, "speak", "a") == []


def test_build_observation_hides_roles_and_scopes_transcript():
    s = _state()
    s.phase, s.round = "night", 1
    obs = build_observation(s, "a", [{"e": "wolf-chat"}])
    assert obs.self_id == "a" and obs.self_role == "werewolf"
    assert obs.phase == "night" and obs.round == 1
    assert set(obs.allies) == {"d"}  # fellow living wolf, excluding self
    assert obs.transcript == [{"e": "wolf-chat"}]
    # roster entries expose name + alive, never role
    entry = next(e for e in obs.roster if e.id == "b")
    assert entry.name == "B" and entry.alive is True
    assert not hasattr(entry, "role")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_werewolf_observation.py -v`
Expected: FAIL — `ModuleNotFoundError: app.games.werewolf.transcript`

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/games/werewolf/transcript.py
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
```

```python
# backend/app/games/werewolf/observation.py
"""The contract every ctx.ask(...) passes to a player. M2's ScriptedPlayer may ignore
it; M3's QwenPlayer consumes it. The engine always populates it accurately so M3 is a
pure drop-in."""
from typing import Literal

from pydantic import BaseModel

from app.games.werewolf.state import GameState

ActionType = Literal["speak", "wolf_chat", "night_kill_vote", "seer_check", "day_vote"]


class RosterEntry(BaseModel):
    id: str
    name: str
    alive: bool  # role is intentionally absent — hidden information


class Observation(BaseModel):
    self_id: str
    self_role: str
    phase: str
    round: int
    roster: list[RosterEntry]
    allies: list[str]      # fellow living wolves (excl. self) if self is a wolf, else []
    transcript: list[dict]  # visibility-scoped event slice


class ActionSpace(BaseModel):
    action_type: ActionType
    targets: list[str]
    allow_abstain: bool


def legal_targets(state: GameState, action_type: str, agent_id: str) -> list[str]:
    living = state.living()
    if action_type == "night_kill_vote":
        return [i for i in living if state.faction_of(i) != "werewolves"]
    if action_type in ("seer_check", "day_vote"):
        return [i for i in living if i != agent_id]
    return []  # speak / wolf_chat take no target


def build_observation(state: GameState, agent_id: str, transcript: list[dict]) -> Observation:
    allies: list[str] = []
    if state.faction_of(agent_id) == "werewolves":
        allies = [i for i in state.wolves_alive() if i != agent_id]
    return Observation(
        self_id=agent_id,
        self_role=state.role_of(agent_id),
        phase=state.phase,
        round=state.round,
        roster=[RosterEntry(id=a.id, name=a.name, alive=state.is_alive(a.id)) for a in state.roster],
        allies=allies,
        transcript=transcript,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_werewolf_observation.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add backend/app/games/werewolf/transcript.py backend/app/games/werewolf/observation.py backend/tests/test_werewolf_observation.py
git commit -m "feat(werewolf): observation/action_space contract + visibility-scoped transcript"
```

---

### Task 5: Action-aware ScriptedPlayer + default policy

**Files:**
- Modify: `backend/app/players/mock.py` (append; do not touch existing `MockPlayer`)
- Test: `backend/tests/test_werewolf_scripted_player.py`

**Interfaces:**
- Consumes: `AgentDecision` (existing `app/players/base.py`); `ActionSpace`/`Observation` (Task 4).
- Produces:
  - `ScriptedPlayer(id: str, policy)` — `policy` is either a callable `(observation, action_space) -> AgentDecision`, or a mapping `action_type -> {"target": str | None, "message": str | None}`. `async decide(observation, action_space) -> AgentDecision`.
  - `random_legal_policy(seed: int | None) -> Callable` — picks a uniformly random legal target and a templated message; used by the engine's default players.
- Note: the engine (Task 6) clamps illegal/missing targets. `ScriptedPlayer` does **not** clamp — it returns exactly what the policy says (or a bare decision for unspecified actions).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_werewolf_scripted_player.py
from app.players.mock import ScriptedPlayer, random_legal_policy
from app.games.werewolf.observation import ActionSpace, Observation, RosterEntry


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_werewolf_scripted_player.py -v`
Expected: FAIL — `ImportError: cannot import name 'ScriptedPlayer'`

- [ ] **Step 3: Write minimal implementation** (append to `backend/app/players/mock.py`)

```python
import random
from typing import Callable

from app.games.werewolf.observation import ActionSpace, Observation

# A policy is either a callable (observation, action_space) -> AgentDecision,
# or a mapping action_type -> {"target": str | None, "message": str | None}.
Policy = Callable[[Observation, ActionSpace], AgentDecision] | dict


class ScriptedPlayer:
    """Action-aware deterministic player. Decisions key off action_space.action_type,
    so tests express intent ('this wolf always kills the seer') without tracking the
    engine's internal ask order. Target clamping is the engine's job, not the player's."""

    def __init__(self, id: str, policy: Policy) -> None:
        self.id = id
        self._policy = policy

    async def decide(self, observation=None, action_space=None) -> AgentDecision:
        if callable(self._policy):
            return self._policy(observation, action_space)
        action_type = getattr(action_space, "action_type", None)
        spec = (self._policy or {}).get(action_type, {})
        action = None
        if action_type not in (None, "speak", "wolf_chat"):
            action = {"type": action_type, "target": spec.get("target")}
        return AgentDecision(message=spec.get("message"), action=action)


def random_legal_policy(seed: int | None) -> Callable[[Observation, ActionSpace], AgentDecision]:
    """Default policy for the registry/autostart path: a uniformly random legal target
    and a templated placeholder message. Real dialogue/strategy is M3."""
    rng = random.Random(seed)

    def policy(observation: Observation, action_space: ActionSpace) -> AgentDecision:
        if action_space.action_type in ("speak", "wolf_chat"):
            return AgentDecision(message=f"({observation.self_id} weighs the table in silence.)")
        target = rng.choice(action_space.targets) if action_space.targets else None
        return AgentDecision(action={"type": action_space.action_type, "target": target})

    return policy
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_werewolf_scripted_player.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add backend/app/players/mock.py backend/tests/test_werewolf_scripted_player.py
git commit -m "feat(werewolf): action-aware ScriptedPlayer + default random-legal policy"
```

---

### Task 6: Engine — night phase

**Files:**
- Create: `backend/app/games/werewolf/engine.py`
- Test: `backend/tests/test_werewolf_night.py`

**Interfaces:**
- Consumes: `GameDefinition`, `Outcome` (`app/engine/base.py`); `GameContext` (constructed in tests with memory stores); Tasks 2–5.
- Produces: `WerewolfGame(config: WerewolfConfig | None = None, players: dict[str, object] | None = None)` with attrs `config`, `roles`, `state`, `_players`, `_tx`; helper methods `_set_phase`, `_ask`, `_resolve_target`, `_emit_msg`, `_unique_max`, `_run_night`. (`_run_day_discussion`/`_run_day_vote`/`play` arrive in Tasks 7–8.)

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_werewolf_night.py
from app.engine.context import GameContext
from app.games.werewolf.engine import WerewolfGame
from app.games.werewolf.config import WerewolfConfig
from app.players.mock import ScriptedPlayer
from app.store.memory_store import MemoryEventStore, MemoryTruthStore, MemoryDecisionStore
from app.events.schemas import AgentInfo

ROSTER = [AgentInfo(id=i, name=i.upper(), persona="p") for i in ("a", "b", "c", "d")]


def _game(players):
    cfg = WerewolfConfig(roster=ROSTER, roles={"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"})
    return WerewolfGame(cfg, players=players)


async def test_night_kill_and_seer_check_emit_expected_events():
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    players = {
        "a": ScriptedPlayer("a", {"wolf_chat": {"message": "take b"}, "night_kill_vote": {"target": "b"}}),
        "b": ScriptedPlayer("b", {}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "a"}}),
        "d": ScriptedPlayer("d", {}),
    }
    game = _game(players)
    game.state.round = 1
    await game._run_night(ctx)
    log = await events.range("g")
    types = [e["type"] for e in log]
    assert types == ["game.phase_changed", "agent.message", "agent.vote", "agent.message", "agent.eliminated"]
    assert log[0]["payload"] == {"phase": "night", "round": 1}
    assert log[1]["payload"] == {"agent_id": "a", "text": "take b", "channel": "private"}  # wolf chat
    assert log[2]["payload"] == {"voter_id": "a", "target_id": "b"}                          # kill vote
    assert log[3]["payload"]["channel"] == "private" and "werewolf" in log[3]["payload"]["text"]  # seer result
    assert log[4]["payload"] == {"agent_id": "b", "reason": "killed"}
    assert not game.state.is_alive("b")


async def test_night_kill_tie_produces_no_kill():
    # two wolves split their vote -> tie -> nobody dies
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    cfg = WerewolfConfig(roster=ROSTER, roles={"a": "werewolf", "b": "werewolf", "c": "seer", "d": "villager"})
    players = {
        "a": ScriptedPlayer("a", {"night_kill_vote": {"target": "c"}}),
        "b": ScriptedPlayer("b", {"night_kill_vote": {"target": "d"}}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "a"}}),
        "d": ScriptedPlayer("d", {}),
    }
    game = WerewolfGame(cfg, players=players)
    game.state.round = 1
    await game._run_night(ctx)
    types = [e["type"] for e in await events.range("g")]
    assert "agent.eliminated" not in types
    assert game.state.living() == ["a", "b", "c", "d"]


async def test_illegal_kill_target_is_clamped_or_abstained():
    # wolf names a dead/illegal target -> engine must not kill an illegal target
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    players = {
        "a": ScriptedPlayer("a", {"night_kill_vote": {"target": "a"}}),  # a wolf can't kill a wolf
        "b": ScriptedPlayer("b", {}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "b"}}),
        "d": ScriptedPlayer("d", {}),
    }
    game = _game(players)
    game.state.round = 1
    await game._run_night(ctx)
    # 'a' is not a legal kill target; allow_abstain is True -> no kill, nobody illegal dies
    assert game.state.is_alive("a")
    elim = [e for e in await events.range("g") if e["type"] == "agent.eliminated"]
    assert all(e["payload"]["agent_id"] != "a" for e in elim)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_werewolf_night.py -v`
Expected: FAIL — `ModuleNotFoundError: app.games.werewolf.engine`

- [ ] **Step 3: Write minimal implementation**

```python
# backend/app/games/werewolf/engine.py
"""The Werewolf engine: a deterministic moderator. Agents propose; the engine disposes.
Runs on injected players (tests) or default seeded-random-legal ScriptedPlayers
(registry/autostart path). Zero LLM in M2."""
from app.engine.base import GameDefinition, Outcome
from app.games.werewolf.config import WerewolfConfig, assign_roles
from app.games.werewolf.observation import ActionSpace, build_observation, legal_targets
from app.games.werewolf.state import GameState, check_winner
from app.games.werewolf.transcript import Transcript
from app.players.mock import ScriptedPlayer, random_legal_policy

_ABSTAINABLE = {"night_kill_vote", "day_vote", "seer_check"}


class WerewolfGame(GameDefinition):
    game_type = "werewolf"

    def __init__(self, config: WerewolfConfig | None = None, players: dict | None = None) -> None:
        self.config = config or WerewolfConfig()
        self.roles = assign_roles(self.config)
        self.state = GameState.new(self.config.roster, self.roles)
        self._players = players or {
            a.id: ScriptedPlayer(a.id, random_legal_policy(self.config.seed))
            for a in self.config.roster
        }
        self._tx = Transcript()

    # --- helpers -------------------------------------------------------------

    async def _set_phase(self, ctx, phase: str) -> None:
        self.state.phase = phase
        await ctx.set_phase(phase, self.state.round)

    async def _emit_msg(self, ctx, agent_id: str, text: str, channel: str) -> dict:
        return await ctx.emit("agent.message", {"agent_id": agent_id, "text": text, "channel": channel})

    async def _ask(self, ctx, agent_id: str, action_type: str):
        space = ActionSpace(
            action_type=action_type,
            targets=legal_targets(self.state, action_type, agent_id),
            allow_abstain=action_type in _ABSTAINABLE,
        )
        obs = build_observation(self.state, agent_id, self._tx.visible_to(self.state, agent_id))
        decision = await ctx.ask(self._players[agent_id], obs, space)
        await ctx.record_decision({
            "round": self.state.round, "agent_id": agent_id, "action_type": action_type,
            "action": decision.action, "telemetry": decision.telemetry,
        })
        return decision, space

    @staticmethod
    def _resolve_target(decision, space: ActionSpace) -> str | None:
        target = decision.action.get("target") if decision.action else None
        if target in space.targets:
            return target
        if space.allow_abstain:
            return None
        return space.targets[0] if space.targets else None

    @staticmethod
    def _unique_max(tally: dict[str, int]) -> str | None:
        if not tally:
            return None
        top = max(tally.values())
        leaders = [k for k, v in tally.items() if v == top]
        return leaders[0] if len(leaders) == 1 else None

    # --- night ---------------------------------------------------------------

    async def _run_night(self, ctx) -> None:
        await self._set_phase(ctx, "night")
        wolves = [i for i in self.state.living() if self.state.role_of(i) == "werewolf"]
        seers = [i for i in self.state.living() if self.state.role_of(i) == "seer"]

        for wid in wolves:  # wolf chat
            decision, _ = await self._ask(ctx, wid, "wolf_chat")
            ev = await self._emit_msg(ctx, wid, decision.message or "", "private")
            self._tx.add_wolves(ev)

        tally: dict[str, int] = {}  # wolf kill votes
        for wid in wolves:
            decision, space = await self._ask(ctx, wid, "night_kill_vote")
            target = self._resolve_target(decision, space)
            if target:
                ev = await ctx.emit("agent.vote", {"voter_id": wid, "target_id": target})
                self._tx.add_wolves(ev)
                tally[target] = tally.get(target, 0) + 1
        victim = self._unique_max(tally)

        for sid in seers:  # seer checks (still acts even if it is tonight's victim)
            decision, space = await self._ask(ctx, sid, "seer_check")
            target = self._resolve_target(decision, space)
            if target:
                role = self.state.role_of(target)
                ev = await self._emit_msg(ctx, sid, f"Your vision: {target} is a {role}.", "private")
                self._tx.add_seer(sid, ev)

        if victim:
            self.state.kill(victim)
            await ctx.emit("agent.eliminated", {"agent_id": victim, "reason": "killed"})
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_werewolf_night.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add backend/app/games/werewolf/engine.py backend/tests/test_werewolf_night.py
git commit -m "feat(werewolf): engine night phase — wolf chat, kill resolution, seer check, clamping"
```

---

### Task 7: Engine — day discussion + day vote

**Files:**
- Modify: `backend/app/games/werewolf/engine.py` (add `_run_day_discussion`, `_run_day_vote`)
- Test: `backend/tests/test_werewolf_day.py`

**Interfaces:**
- Consumes: everything from Task 6.
- Produces: `WerewolfGame._run_day_discussion(ctx)` (each living agent speaks once in roster order, public) and `WerewolfGame._run_day_vote(ctx)` (each living agent votes once in roster order; unique max → `voted_out`; tie → none).

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_werewolf_day.py
from app.engine.context import GameContext
from app.games.werewolf.engine import WerewolfGame
from app.games.werewolf.config import WerewolfConfig
from app.players.mock import ScriptedPlayer
from app.store.memory_store import MemoryEventStore, MemoryTruthStore, MemoryDecisionStore
from app.events.schemas import AgentInfo

ROSTER = [AgentInfo(id=i, name=i.upper(), persona="p") for i in ("a", "b", "c", "d")]
ROLES = {"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"}


def _ctx_events():
    events = MemoryEventStore()
    return GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore()), events


async def test_discussion_each_living_agent_speaks_once_in_order():
    ctx, events = _ctx_events()
    players = {i: ScriptedPlayer(i, {"speak": {"message": f"I am {i}"}}) for i in ("a", "b", "c", "d")}
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=players)
    game.state.round = 1
    await game._run_day_discussion(ctx)
    msgs = [e for e in await events.range("g") if e["type"] == "agent.message"]
    assert [m["payload"]["agent_id"] for m in msgs] == ["a", "b", "c", "d"]
    assert all(m["payload"]["channel"] == "public" for m in msgs)


async def test_day_vote_unique_max_is_voted_out():
    ctx, events = _ctx_events()
    players = {
        "a": ScriptedPlayer("a", {"day_vote": {"target": "b"}}),
        "b": ScriptedPlayer("b", {"day_vote": {"target": "a"}}),
        "c": ScriptedPlayer("c", {"day_vote": {"target": "a"}}),
        "d": ScriptedPlayer("d", {"day_vote": {"target": "a"}}),
    }
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=players)
    game.state.round = 1
    await game._run_day_vote(ctx)
    elim = [e for e in await events.range("g") if e["type"] == "agent.eliminated"]
    assert len(elim) == 1 and elim[0]["payload"] == {"agent_id": "a", "reason": "voted_out"}
    assert not game.state.is_alive("a")


async def test_day_vote_tie_eliminates_nobody():
    ctx, events = _ctx_events()
    players = {
        "a": ScriptedPlayer("a", {"day_vote": {"target": "b"}}),
        "b": ScriptedPlayer("b", {"day_vote": {"target": "a"}}),
        "c": ScriptedPlayer("c", {"day_vote": {"target": "d"}}),
        "d": ScriptedPlayer("d", {"day_vote": {"target": "c"}}),
    }
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=players)
    game.state.round = 1
    await game._run_day_vote(ctx)
    assert not any(e["type"] == "agent.eliminated" for e in await events.range("g"))
    assert game.state.living() == ["a", "b", "c", "d"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_werewolf_day.py -v`
Expected: FAIL — `AttributeError: 'WerewolfGame' object has no attribute '_run_day_discussion'`

- [ ] **Step 3: Write minimal implementation** (append these methods inside `WerewolfGame`)

```python
    # --- day -----------------------------------------------------------------

    async def _run_day_discussion(self, ctx) -> None:
        await self._set_phase(ctx, "day_discussion")
        for agent_id in self.state.living():
            decision, _ = await self._ask(ctx, agent_id, "speak")
            ev = await self._emit_msg(ctx, agent_id, decision.message or "", "public")
            self._tx.add_public(ev)

    async def _run_day_vote(self, ctx) -> None:
        await self._set_phase(ctx, "day_vote")
        tally: dict[str, int] = {}
        for agent_id in self.state.living():
            decision, space = await self._ask(ctx, agent_id, "day_vote")
            target = self._resolve_target(decision, space)
            if target:
                ev = await ctx.emit("agent.vote", {"voter_id": agent_id, "target_id": target})
                self._tx.add_public(ev)
                tally[target] = tally.get(target, 0) + 1
        out = self._unique_max(tally)
        if out:
            self.state.kill(out)
            await ctx.emit("agent.eliminated", {"agent_id": out, "reason": "voted_out"})
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_werewolf_day.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add backend/app/games/werewolf/engine.py backend/tests/test_werewolf_day.py
git commit -m "feat(werewolf): engine day discussion + vote resolution"
```

---

### Task 8: Engine — full play() loop + registry re-point

**Files:**
- Modify: `backend/app/games/werewolf/engine.py` (add `play`, `_summary`)
- Modify: `backend/app/engine/registry.py` (re-point `"werewolf"` to `WerewolfGame`)
- Modify: `backend/tests/test_runner_demo.py` (construct `DemoGame()` directly instead of via the registry, since `"werewolf"` no longer maps to it)
- Test: `backend/tests/test_werewolf_engine.py`

**Interfaces:**
- Consumes: Tasks 6–7; `Outcome`.
- Produces: `WerewolfGame.play(ctx) -> Outcome` (emits `game.created`, seeds `truth["roles"]`, loops night→day with win checks, caps at `max_rounds` → `"stalemate"`, emits `game.ended`). `_summary(winner) -> str`.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_werewolf_engine.py
from app.engine.context import GameContext
from app.engine.runner import GameRunner
from app.games.werewolf.engine import WerewolfGame
from app.games.werewolf.config import WerewolfConfig
from app.players.mock import ScriptedPlayer
from app.events.schemas import AgentInfo, GameSummary
from app.store.memory_store import (
    MemoryEventStore, MemoryGameRepo, MemoryTruthStore, MemoryDecisionStore,
)

ROSTER = [AgentInfo(id=i, name=i.upper(), persona="p") for i in ("a", "b", "c", "d")]
ROLES = {"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"}


def _ctx_events():
    events = MemoryEventStore()
    return GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore()), events


def _village_win_players():
    # wolf 'a' kills 'b' at night; town lynches the wolf 'a' by day -> village wins
    return {
        "a": ScriptedPlayer("a", {"wolf_chat": {"message": "b sleeps first"},
                                  "night_kill_vote": {"target": "b"},
                                  "speak": {"message": "trust me"}, "day_vote": {"target": "c"}}),
        "b": ScriptedPlayer("b", {}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "a"},
                                  "speak": {"message": "a is the wolf"}, "day_vote": {"target": "a"}}),
        "d": ScriptedPlayer("d", {"speak": {"message": "I follow the seer"}, "day_vote": {"target": "a"}}),
    }


async def test_full_game_village_win_exact_timeline():
    ctx, events = _ctx_events()
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=_village_win_players())
    outcome = await game.play(ctx)
    assert outcome.winner == "village"
    types = [e["type"] for e in await events.range("g")]
    assert types == [
        "game.created",
        "game.phase_changed", "agent.message", "agent.vote", "agent.message", "agent.eliminated",  # night
        "game.phase_changed", "agent.message", "agent.message", "agent.message",                    # discussion (a,c,d)
        "game.phase_changed", "agent.vote", "agent.vote", "agent.vote", "agent.eliminated",          # vote -> a out
        "game.ended",
    ]
    log = await events.range("g")
    assert log[-1]["payload"]["winner"] == "village"
    assert {r["agent_id"] for r in log[-1]["payload"]["reveals"]} == {"a", "b", "c", "d"}


async def test_full_game_werewolf_win():
    ctx, events = _ctx_events()
    players = {
        "a": ScriptedPlayer("a", {"night_kill_vote": {"target": "b"},
                                  "speak": {"message": "it's d"}, "day_vote": {"target": "d"}}),
        "b": ScriptedPlayer("b", {}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "a"},
                                  "speak": {"message": "hmm"}, "day_vote": {"target": "d"}}),
        "d": ScriptedPlayer("d", {"speak": {"message": "not me"}, "day_vote": {"target": "c"}}),
    }
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=players)
    outcome = await game.play(ctx)
    # night: b killed; day: d voted out (a,c vote d; d votes c) -> alive a(wolf),c -> parity
    assert outcome.winner == "werewolves"


async def test_hidden_role_safety_structural():
    ctx, events = _ctx_events()
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=_village_win_players())
    await game.play(ctx)
    log = await events.range("g")
    created = next(e for e in log if e["type"] == "game.created")
    assert all("role" not in a for a in created["payload"]["agents"])
    role_carrying = [e for e in log if "reveals" in e.get("payload", {})]
    assert [e["type"] for e in role_carrying] == ["game.ended"]


async def test_max_rounds_cap_yields_stalemate():
    # everyone abstains every vote forever -> no progress -> capped
    abstain = {i: ScriptedPlayer(i, {}) for i in ("a", "b", "c", "d")}
    cfg = WerewolfConfig(roster=ROSTER, roles=ROLES, max_rounds=2)
    game = WerewolfGame(cfg, players=abstain)
    ctx, events = _ctx_events()
    outcome = await game.play(ctx)
    assert outcome.winner == "stalemate"
    assert game.state.round == 2


async def test_determinism_same_scenario_same_timeline():
    seqs = []
    for _ in range(2):
        ctx, events = _ctx_events()
        game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=_village_win_players())
        await game.play(ctx)
        seqs.append([(e["type"], e["payload"]) for e in await events.range("g")])
    assert seqs[0] == seqs[1]


async def test_registry_runs_werewolf_engine_through_watch_path():
    events, repo, truth, decisions = (
        MemoryEventStore(), MemoryGameRepo(), MemoryTruthStore(), MemoryDecisionStore())
    from app.engine import registry
    await repo.create(GameSummary(game_id="g", game_type="werewolf", status="created", created_at="t"))
    runner = GameRunner(repo, events, truth, decisions)
    game = registry.create_game("werewolf")
    assert isinstance(game, WerewolfGame)
    await runner.start("g", game)
    await runner._tasks["g"]
    log = await events.range("g")
    assert log[0]["type"] == "game.created" and log[-1]["type"] == "game.ended"
    assert log[-1]["payload"]["winner"] in ("village", "werewolves", "stalemate")
    assert (await repo.get("g")).status == "ended"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_werewolf_engine.py -v`
Expected: FAIL — `AttributeError: 'WerewolfGame' object has no attribute 'play'`

- [ ] **Step 3a: Add `play` + `_summary`** (append inside `WerewolfGame`)

```python
    # --- orchestration -------------------------------------------------------

    async def play(self, ctx) -> Outcome:
        await ctx.emit("game.created", {
            "game_type": "werewolf",
            "agents": [a.model_dump() for a in self.config.roster],
        })
        await ctx.truth.set("roles", self.roles)

        winner: str | None = None
        while winner is None and self.state.round < self.config.max_rounds:
            self.state.round += 1
            await self._run_night(ctx)
            winner = check_winner(self.state)
            if winner:
                break
            await self._run_day_discussion(ctx)
            await self._run_day_vote(ctx)
            winner = check_winner(self.state)

        if winner is None:
            winner = "stalemate"
        outcome = Outcome(
            winner=winner,
            summary=self._summary(winner),
            reveals=[{"agent_id": a.id, "role": self.roles[a.id]} for a in self.config.roster],
        )
        await ctx.emit("game.ended", outcome.model_dump())
        return outcome

    @staticmethod
    def _summary(winner: str) -> str:
        return {
            "village": "The village rooted out every werewolf.",
            "werewolves": "The werewolves reached parity and took the village.",
        }.get(winner, "Night fell too many times; the standoff never broke.")
```

- [ ] **Step 3b: Re-point the registry** — replace `backend/app/engine/registry.py` lines 1-4 and the final `register(...)` line:

```python
# backend/app/engine/registry.py  (replace the import + the bottom register line)
from typing import Callable

from app.engine.base import GameDefinition
from app.games.werewolf.engine import WerewolfGame

# ... (register / is_registered / create_game unchanged) ...

register("werewolf", WerewolfGame)  # M2: the real engine replaces the M1 DemoGame placeholder
```

- [ ] **Step 3c: Keep the M1 pipeline test green** — in `backend/tests/test_runner_demo.py`, the first test must construct `DemoGame` directly (it asserts the demo's exact 8-event sequence, which the real engine does not produce). Change the import and the `start` call:

```python
# backend/tests/test_runner_demo.py — top imports: add
from app.games.demo.game import DemoGame
```

```python
# backend/tests/test_runner_demo.py — inside test_demo_game_emits_full_event_sequence,
# replace:  await runner.start("g", registry.create_game("werewolf"))
# with:
    await runner.start("g", DemoGame())
```

(Leave `test_crashing_game_is_isolated` and `test_registry_unknown_type` unchanged — `is_registered("werewolf")` is still `True`.)

- [ ] **Step 4: Run the full suite to verify it passes**

Run: `python -m pytest -v`
Expected: PASS — new `test_werewolf_engine.py` green AND all pre-existing tests (`test_runner_demo.py`, `test_ws.py`, `test_rest.py`, etc.) still green.

- [ ] **Step 5: Commit**

```bash
git add backend/app/games/werewolf/engine.py backend/app/engine/registry.py backend/tests/test_werewolf_engine.py backend/tests/test_runner_demo.py
git commit -m "feat(werewolf): full play() loop + win/stalemate; re-point registry to real engine"
```

---

### Task 9: REST/WS integration + docs

**Files:**
- Test: `backend/tests/test_werewolf_integration.py`
- Modify: `backend/CLAUDE.md` (correct the `games/` line; M2 is the real engine now)

**Interfaces:**
- Consumes: the full app (`app.main:app`), the M1 watch path.

- [ ] **Step 1: Write the failing test**

```python
# backend/tests/test_werewolf_integration.py
from fastapi.testclient import TestClient

from app.main import app


def _drain_to_end(ws):
    events = []
    while True:
        ev = ws.receive_json()
        events.append(ev)
        if ev["type"] == "game.ended":
            return events


def test_rest_created_werewolf_game_streams_a_complete_game():
    with TestClient(app) as client:
        gid = client.post("/api/games", json={"game_type": "werewolf"}).json()["game_id"]
        with client.websocket_connect(f"/ws/games/{gid}") as ws:
            events = _drain_to_end(ws)

    seqs = [e["seq"] for e in events]
    assert seqs == list(range(1, len(events) + 1))          # contiguous from 1, no gaps/dups
    assert events[0]["type"] == "game.created"
    assert events[-1]["type"] == "game.ended"
    assert events[-1]["payload"]["winner"] in ("village", "werewolves", "stalemate")

    # hidden-role safety: no role on game.created; reveals only on game.ended
    created = events[0]
    assert all("role" not in a for a in created["payload"]["agents"])
    assert sum(1 for e in events if "reveals" in e.get("payload", {})) == 1

    # phases stay within the werewolf vocabulary
    phases = {e["payload"]["phase"] for e in events if e["type"] == "game.phase_changed"}
    assert phases <= {"night", "day_discussion", "day_vote"}


def test_replay_after_end_is_identical():
    with TestClient(app) as client:
        gid = client.post("/api/games", json={"game_type": "werewolf"}).json()["game_id"]
        with client.websocket_connect(f"/ws/games/{gid}") as ws:
            first = _drain_to_end(ws)
        with client.websocket_connect(f"/ws/games/{gid}") as ws2:
            replay = _drain_to_end(ws2)
    assert first == replay  # the event log IS the replay
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_werewolf_integration.py -v`
Expected: FAIL only if a wiring bug exists. If Task 8 is correct it may already pass — that is acceptable for an integration task; confirm it is genuinely exercising the path by temporarily asserting `len(events) > 8`, then revert. (If it errors with import/route problems, fix those.)

- [ ] **Step 3: Confirm green and update docs**

Edit `backend/CLAUDE.md` — change the `games/` layout line from:

```
- `games/` — game definitions (M1: `demo` registered as `werewolf`; M2 swaps in the real engine)
```

to:

```
- `games/` — game definitions: `werewolf/` is the real engine (rules, roles, night/day loop, observation seam); `demo/` is the retired M1 pipeline placeholder (constructed only by tests)
```

- [ ] **Step 4: Run the full suite**

Run: `python -m pytest -v`
Expected: PASS (whole suite green).

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_werewolf_integration.py backend/CLAUDE.md
git commit -m "test(werewolf): REST/WS integration + replay; docs point games/ at the real engine"
```

---

## Self-Review

**1. Spec coverage:**
- §2 roster/roles/config/state/observation/engine/ScriptedPlayer/registry → Tasks 1–8. ✓
- §5 observation/action_space contract (M3 seam) → Task 4. ✓
- §6 night/day loop, ordering, ties, parity wins, stalemate cap → Tasks 6–8. ✓
- §7 ScriptedPlayer + default players → Task 5. ✓
- AC1 census/seed/explicit → Task 2. AC2 hidden-role safety → Tasks 8 & 9. AC3 night → Task 6. AC4 day → Task 7. AC5 win conditions → Task 8. AC6 clamping → Task 6. AC7 observation/targets → Task 4. AC8 registry/autostart → Tasks 8 & 9. AC9 telemetry seam → exercised via `_ask`→`record_decision` (Task 6) and never on stream (Task 8 structural test). AC10 zero LLM → entire suite uses scripted/random players, asserted by absence of any client. AC11 termination → Task 8 stalemate test. ✓

**2. Placeholder scan:** No "TBD"/"add error handling"/"similar to Task N" — every code step shows complete code. ✓

**3. Type consistency:** `WerewolfConfig`, `assign_roles`, `GameState` (`living/role_of/faction_of/wolves_alive/kill`), `check_winner`, `Transcript` (`add_public/add_wolves/add_seer/visible_to`), `ActionSpace`/`Observation`/`legal_targets`/`build_observation`, `ScriptedPlayer`/`random_legal_policy`, and `WerewolfGame` helper names (`_set_phase/_ask/_resolve_target/_emit_msg/_unique_max/_run_night/_run_day_discussion/_run_day_vote/play/_summary`) are used identically across Tasks 1–9. ✓

**Note for the implementer:** `AgentDecision.action` is `dict | None`; the engine reads `action.get("target")`. `GameContext.truth.set(key, value)` stores under the game id. `pytest-asyncio` runs in auto mode — async tests need no decorator (match the existing suite).
