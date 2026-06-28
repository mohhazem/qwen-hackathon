"""Assemble the two chat messages for one QwenPlayer decision, and pick a temperature.
System = role + rules + persona + strategy guidance + the JSON output contract (the word
'json' is required by DashScope's JSON mode). User = visibility-scoped transcript +
current beliefs + the task with the explicit legal targets."""
from app.games.werewolf.beliefs import BeliefState
from app.games.werewolf.observation import ActionSpace, Observation


def _phase_header(payload: dict) -> str:
    phase, rnd = payload.get("phase"), payload.get("round")
    label = {"night": f"Night {rnd}",
             "day_discussion": f"Day {rnd} (discussion)",
             "day_vote": f"Day {rnd} (voting)"}.get(phase, f"{phase} {rnd}")
    return f"== {label} =="


def render_history(transcript: list[dict]) -> str:
    """Project the visible transcript into a readable game narrative the agent can follow:
    phase/round headers, who said what, who voted whom, and — critically — who DIED and how.
    State transitions (phase_changed / agent.eliminated) are what tell an agent a player is
    gone; without them in memory it keeps addressing the dead. The frontend envelope
    (seq/game_id/ts) is dropped. The transcript is append-only, so each event maps to a stable
    line and the rendered prefix stays cache-friendly turn to turn."""
    if not transcript:
        return "(no events yet)"
    lines: list[str] = []
    for e in transcript:
        t, p = e.get("type"), e.get("payload") or {}
        if t == "game.phase_changed":
            lines.append(_phase_header(p))
        elif t == "agent.message":
            tag = " (private)" if p.get("channel") == "private" else ""
            lines.append(f"{p.get('agent_id')}{tag}: {p.get('text', '')}")
        elif t == "agent.vote":
            lines.append(f"{p.get('voter_id')} voted for {p.get('target_id')}")
        elif t == "agent.eliminated":
            how = {"killed": "was killed in the night",
                   "voted_out": "was voted out"}.get(p.get("reason"), "was eliminated")
            lines.append(f">> {p.get('agent_id')} {how}.")
        else:  # unknown/future event types: degrade gracefully rather than drop
            lines.append(f"({t})")
    return "\n".join(lines)


_TALK_ACTIONS = {"speak", "wolf_chat"}

_RULES = (
    "Werewolf: villagers and a seer try to find and vote out the werewolves; werewolves "
    "secretly kill at night and blend in by day. Wolves win at parity, village wins when no "
    "wolves remain."
)

_FACTION_GUIDANCE = {
    "werewolves": "You are a werewolf. Coordinate with your allies, deflect suspicion, and "
                  "steer votes toward villagers without exposing yourself.",
    "village": "You are on the village side. Read the table, find the wolves, and build a "
               "consensus vote. If you are the seer, use your checks wisely without dying for it.",
}

_OUTPUT_CONTRACT = (
    "Respond with a single json object and nothing else, with exactly these keys: "
    '{"private_reasoning": string, "updated_beliefs": {"suspicion": {agent_id: number 0-1}, '
    '"known_facts": [string], "notes": string, "strategy": string}, '
    '"action": {"target": string|null}, "message": string}. '
    "suspicion is your wolf-likelihood estimate per player. Keep message in character and brief."
)


def temperature_for(action_type: str) -> float:
    return 0.8 if action_type in _TALK_ACTIONS else 0.2


def _faction(role: str) -> str:
    return "werewolves" if role == "werewolf" else "village"


def system_prompt(self_role: str, persona: str) -> str:
    return (
        f"You are playing a social-deduction game. {_RULES}\n"
        f"Your secret role: {self_role}. {_FACTION_GUIDANCE[_faction(self_role)]}\n"
        f"Stay in character. Your persona: {persona}\n\n"
        f"{_OUTPUT_CONTRACT}"
    )


def _task_line(action_space: ActionSpace) -> str:
    at = action_space.action_type
    if at in _TALK_ACTIONS:
        return f"It is your turn to {at}. Speak; no target is needed."
    targets = ", ".join(action_space.targets) or "(none available)"
    abstain = " You may abstain (target null)." if action_space.allow_abstain else ""
    return (f"Your task: {at}. Choose action.target from exactly these legal targets: "
            f"[{targets}].{abstain}")


def user_prompt(observation: Observation, action_space: ActionSpace, beliefs: BeliefState) -> str:
    # Stable prefix first (cache-friendly): the append-only transcript. Then volatile suffix
    # (phase/round/roster/allies/beliefs/task) that changes every turn.
    living = [e.id for e in observation.roster if e.alive]
    dead = [e.id for e in observation.roster if not e.alive]
    # Dead players left in the suspicion dict get re-injected every turn and keep the model
    # reasoning about the eliminated; show only living suspects.
    beliefs_view = beliefs.living_view(set(living))
    dead_line = ""
    if dead:
        dead_line = ("Eliminated (dead — cannot speak, vote, or be targeted; "
                     f"do not address them): {dead}.\n")
    return (
        f"What you have seen so far (your visible transcript):\n"
        f"{render_history(observation.transcript)}\n\n"
        f"--- current turn ---\n"
        f"Phase: {observation.phase}, round {observation.round}. You are {observation.self_id}.\n"
        f"Living players: {living}.\n"
        f"{dead_line}"
        f"Your allies (fellow wolves): {observation.allies}.\n"
        f"Your current beliefs: {beliefs_view.model_dump_json()}\n"
        f"{_task_line(action_space)}"
    )


def build_messages(observation: Observation, action_space: ActionSpace,
                   beliefs: BeliefState, persona: str) -> list[dict]:
    return [
        {"role": "system", "content": system_prompt(observation.self_role, persona)},
        {"role": "user", "content": user_prompt(observation, action_space, beliefs)},
    ]
