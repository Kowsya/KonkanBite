"""Model router: Gemini keys -> Groq keys -> live Goan data assistant.

Failure handling
----------------
Temporary errors are retried with exponential back-off. Quota, authentication,
provider, and model errors move to the next configured key/model. Request/schema
errors fall back to the local live-data assistant. Booking tools should continue
using their existing idempotency and explicit-confirmation safeguards.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ..config import settings
from ..database import SessionLocal, User
from ..tools.context import run_context
from . import diet, live_assistant

log = logging.getLogger("konkanbite.router")

COOLDOWN_SECONDS = {"quota": 90, "fallback": 600, "retry": 20, "fatal": 20}


@dataclass
class RouterResult:
    reply: str
    provider: str
    degraded: bool = False
    notice: str = ""
    plan_ids: list[str] = field(default_factory=list)
    booking_refs: list[str] = field(default_factory=list)
    offline_plan: dict | None = None
    source: str = "ai"
    attempts: list[dict] = field(default_factory=list)


def classify_error(exc: BaseException) -> str:
    """Classify provider errors so the router can choose the next action."""
    name = type(exc).__name__.lower()
    msg = str(exc).lower()

    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)) or "timeout" in name or "timed out" in msg:
        return "retry"
    if any(term in msg for term in (
        "quota", "resource_exhausted", "resource exhausted", "exceeded your current",
        "insufficient_quota",
    )):
        return "quota"
    if any(term in name for term in ("recursion", "validation", "badrequest", "invalidargument")) or "recursion limit" in msg:
        return "fatal"
    if any(term in msg for term in (
        "401", "403", "api key", "api_key", "permission", "unauthenticated",
        "invalid_api_key", "credentials", "unauthorized",
    )) or any(term in name for term in ("auth", "permission")):
        return "fallback"
    if any(term in msg for term in (
        "429", "rate limit", "ratelimit", "too many requests", "503", "502", "500",
        "overloaded", "unavailable", "connection", "temporarily", "deadline", "internal",
    )) or any(term in name for term in (
        "ratelimit", "connection", "unavailable", "internalserver", "servererror", "apierror",
    )):
        return "retry"
    if "400" in msg or "invalid request" in msg or "bad request" in msg:
        return "fatal"
    return "retry"


def message_text(content: Any) -> str:
    """Convert common model response content formats to plain text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and part.get("type", "text") == "text":
                parts.append(str(part.get("text", "")))
        return "".join(parts)
    return str(content or "")


def is_model_problem(exc: BaseException) -> bool:
    """Return True when a model name appears unsupported or retired."""
    msg = str(exc).lower()
    return (
        any(term in msg for term in (
            "404", "not found", "no longer available", "not supported", "is not a valid model",
        ))
        and "api key" not in msg
        and "api_key" not in msg
    )


