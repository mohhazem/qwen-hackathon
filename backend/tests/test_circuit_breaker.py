from app.players.circuit_breaker import CircuitBreaker


class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t


def test_unknown_key_is_allowed():
    assert CircuitBreaker().allow("qwen-flash") is True


def test_opens_after_threshold_consecutive_failures():
    cb = CircuitBreaker(threshold=2, cooldown=30.0, now=Clock())
    cb.record_failure("m"); assert cb.allow("m") is True   # 1 < 2
    cb.record_failure("m"); assert cb.allow("m") is False   # 2 >= 2 -> open


def test_success_resets_failure_count():
    cb = CircuitBreaker(threshold=2, now=Clock())
    cb.record_failure("m"); cb.record_success("m"); cb.record_failure("m")
    assert cb.allow("m") is True  # counter reset by the success


def test_terminal_failure_latches_open_even_after_cooldown():
    clock = Clock()
    cb = CircuitBreaker(threshold=5, cooldown=10.0, now=clock)
    cb.record_failure("m", terminal=True)
    assert cb.allow("m") is False
    clock.t = 1000.0
    assert cb.allow("m") is False  # latched: a dead quota never auto-probes


def test_half_open_probe_after_cooldown():
    clock = Clock()
    cb = CircuitBreaker(threshold=1, cooldown=10.0, now=clock)
    cb.record_failure("m"); assert cb.allow("m") is False   # open
    clock.t = 10.0
    assert cb.allow("m") is True                             # one probe allowed
    assert cb.allow("m") is False                            # window re-closes until probe resolves
    cb.record_success("m")
    assert cb.allow("m") is True                             # probe succeeded -> closed


def test_per_key_isolation():
    cb = CircuitBreaker(threshold=1, now=Clock())
    cb.record_failure("dead")
    assert cb.allow("dead") is False
    assert cb.allow("alive") is True  # a different model is unaffected
