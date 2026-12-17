"""Shared API helpers."""
from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException

from ..config import settings

_hits: dict[int, deque] = defaultdict(deque)


def rate_limit_chat(user_id: int) -> None:
    now = time.monotonic()
    q = _hits[user_id]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= settings.CHAT_RATE_LIMIT_PER_MINUTE:
        raise HTTPException(429, "You're sending messages quickly. Please wait a few seconds and try again.")
    q.append(now)
