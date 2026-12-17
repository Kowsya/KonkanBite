"""Loads system prompts from the /prompts folder so they live in version control, not in code."""
from __future__ import annotations

from functools import lru_cache

from ..config import settings


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    return (settings.PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
