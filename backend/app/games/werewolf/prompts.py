"""Assemble the two chat messages for one QwenPlayer decision, and pick a temperature.
System = role + rules + persona + strategy guidance + the JSON output contract (the word
'json' is required by DashScope's JSON mode). User = visibility-scoped transcript +
current beliefs + the task with the explicit legal targets."""
import json

from app.games.werewolf.beliefs import BeliefState
from app.games.werewolf.observation import ActionSpace, Observation


def render_history(transcript: list[dict]) -> str:
    """The history-rendering SEAM (Phase-2 swaps this for a structured log + window).
    Phase 1: compact, lossless projection — keep type + payload, drop the frontend envelope
    (seq/game_id/ts), and serialize without indentation. The growing transcript is an
    append-only prefix, so this string stays cache-friendly turn to turn."""
    if not transcript:
        return "(no events yet)"
    rows = [{"t": e.get("type"), **(e.get("payload") or {})} for e in transcript]
    return json.dumps(rows, separators=(",", ":"), ensure_ascii=False)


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
    return (
        f"What you have seen so far (your visible transcript):\n"
        f"{render_history(observation.transcript)}\n\n"
        f"--- current turn ---\n"
        f"Phase: {observation.phase}, round {observation.round}. You are {observation.self_id}.\n"
        f"Living/known players: {living}.\n"
        f"Your allies (fellow wolves): {observation.allies}.\n"
        f"Your current beliefs: {beliefs.model_dump_json()}\n"
        f"{_task_line(action_space)}"
    )


def build_messages(observation: Observation, action_space: ActionSpace,
                   beliefs: BeliefState, persona: str) -> list[dict]:
    return [
        {"role": "system", "content": system_prompt(observation.self_role, persona)},
        {"role": "user", "content": user_prompt(observation, action_space, beliefs)},
    ]
