"""Tests the REAL Deep Agent wiring (orchestrator, subagents, tools, skills) with a scripted fake model. No API key needed."""
import asyncio
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class ScriptedModel(BaseChatModel):
    script: list[Any]
    idx: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        msg = self.script[min(self.idx, len(self.script) - 1)]
        self.idx += 1
        return ChatResult(generations=[ChatGeneration(message=msg)])


def call(name, args, cid):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": cid, "type": "tool_call"}])


def test_agent_delegates_and_tools_get_user_context(client):
    from backend.agents.factory import build_agent
    from backend.tools.context import run_context

    script = [
        call("get_user_preferences", {}, "c1"),
        call("task", {"description": "Check the visitor's diet profile.", "subagent_type": "diet-sustainability-agent"}, "c2"),
        call("get_user_preferences", {}, "c3"),
        AIMessage(content="Profile checked."),
        AIMessage(content="All good, here is your answer."),
    ]
    agent = build_agent(ScriptedModel(script=script))
    with run_context(user_id=999, profile={"diet": "vegan"}) as ctx:
        result = asyncio.run(agent.ainvoke({"messages": [{"role": "user", "content": "hello"}]},
                                           config={"configurable": {"run_id": ctx.run_id}, "recursion_limit": 40}))
    msgs = result["messages"]
    tool_msgs = [m for m in msgs if isinstance(m, ToolMessage)]
    assert result["messages"][-1].content == "All good, here is your answer."
    assert any("vegan" in str(m.content) for m in tool_msgs), "tool did not receive the session profile via run context"
    assert not any("No active KonkanBite run context" in str(m.content) for m in tool_msgs)


def test_booking_tool_requires_confirmation(client, tourist, venues):
    from backend.database import SessionLocal, User
    from sqlalchemy import select
    from backend.tools import create_booking
    from backend.tools.context import run_context
    from datetime import date, timedelta

    r = client.get("/api/auth/me", headers=tourist).json()
    d = (date.today() + timedelta(days=6)).isoformat()
    with run_context(r["id"]) as ctx:
        cfg = {"configurable": {"run_id": ctx.run_id}}
        args = {"venue_id": venues["calangute-shack"]["id"], "date": d, "time": "20:00", "party_size": 2}
        preview = create_booking.invoke({**args, "user_confirmed": False}, config=cfg)
        assert preview["created"] is False and preview["needs_confirmation"] is True
        first = create_booking.invoke({**args, "user_confirmed": True}, config=cfg)
        assert first["created"] is True and first["booking"]["status"] == "pending"
        again = create_booking.invoke({**args, "user_confirmed": True}, config=cfg)
        assert again["created"] is False and again["booking"]["reference"] == first["booking"]["reference"]
        assert ctx.bookings.count(first["booking"]["reference"]) >= 1


def test_router_falls_back_to_live_assistant_when_provider_errors(client, tourist, monkeypatch):
    """Simulate Gemini and Grok both failing (quota). The user must still get a grounded answer."""
    from backend.config import settings
    from backend.services.model_router import ModelRouter
    from backend.database import SessionLocal, User

    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "fake")
    monkeypatch.setattr(settings, "XAI_API_KEY", "fake")
    monkeypatch.setattr(settings, "MODEL_MAX_RETRIES", 0)
    router = ModelRouter()

    class Boom:
        async def ainvoke(self, *a, **k):
            raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")

    async def fake_agent(provider, model=None):
        return Boom()

    router._agent = fake_agent
    me = client.get("/api/auth/me", headers=tourist).json()
    with SessionLocal() as db:
        user = db.get(User, me["id"])
    res = asyncio.run(router.run(user=user, profile={}, history=[], message="what goes into sol kadhi?"))
    assert res.provider in ("local", "live") and res.degraded and "Sol Kadhi" in res.reply
    assert "offline" not in res.notice.lower() and "RESOURCE_EXHAUSTED" in res.notice  # the real reason is shown
    assert {a["provider"] for a in res.attempts} == {"gemini", "grok"}
    assert router.status()["providers"][0]["cooling_down"] is True


def test_router_uses_second_provider(client, tourist, monkeypatch):
    from backend.config import settings
    from backend.services.model_router import ModelRouter
    from backend.database import SessionLocal, User
    from langchain_core.messages import AIMessage

    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "fake")
    monkeypatch.setattr(settings, "XAI_API_KEY", "fake")
    monkeypatch.setattr(settings, "MODEL_MAX_RETRIES", 0)
    router = ModelRouter()

    class Boom:
        async def ainvoke(self, *a, **k):
            raise RuntimeError("503 Service Unavailable: model overloaded")

    class Good:
        async def ainvoke(self, *a, **k):
            return {"messages": [AIMessage(content=[{"type": "text", "text": "Hello from Grok"}])]}

    async def fake_agent(provider, model=None):
        return Boom() if provider == "gemini" else Good()

    router._agent = fake_agent
    me = client.get("/api/auth/me", headers=tourist).json()
    with SessionLocal() as db:
        user = db.get(User, me["id"])
    res = asyncio.run(router.run(user=user, profile={}, history=[], message="hi"))
    assert res.provider == "grok" and res.reply == "Hello from Grok" and not res.degraded and res.notice


def test_classify_errors():
    from backend.services.model_router import classify_error
    assert classify_error(RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded")) == "quota"
    assert classify_error(RuntimeError("403 API key not valid")) == "fallback"
    assert classify_error(RuntimeError("503 overloaded")) == "retry"
    assert classify_error(RuntimeError("400 invalid argument")) == "fatal"
    assert classify_error(asyncio.TimeoutError()) == "retry"


def test_wrong_model_name_tries_next_model(client, tourist, monkeypatch):
    """A retired or misspelled Gemini model name (HTTP 404) must not take the whole provider down."""
    from backend.config import settings
    from backend.services.model_router import ModelRouter, is_model_problem
    from backend.database import SessionLocal, User
    from langchain_core.messages import AIMessage

    assert is_model_problem(RuntimeError("404 NOT_FOUND: models/gemini-3.8-flash is not found for API version v1beta"))
    assert not is_model_problem(RuntimeError("403 API key not valid"))
    monkeypatch.setattr(settings, "GOOGLE_API_KEY", "fake")
    monkeypatch.setattr(settings, "XAI_API_KEY", "")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setattr(settings, "GEMINI_MODEL_FALLBACKS", ["gemini-flash-latest"])
    monkeypatch.setattr(settings, "MODEL_MAX_RETRIES", 0)
    router = ModelRouter()
    seen = []

    class Missing:
        async def ainvoke(self, *a, **k):
            raise RuntimeError("404 NOT_FOUND: models/gemini-3.8-flash is not found")

    class Good:
        async def ainvoke(self, *a, **k):
            return {"messages": [AIMessage(content="Real AI answer")]}

    async def fake_agent(provider, model):
        seen.append(model)
        return Missing() if model == "gemini-3.8-flash" else Good()

    router._agent = fake_agent
    me = client.get("/api/auth/me", headers=tourist).json()
    with SessionLocal() as db:
        user = db.get(User, me["id"])
    res = asyncio.run(router.run(user=user, profile={}, history=[], message="hi"))
    assert res.reply == "Real AI answer" and res.provider == "gemini" and not res.degraded
    assert seen == ["gemini-3.8-flash", "gemini-flash-latest"]
    assert router.models_for("gemini")[0] == "gemini-flash-latest"  # remembers the working one
