"""The Werewolf engine: a deterministic moderator. Agents propose; the engine disposes.
Runs on injected players (tests) or default players built by build_default_players
(registry/autostart path). Real Qwen agents are used when a key is present; otherwise
falls back to deterministic ScriptedPlayers (M2 behavior)."""
import logging

from app.config import settings
from app.engine.base import GameDefinition, Outcome
from app.events.audience import PUBLIC, private_to, shared, spectator_only
from app.games.werewolf.config import WerewolfConfig, assign_roles, assign_roles_with_human
from app.games.werewolf.observation import ActionSpace, build_observation, legal_targets
from app.games.werewolf.state import GameState, check_winner
from app.games.werewolf.transcript import Transcript
from app.players.circuit_breaker import CircuitBreaker
from app.players.human import HumanPlayer, HumanSpec
from app.players.mock import ScriptedPlayer, random_legal_policy
from app.players.qwen_errors import QwenTerminalError

logger = logging.getLogger(__name__)

_ABSTAINABLE = {"night_kill_vote", "day_vote", "seer_check"}


def build_default_players(config: WerewolfConfig, api_key: str) -> dict:
    """Registry/autostart path. Real Qwen agents when a key is present; otherwise the
    deterministic ScriptedPlayer fallback (M2 behavior) so a keyless clone still runs."""
    if api_key:
        from app.players.qwen_client import QwenClient, build_openai_transport
        from app.players.qwen_player import QwenPlayer

        transport = build_openai_transport(api_key=api_key, base_url=settings.qwen_base_url)
        breaker = CircuitBreaker(threshold=settings.qwen_breaker_threshold,
                                 cooldown=settings.qwen_breaker_cooldown)
        client = QwenClient(transport, breaker=breaker, max_retries=settings.qwen_retry_max_attempts)
        return {a.id: QwenPlayer(a.id, client, persona=a.persona,
                                 discussion_model=settings.qwen_discussion_model,
                                 action_model=settings.qwen_action_model)
                for a in config.roster}

    logger.warning("QWEN_API_KEY not set — falling back to ScriptedPlayer (no real agents)")
    # seed pins role assignment (assign_roles) but not per-player sequences; all default players
    # share it (fine for seed=None, the real random path; full-game reproducibility requires external wrapping)
    return {a.id: ScriptedPlayer(a.id, random_legal_policy(config.seed)) for a in config.roster}


class WerewolfGame(GameDefinition):
    game_type = "werewolf"

    def __init__(self, config: WerewolfConfig | None = None, players: dict | None = None,
                 human: HumanSpec | None = None) -> None:
        self.config = config or WerewolfConfig()
        self.human_seat = self.config.roster[0].id if human is not None else None
        if human is not None and human.role and self.config.roles is None:
            pinned = assign_roles_with_human(self.config, self.human_seat, human.role)
            self.config = self.config.model_copy(update={"roles": pinned})
        self.roles = assign_roles(self.config)
        self.state = GameState.new(self.config.roster, self.roles)
        self._wolf_seats = frozenset(
            i for i in self.state.living() if self.state.faction_of(i) == "werewolves"
        )
        players = players or build_default_players(self.config, settings.qwen_api_key)
        self.human_token = None
        if human is not None:
            session = human.sessions.create(human.game_id, self.human_seat)
            self.human_token = session.token
            players[self.human_seat] = HumanPlayer(
                self.human_seat, session.token, human.sessions, timeout=human.timeout)
        self._players = players
        self._tx = Transcript()

    # --- helpers -------------------------------------------------------------

    async def _set_phase(self, ctx, phase: str) -> None:
        self.state.phase = phase
        ev = await ctx.set_phase(phase, self.state.round)
        self._tx.add_public(ev)  # agents need night/day/round markers in their memory

    async def _emit_msg(self, ctx, agent_id: str, text: str, channel: str, audience: dict) -> dict:
        return await ctx.emit("agent.message", {"agent_id": agent_id, "text": text, "channel": channel},
                              audience=audience)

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
        beliefs = decision.telemetry.get("beliefs")
        if beliefs and not decision.telemetry.get("fallback"):
            await ctx.emit("agent.belief_updated", {
                "agent_id": agent_id, "round": self.state.round, "beliefs": beliefs,
            }, audience=spectator_only())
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
            ev = await self._emit_msg(ctx, wid, decision.message or "", "private", shared(*self._wolf_seats))
            self._tx.add_wolves(ev)

        tally: dict[str, int] = {}  # wolf kill votes
        for wid in wolves:
            decision, space = await self._ask(ctx, wid, "night_kill_vote")
            target = self._resolve_target(decision, space)
            if target:
                ev = await ctx.emit("agent.vote", {"voter_id": wid, "target_id": target},
                                    audience=shared(*self._wolf_seats))
                self._tx.add_wolves(ev)
                tally[target] = tally.get(target, 0) + 1
        victim = self._unique_max(tally)

        for sid in seers:  # seer checks (still acts even if it is tonight's victim)
            decision, space = await self._ask(ctx, sid, "seer_check")
            target = self._resolve_target(decision, space)
            if target:
                role = self.state.role_of(target)
                ev = await self._emit_msg(ctx, sid, f"Your vision: {target} is a {role}.", "private",
                                          shared(sid))
                self._tx.add_seer(sid, ev)

        if victim:
            self.state.kill(victim)
            ev = await ctx.emit("agent.eliminated", {"agent_id": victim, "reason": "killed"})
            self._tx.add_public(ev)  # the death is public knowledge by morning

    # --- day -----------------------------------------------------------------

    async def _run_day_discussion(self, ctx) -> None:
        await self._set_phase(ctx, "day_discussion")
        for agent_id in self.state.living():
            decision, _ = await self._ask(ctx, agent_id, "speak")
            ev = await self._emit_msg(ctx, agent_id, decision.message or "", "public", PUBLIC)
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
            ev = await ctx.emit("agent.eliminated", {"agent_id": out, "reason": "voted_out"})
            self._tx.add_public(ev)  # the vote OUTCOME, so agents stop addressing the exiled

    # --- orchestration -------------------------------------------------------

    async def _emit_opening(self, ctx) -> None:
        await ctx.emit("game.created", {
            "game_type": "werewolf",
            "agents": [a.model_dump() for a in self.config.roster],
        })
        await ctx.truth.set("roles", self.roles)
        if self.human_seat is not None:
            role = self.roles[self.human_seat]
            allies = [w for w in self._wolf_seats if w != self.human_seat] if role == "werewolf" else []
            await ctx.emit("agent.role_assigned",
                           {"seat": self.human_seat, "role": role, "allies": allies},
                           audience=private_to(self.human_seat))

    async def play(self, ctx) -> Outcome:
        await self._emit_opening(ctx)

        winner: str | None = None
        try:
            while winner is None and self.state.round < self.config.max_rounds:
                self.state.round += 1
                await self._run_night(ctx)
                winner = check_winner(self.state)
                if winner:
                    break
                await self._run_day_discussion(ctx)
                await self._run_day_vote(ctx)
                winner = check_winner(self.state)
        except QwenTerminalError as exc:
            await ctx.emit("game.error", {
                "reason": f"LLM provider failure — game aborted ({exc})",
                "code": exc.code, "phase": self.state.phase, "round": self.state.round,
            })
            return Outcome(winner="aborted",
                           summary="The game was aborted: the LLM provider became unavailable.",
                           reveals=[])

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
        }.get(winner, "The rounds ran out; the standoff never broke.")
