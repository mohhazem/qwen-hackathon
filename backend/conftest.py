# Ensures the backend root is on sys.path for `import app.*` during tests.
#
# HARD GUARD: the test suite must never touch the real Qwen/DashScope API.
#
# Several integration tests create games through the real REST route + runner with no
# injected players (POST /api/games {"game_type": "werewolf"} in test_ws / test_human_rest,
# and WerewolfGame(human=...) in test_human_seat). That path falls through to
# build_default_players(settings.qwen_api_key); when a developer's backend/.env holds a real
# key it would spin up real Qwen agents and run full games against the live API — burning
# quota and making the suite slow. We blank the key for the whole test session so that path
# always takes the deterministic ScriptedPlayer fallback.
#
# The one intentional live check (tests/test_qwen_live.py) opts back in by setting
# QWEN_LIVE_TEST=1, which leaves the key untouched.
import os

if not os.getenv("QWEN_LIVE_TEST"):
    # Strip from both the process env (so a fresh Settings() can't repopulate it) and the
    # already-instantiated module singleton that build_default_players reads at runtime.
    os.environ.pop("QWEN_API_KEY", None)
    from app.config import settings

    settings.qwen_api_key = ""
