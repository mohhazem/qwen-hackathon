"""Classify DashScope/Qwen failures into retryable vs terminal. DashScope overloads
HTTP 429 — `Throttling.*` is a transient rate limit (retry), but `AllocationQuota` /
quota-exhausted is terminal (a dead free tier; retrying just burns requests). So we key
on the error CODE, not only the status."""
from typing import Any

# Terminal DashScope error codes (never retry — they won't succeed on retry).
_TERMINAL_CODES = {
    "AllocationQuota",                # "Free allocated quota exceeded"
    "AllocationQuota.FreeTierOnly",
    "Arrearage",                      # account overdue / no balance
    "InvalidApiKey", "invalid_api_key",
    "CommodityNotPurchased", "PrepaidBillOverdue", "PostpaidBillOverdue",
}
# Retryable codes that share an otherwise-terminal status family.
_RETRYABLE_CODE_PREFIXES = ("Throttling",)
# Statuses that are terminal regardless of code (client errors / auth / not-found).
_TERMINAL_STATUSES = {400, 401, 403, 404}


class QwenTerminalError(Exception):
    """A non-retryable provider failure (quota/auth/bad-request) or an open circuit.
    Propagates past QwenPlayer's per-turn fallback so the engine can abort loudly."""

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


def extract_status_and_code(exc: Exception) -> tuple[int | None, str | None]:
    """Best-effort pull of (http_status, dashscope_code) off an OpenAI SDK exception."""
    status = getattr(exc, "status_code", None)
    code = getattr(exc, "code", None)
    if code is None:
        body: Any = getattr(exc, "body", None)
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                code = err.get("code")
    return (status if isinstance(status, int) else None,
            code if isinstance(code, str) else None)


def is_terminal(status: int | None, code: str | None) -> bool:
    if code:
        if any(code.startswith(p) for p in _RETRYABLE_CODE_PREFIXES):
            return False
        if code in _TERMINAL_CODES:
            return True
    if status in _TERMINAL_STATUSES:
        return True
    return False  # 5xx / 408 / 409 / 429-throttle / connection errors -> retry
