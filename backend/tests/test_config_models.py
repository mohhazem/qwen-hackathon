from app.config import Settings


def test_default_tiering_models():
    s = Settings()
    assert s.qwen_discussion_model == "qwen3-235b-a22b"
    assert s.qwen_action_model == "qwen-flash"


def test_default_resilience_knobs():
    s = Settings()
    assert s.qwen_retry_max_attempts == 4
    assert s.qwen_breaker_threshold == 5
    assert s.qwen_breaker_cooldown == 45.0
