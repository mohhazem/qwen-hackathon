"""The reasoning seam. One structured LLM call per ctx.ask, backed by a persistent
BeliefState. Routes discussion turns to the discussion model and votes/checks to the cheap
action model (both non-thinking, so JSON mode works). Transient/parse failures fall back to a
safe decision; a QwenTerminalError (dead quota / open circuit) propagates so the engine aborts."""
import json
import logging

from app.config import settings
from app.games.werewolf import prompts
from app.games.werewolf.beliefs import BeliefState
from app.players.base import AgentDecision
from app.players.qwen_errors import QwenTerminalError

logger = logging.getLogger(__name__)

_TALK_ACTIONS = {"speak", "wolf_chat"}


def _parse_json(raw: str) -> dict:
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end > start:
            return json.loads(raw[start:end + 1])  # may still raise -> caller handles
        raise


class QwenPlayer:
    def __init__(self, id: str, client, persona: str = "", beliefs: BeliefState | None = None,
                 discussion_model: str | None = None, action_model: str | None = None) -> None:
        self.id = id
        self._client = client
        self._persona = persona
        self.beliefs = beliefs or BeliefState()
        self._discussion_model = discussion_model or settings.qwen_discussion_model
        self._action_model = action_model or settings.qwen_action_model

    def _model_for(self, action_type: str) -> str:
        return self._discussion_model if action_type in _TALK_ACTIONS else self._action_model

    async def decide(self, observation=None, action_space=None) -> AgentDecision:
        action_type = action_space.action_type
        messages = prompts.build_messages(observation, action_space, self.beliefs, self._persona)
        try:
            raw = await self._client.complete(
                messages, temperature=prompts.temperature_for(action_type),
                model=self._model_for(action_type), extra_body={"enable_thinking": False})
            data = _parse_json(raw)
        except QwenTerminalError:
            raise  # dead quota / open circuit -> let the engine abort loudly
        except Exception:
            logger.warning("QwenPlayer %s failed on %s; using safe fallback", self.id, action_type,
                           exc_info=True)
            return self._fallback(action_type)

        self.beliefs.apply(data.get("updated_beliefs") or {})
        action = None
        if action_type not in _TALK_ACTIONS:
            proposed = data.get("action") or {}
            action = {"type": action_type, "target": proposed.get("target")}
        return AgentDecision(
            message=data.get("message"),
            action=action,
            telemetry={
                "private_reasoning": data.get("private_reasoning", ""),
                "beliefs": self.beliefs.model_dump(),
                "fallback": False,
            },
        )

    def _fallback(self, action_type: str) -> AgentDecision:
        action = None if action_type in _TALK_ACTIONS else {"type": action_type, "target": None}
        return AgentDecision(message=None, action=action,
                             telemetry={"beliefs": self.beliefs.model_dump(), "fallback": True})
