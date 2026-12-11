"""Tiny in-memory rate limiter for /auth/login: 5 tries per minute per IP.

Good enough for a single-server demo. In production this would live in Redis so
that all server instances share the same counters.
"""

import time
from collections import defaultdict, deque

from fastapi import Request

from app.errors import TooManyRequests

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 60

_attempts: dict[str, deque] = defaultdict(deque)


def check_login_rate_limit(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    window = _attempts[ip]
    while window and now - window[0] > WINDOW_SECONDS:
        window.popleft()
    if len(window) >= MAX_ATTEMPTS:
        raise TooManyRequests("Too many login attempts. Please wait a minute and try again", "TOO_MANY_ATTEMPTS")
    window.append(now)


def reset_rate_limit() -> None:
    """Used by tests."""
    _attempts.clear()
