"""M1 placeholder game: exercises every event type to prove the watch path.
Registered under game_type "werewolf"; M2 replaces this binding with the real engine."""
from app.engine.base import GameDefinition, Outcome
from app.players.base import AgentDecision
from app.players.mock import MockPlayer

_AGENTS = [
    {"id": "ada", "name": "Ada", "persona": "calm analyst"},
    {"id": "ben", "name": "Ben", "persona": "quick accuser"},
]


class DemoGame(GameDefinition):
    game_type = "werewolf"

    def __init__(self) -> None:
        self.players = [
            MockPlayer("ada", [AgentDecision(message="It was quiet tonight.")]),
            MockPlayer("ben", [AgentDecision(message="Too quiet. I suspect Ada.")]),
        ]

    async def play(self, ctx) -> Outcome:
        await ctx.emit("game.created", {"game_type": "werewolf", "agents": _AGENTS})
        await ctx.set_phase("day_discussion", 1)
        for p in self.players:
            d = await ctx.ask(p)
            await ctx.emit("agent.message",
                           {"agent_id": p.id, "text": d.message or "", "channel": "public"})
        await ctx.set_phase("day_vote", 1)
        await ctx.emit("agent.vote", {"voter_id": "ben", "target_id": "ada"})
        await ctx.emit("agent.eliminated", {"agent_id": "ada", "reason": "voted_out"})
        outcome = Outcome(
            winner="ben",
            summary="A short demonstration game.",
            reveals=[{"agent_id": "ada", "role": "villager"},
                     {"agent_id": "ben", "role": "villager"}],
        )
        await ctx.emit("game.ended", outcome.model_dump())
        return outcome
