"""Start both KonkanBite websites:  python run.py

  Tourist website  http://127.0.0.1:8000
  Owner website    http://127.0.0.1:8001
They share one database, so a booking made by a tourist shows up for the owner immediately.
"""
import asyncio

import uvicorn

from backend.config import settings


async def main() -> None:
    servers = [
        uvicorn.Server(uvicorn.Config("backend.main:app", host=settings.HOST, port=settings.TOURIST_PORT, log_level="info")),
        uvicorn.Server(uvicorn.Config("backend.owner_main:app", host=settings.HOST, port=settings.OWNER_PORT, log_level="info")),
    ]
    for s in servers:  # let Ctrl+C stop both cleanly
        s.install_signal_handlers = lambda: None
    print(f"\n  Tourist website: http://{settings.HOST}:{settings.TOURIST_PORT}\n  Owner website:   http://{settings.HOST}:{settings.OWNER_PORT}\n")
    await asyncio.gather(*(s.serve() for s in servers))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
