"""Opt-in live check against real DashScope. Skipped by default. Run the real demo with:
    QWEN_LIVE_TEST=1 QWEN_API_KEY=sk-... python -m pytest tests/test_qwen_live.py -v
"""
import os

import pytest

from app.config import settings
from app.games.werewolf.observation import ActionSpace, Observation, RosterEntry
from app.players.qwen_client import QwenClient, build_openai_transport
from app.players.qwen_player import QwenPlayer

pytestmark = pytest.mark.skipif(
    not os.getenv("QWEN_LIVE_TEST"),
    reason="set QWEN_LIVE_TEST=1 (and QWEN_API_KEY) to run the live DashScope demo check",
)


async def test_live_qwen_player_returns_a_parseable_decision():
    transport = build_openai_transport(
        api_key=settings.qwen_api_key, base_url=settings.qwen_base_url, model=settings.qwen_model)
    player = QwenPlayer("aldric", QwenClient(transport), persona="stern logician")
    obs = Observation(
        self_id="aldric", self_role="villager", phase="day_discussion", round=1,
        roster=[RosterEntry(id="aldric", name="Aldric", alive=True),
                RosterEntry(id="bram", name="Bram", alive=True)],
        allies=[], transcript=[])
    decision = await player.decide(obs, ActionSpace(action_type="speak", targets=[], allow_abstain=False))
    assert decision.telemetry["fallback"] is False
    assert isinstance(decision.message, str) and decision.message
