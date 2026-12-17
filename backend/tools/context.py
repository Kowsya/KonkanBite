"""Per-request context shared by tools (current user, profile, artifacts produced during the run)."""
from __future__ import annotations

import threading
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from langchain_core.runnables import RunnableConfig

_CURRENT: ContextVar[str | None] = ContextVar("kb_run_id", default=None)
_REGISTRY: dict[str, "RunContext"] = {}
_LOCK = threading.Lock()


@dataclass
class RunContext:
    user_id: int
    profile: dict = field(default_factory=dict)
    plans: list[str] = field(default_factory=list)
    bookings: list[str] = field(default_factory=list)
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex)


@contextmanager
def run_context(user_id: int, profile: dict | None = None):
    ctx = RunContext(user_id=user_id, profile=dict(profile or {}))
    with _LOCK:
        _REGISTRY[ctx.run_id] = ctx
    token = _CURRENT.set(ctx.run_id)
    try:
        yield ctx
    finally:
        _CURRENT.reset(token)
        with _LOCK:
            _REGISTRY.pop(ctx.run_id, None)


def get_ctx(config: RunnableConfig | None) -> RunContext:
    """Find the run context via the config (preferred) or the context variable (fallback)."""
    run_id = ((config or {}).get("configurable") or {}).get("run_id") or _CURRENT.get()
    ctx = _REGISTRY.get(run_id) if run_id else None
    if ctx is None:
        raise RuntimeError("No active KonkanBite run context (user is not identified).")
    return ctx