class ModelRouter:
    def __init__(self) -> None:
        # Include key index in the cache key, because each key is tried separately.
        self._agents: dict[tuple[str, str, int], Any] = {}
        self._health: dict[str, dict] = {}
        self._good_model: dict[str, str] = {}
        self._mcp_tools: list | None = None
        self._lock = asyncio.Lock()

    # ---- provider configuration ---------------------------------------------
    def configured_providers(self) -> list[str]:
        key_lists = {
            "gemini": settings.GOOGLE_API_KEYS,
            "groq": settings.GROQ_API_KEYS,
        }
        return [
            provider for provider in settings.PROVIDER_ORDER
            if provider in key_lists and key_lists[provider]
        ]

    def models_for(self, provider: str) -> list[str]:
        if provider == "gemini":
            names = [settings.GEMINI_MODEL, *settings.GEMINI_MODEL_FALLBACKS]
        elif provider == "groq":
            names = [settings.GROQ_MODEL]
        else:
            names = []
        names = list(dict.fromkeys(name for name in names if name))
        good_model = self._good_model.get(provider)
        if good_model and good_model in names:
            return [good_model, *[name for name in names if name != good_model]]
        return names

    def _make_model(self, provider: str, model: str, api_key: str):
        if provider == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(
                model=model,
                google_api_key=api_key,
                temperature=0.4,
                max_retries=0,
                timeout=settings.MODEL_TIMEOUT_SECONDS,
            )
        if provider == "groq":
            from langchain_groq import ChatGroq

            return ChatGroq(
                model=model,
                api_key=api_key,
                temperature=0.4,
                max_retries=0,
                timeout=settings.MODEL_TIMEOUT_SECONDS,
            )
        raise ValueError(f"Unknown provider '{provider}'")

    async def _agent(self, provider: str, model: str, api_key: str, key_index: int):
        cache_key = (provider, model, key_index)
        async with self._lock:
            if cache_key not in self._agents:
                from ..agents.factory import build_agent

                extra_tools = []
                if settings.USE_MCP:
                    if self._mcp_tools is None:
                        from ..agents.mcp_client import load_mcp_tools
                        self._mcp_tools = await load_mcp_tools()
                    extra_tools = self._mcp_tools

                llm = self._make_model(provider, model, api_key)
                self._agents[cache_key] = build_agent(llm, extra_food_tools=extra_tools)
            return self._agents[cache_key]

    # ---- health ---------------------------------------------------------------
    def _h(self, provider: str) -> dict:
        return self._health.setdefault(
            provider,
            {"failures": 0, "cooldown_until": 0.0, "last_error": None, "last_kind": None},
        )

    def _cooling(self, provider: str) -> bool:
        return self._h(provider)["cooldown_until"] > time.monotonic()

    def _fail(self, provider: str, exc: BaseException, kind: str, model: str = "") -> None:
        health = self._h(provider)
        health["failures"] += 1
        health["last_kind"] = kind
        prefix = f"{model}: " if model else ""
        health["last_error"] = f"{prefix}{type(exc).__name__}: {str(exc)[:220]}"
        health["cooldown_until"] = time.monotonic() + COOLDOWN_SECONDS.get(kind, 0)

    def _ok(self, provider: str) -> None:
        self._h(provider).update(
            failures=0, cooldown_until=0.0, last_error=None, last_kind=None,
        )

    def status(self) -> dict:
        now = time.monotonic()
        configured = self.configured_providers()
        return {
            "providers": [
                {
                    "name": provider,
                    "models": self.models_for(provider),
                    "configured": provider in configured,
                    "key_count": len(
                        settings.GOOGLE_API_KEYS if provider == "gemini"
                        else settings.GROQ_API_KEYS if provider == "groq" else []
                    ),
                    "cooling_down": self._cooling(provider),
                    "cooldown_seconds_left": max(
                        0, int(self._h(provider)["cooldown_until"] - now),
                    ),
                    "failures": self._h(provider)["failures"],
                    "last_error_kind": self._h(provider)["last_kind"],
                    "last_error": self._h(provider)["last_error"],
                }
                for provider in settings.PROVIDER_ORDER
            ],
            "live_data_fallback": True,
            "mcp_enabled": settings.USE_MCP,
        }

    def _why(self, prefix: str) -> str:
        details = [
            f"{provider.title()}: {self._h(provider)['last_error']}"
            for provider in self.configured_providers()
            if self._h(provider)["last_error"]
        ]
        return prefix + (" (" + " | ".join(details) + ")" if details else "")

    # ---- main entry -----------------------------------------------------------
    async def run(
        self,
        *,
        user: User,
        profile: dict | None,
        history: list[dict],
        message: str,
    ) -> RouterResult:
        providers = self.configured_providers()
        attempts: list[dict] = []
        normalized_profile = diet.normalize_profile(profile)

        if not providers:
            return self._fallback(
                user, profile, message, attempts,
                "No AI key is configured. Set GOOGLE_API_KEYS and/or GROQ_API_KEYS in .env",
            )

        context_line = (
            f"(Context for you, not from the visitor: today is {date.today().isoformat()}; "
            f"visitor name: {user.name}; profile for this session: "
            f"{diet.describe_profile(normalized_profile)}; "
            f"stay area: {normalized_profile['base_area'] or 'unknown'}.)"
        )
        messages = [
            {"role": item["role"], "content": item["content"]}
            for item in history[-10:]
        ]
        messages.append({"role": "user", "content": f"{message}\n\n{context_line}"})

        key_lists = {
            "gemini": settings.GOOGLE_API_KEYS,
            "groq": settings.GROQ_API_KEYS,
        }
        usable = [provider for provider in providers if not self._cooling(provider)]

        for provider in usable:
            keys = key_lists.get(provider, [])
            for key_index, api_key in enumerate(keys):
                for model in self.models_for(provider):
                    model_failed = False
                    for attempt_number in range(settings.MODEL_MAX_RETRIES + 1):
                        try:
                            agent = await self._agent(provider, model, api_key, key_index)
                            with run_context(user.id, profile) as context:
                                result = await asyncio.wait_for(
                                    agent.ainvoke(
                                        {"messages": messages},
                                        config={
                                            "configurable": {"run_id": context.run_id},
                                            "recursion_limit": settings.AGENT_RECURSION_LIMIT,
                                        },
                                    ),
                                    timeout=settings.MODEL_TIMEOUT_SECONDS * 2,
                                )
                                reply = message_text(result["messages"][-1].content).strip()
                                plan_ids = list(dict.fromkeys(context.plans))
                                booking_refs = list(dict.fromkeys(context.bookings))

                            if not reply:
                                raise RuntimeError("The model returned an empty response.")

                            had_failures = any(item.get("outcome") != "ok" for item in attempts)
                            self._ok(provider)
                            self._good_model[provider] = model
                            attempts.append({
                                "provider": provider,
                                "model": model,
                                "key_index": key_index + 1,
                                "outcome": "ok",
                            })
                            return RouterResult(
                                reply=reply,
                                provider=provider,
                                notice=(
                                    "Answered using a fallback after an earlier AI attempt failed."
                                    if had_failures else ""
                                ),
                                plan_ids=plan_ids,
                                booking_refs=booking_refs,
                                attempts=attempts,
                            )

                        except Exception as exc:  # noqa: BLE001
                            kind = "model" if is_model_problem(exc) else classify_error(exc)
                            attempts.append({
                                "provider": provider,
                                "model": model,
                                "key_index": key_index + 1,
                                "outcome": kind,
                                "attempt": attempt_number + 1,
                                "error": type(exc).__name__,
                            })
                            log.warning(
                                "Provider %s key %d model %s failed (%s, attempt %d): %s",
                                provider, key_index + 1, model, kind, attempt_number + 1, exc,
                            )
                            self._h(provider)["last_error"] = (
                                f"{model}, key {key_index + 1}: "
                                f"{type(exc).__name__}: {str(exc)[:220]}"
                            )

                            if kind == "model":
                                model_failed = True
                                break  # try the next configured model with this key
                            if kind == "fatal":
                                self._fail(provider, exc, kind, model)
                                return self._fallback(
                                    user, profile, message, attempts,
                                    self._why("The AI could not complete this request"),
                                )
                            if kind == "retry" and attempt_number < settings.MODEL_MAX_RETRIES:
                                await asyncio.sleep(1.5 * (2 ** attempt_number))
                                continue
                            # For quota/auth/provider errors, move on to the next key.
                            break
                    if model_failed:
                        continue

            # Only mark a provider cooling down after all its configured keys fail.
            provider_attempts = [item for item in attempts if item.get("provider") == provider]
            if provider_attempts and not any(item.get("outcome") == "ok" for item in provider_attempts):
                last = provider_attempts[-1]
                kind = last.get("outcome", "fallback")
                cooldown_kind = kind if kind in COOLDOWN_SECONDS else "fallback"
                health = self._h(provider)
                health["failures"] += 1
                health["last_kind"] = cooldown_kind
                health["cooldown_until"] = time.monotonic() + COOLDOWN_SECONDS[cooldown_kind]

        reason = (
            "All AI keys and providers failed"
            if usable else "AI providers are cooling down after errors"
        )
        return self._fallback(
            user, profile, message, attempts,
            self._why(reason),
        )

    def _fallback(
        self,
        user: User,
        profile: dict | None,
        message: str,
        attempts: list[dict],
        why: str,
    ) -> RouterResult:
        with SessionLocal() as db:
            output = live_assistant.respond(db, user, message, profile)
        plan = output.get("plan")
        source = output.get("source", "local")
        fallback_description = (
            "live Google data and the Goan recipe database."
            if source == "live" else "the Goan recipe database."
        )
        return RouterResult(
            reply=output["text"],
            provider=source,
            degraded=True,
            source=source,
            notice=f"{why.rstrip('. ')}. Answering with {fallback_description}",
            plan_ids=[plan["plan_id"]] if plan else [],
            offline_plan=plan,
            attempts=attempts,
        )


router = ModelRouter()
