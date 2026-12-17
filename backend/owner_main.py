"""The restaurant-owner website:  uvicorn backend.owner_main:app --port 8001  (run.py starts both websites)."""
from .main import create_app

app = create_app("owner")
