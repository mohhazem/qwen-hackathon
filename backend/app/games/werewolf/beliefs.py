"""The persistent per-agent belief layer (theory-of-mind core). Held inside each
QwenPlayer, fed into every prompt, and updated by each call's `updated_beliefs`.
Mirrors the agent.belief_updated payload shape (events/schemas.py). god-view content:
`known_facts` is free text and `suspicion` is numeric — no typed {id: role} field."""
from pydantic import BaseModel, Field

MAX_KNOWN_FACTS = 12  # bound the volatile suffix; older facts live on in suspicion/notes/strategy


class BeliefState(BaseModel):
    suspicion: dict[str, float] = Field(default_factory=dict)   # agent_id -> wolf-likelihood 0..1
    known_facts: list[str] = Field(default_factory=list)        # free-text observations
    notes: str = ""
    strategy: str = ""

    def living_view(self, living: set[str]) -> "BeliefState":
        """A copy whose suspicion is limited to living players. Dead suspects left in the
        dict get re-injected into every prompt and keep agents reasoning about the dead."""
        return self.model_copy(update={
            "suspicion": {k: v for k, v in self.suspicion.items() if k in living},
        })

    def apply(self, update: dict) -> None:
        """Merge a model-produced updated_beliefs dict in place. Defensive: never raises."""
        if not isinstance(update, dict):
            return
        suspicion = update.get("suspicion")
        if isinstance(suspicion, dict):
            for agent_id, value in suspicion.items():
                try:
                    self.suspicion[str(agent_id)] = max(0.0, min(1.0, float(value)))
                except (TypeError, ValueError):
                    continue
        facts = update.get("known_facts")
        if isinstance(facts, list):
            self.known_facts = [str(f) for f in facts][-MAX_KNOWN_FACTS:]
        if isinstance(update.get("notes"), str):
            self.notes = update["notes"]
        if isinstance(update.get("strategy"), str):
            self.strategy = update["strategy"]
