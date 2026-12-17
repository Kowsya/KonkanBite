"""Optional: load the Goan food tools from the custom MCP server (set USE_MCP=true).

The MCP server (backend/mcp_server/server.py) exposes the dataset tools over stdio. If it cannot be started,
the app logs a warning and keeps using the equivalent local tools, so it never blocks the app."""
from __future__ import annotations

import logging
import sys

from ..config import settings

log = logging.getLogger("konkanbite.mcp")


async def load_mcp_tools() -> list:
    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient

        client = MultiServerMCPClient({
            "konkanbite-food": {
                "command": sys.executable,
                "args": ["-m", "backend.mcp_server.server"],
                "transport": "stdio",
                "cwd": str(settings.BASE_DIR),
            }
        })
        tools = await client.get_tools()
        log.info("Loaded %d tools from the KonkanBite MCP server", len(tools))
        return tools
    except Exception as exc:  # MCP is an enhancement, never a hard dependency
        log.warning("MCP tools unavailable (%s). Using local tools instead.", exc)
        return []
