from app.players.qwen_errors import (
    QwenTerminalError,
    extract_status_and_code,
    is_terminal,
)


class FakeAPIError(Exception):
    """Stand-in for openai.APIStatusError: has .status_code and a .body dict with a code."""
    def __init__(self, status_code, code):
        super().__init__("api error")
        self.status_code = status_code
        self.body = {"error": {"code": code}} if code else None


def test_terminal_quota_429_is_terminal():
    assert is_terminal(429, "AllocationQuota") is True
    assert is_terminal(429, "Arrearage") is True


def test_throttle_429_is_retryable():
    assert is_terminal(429, "Throttling.RateQuota") is False
    assert is_terminal(429, "Throttling.AllocationQuota") is False


def test_auth_and_bad_request_are_terminal():
    assert is_terminal(401, "InvalidApiKey") is True
    assert is_terminal(400, "InvalidParameter") is True
    assert is_terminal(404, "ModelNotFound") is True


def test_5xx_and_timeout_and_unknown_are_retryable():
    assert is_terminal(500, "InternalError") is False
    assert is_terminal(503, None) is False
    assert is_terminal(None, None) is False  # connection error: retry


def test_extract_status_and_code_reads_openai_error_shape():
    status, code = extract_status_and_code(FakeAPIError(429, "AllocationQuota"))
    assert status == 429 and code == "AllocationQuota"
    status, code = extract_status_and_code(RuntimeError("boom"))
    assert status is None and code is None


def test_terminal_error_carries_code():
    err = QwenTerminalError("quota gone", code="AllocationQuota")
    assert err.code == "AllocationQuota"
    assert isinstance(err, Exception)
