"""Central configuration for KonkanBite. All values come from environment variables (.env)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
if not os.getenv("KB_SKIP_DOTENV"):  # tests set this so a real .env (with real keys) is never used
    load_dotenv(BASE_DIR / ".env", override=True)


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _list(name: str, default: str = "") -> list[str]:
    return [p.strip() for p in os.getenv(name, default).split(",") if p.strip()]


class Settings:
    APP_NAME = "KonkanBite"
    BASE_DIR = BASE_DIR
    DATA_DIR = BASE_DIR / "data"
    PROMPTS_DIR = BASE_DIR / "prompts"
    FRONTEND_DIR = BASE_DIR / "frontend"          # tourist website
    OWNER_FRONTEND_DIR = BASE_DIR / "owner"       # restaurant-owner website
    WORKSPACE_DIR = BASE_DIR / "backend" / "agent_workspace"

    # Two websites share one backend and one database.
    TOURIST_PORT = int(os.getenv("TOURIST_PORT", "8000"))
    OWNER_PORT = int(os.getenv("OWNER_PORT", "8001"))
    HOST = os.getenv("HOST", "127.0.0.1")
    OWNER_SITE_URL = os.getenv("OWNER_SITE_URL", f"http://127.0.0.1:{os.getenv('OWNER_PORT', '8001')}")
    TOURIST_SITE_URL = os.getenv("TOURIST_SITE_URL", f"http://127.0.0.1:{os.getenv('TOURIST_PORT', '8000')}")

    DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'konkanbite.db').as_posix()}")
    SECRET_KEY = os.getenv("SECRET_KEY", "change-me-in-.env-before-any-real-use")
    TOKEN_HOURS = int(os.getenv("TOKEN_HOURS", "72"))

   
    # AI providers: Gemini primary, Groq fallback.
    # Multiple API keys are read from comma-separated values in .env.
    
    # AI providers: Gemini primary, Groq fallback.
    # Multiple API keys are read from comma-separated values in .env.
    GOOGLE_API_KEYS = _list("GOOGLE_API_KEYS")
    GROQ_API_KEYS = _list("GROQ_API_KEYS")

    # Backward compatibility with the old single Gemini key.
    GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()
    if not GOOGLE_API_KEYS and GOOGLE_API_KEY:
        GOOGLE_API_KEYS = [GOOGLE_API_KEY]

    # Backward compatibility with a single Groq key.
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
    if not GROQ_API_KEYS and GROQ_API_KEY:
        GROQ_API_KEYS = [GROQ_API_KEY]


    # Keep the old xAI setting separate; xAI and Groq are different providers.
    XAI_API_KEY = os.getenv("XAI_API_KEY", "").strip()

    # Gemini model settings
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip()
    GEMINI_MODEL_FALLBACKS = _list(
        "GEMINI_MODEL_FALLBACKS",
        "gemini-3.5-flash,gemini-3.1-flash-lite,gemini-3-flash-preview"
    )

    # Groq model settings
    GROQ_MODEL = os.getenv(
        "GROQ_MODEL", "llama-3.3-70b-versatile"
    ).strip()

    # Existing xAI model settings retained for compatibility
    XAI_MODEL = os.getenv("XAI_MODEL", "grok-4").strip()
    XAI_MODEL_FALLBACKS = _list(
        "XAI_MODEL_FALLBACKS", "grok-4-fast,grok-3"
    )

    PROVIDER_ORDER = _list("PROVIDER_ORDER", "gemini,groq")

    MODEL_TIMEOUT_SECONDS = int(os.getenv("MODEL_TIMEOUT_SECONDS", "90"))
    MODEL_MAX_RETRIES = int(os.getenv("MODEL_MAX_RETRIES", "2"))
    AGENT_RECURSION_LIMIT = int(os.getenv("AGENT_RECURSION_LIMIT", "60"))
    USE_MCP = _bool("USE_MCP", False)


    # Real Goan data (Google results through serper.dev)
    SERPER_API_KEY = os.getenv("SERPER_API_KEY", "").strip()
    SERPER_TIMEOUT_SECONDS = int(os.getenv("SERPER_TIMEOUT_SECONDS", "15"))
    SERPER_CACHE_SECONDS = int(os.getenv("SERPER_CACHE_SECONDS", "900"))

    # Email. SMTP_HOST empty => messages are recorded but not delivered (status "logged_only").
    SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").replace(" ", "")  # Gmail app passwords are shown with spaces
    SMTP_USE_TLS = _bool("SMTP_USE_TLS", True)     # STARTTLS (port 587)
    SMTP_USE_SSL = _bool("SMTP_USE_SSL", False)    # implicit SSL (port 465)
    SMTP_TIMEOUT_SECONDS = int(os.getenv("SMTP_TIMEOUT_SECONDS", "25"))
    EMAIL_FROM = os.getenv("EMAIL_FROM", "").strip()

    CHAT_RATE_LIMIT_PER_MINUTE = int(os.getenv("CHAT_RATE_LIMIT_PER_MINUTE", "12"))

    @property
    def email_sender(self) -> str:
        """Gmail and most providers only accept their own address as sender, so fall back to SMTP_USER."""
        if self.EMAIL_FROM:
            return self.EMAIL_FROM
        return f"KonkanBite <{self.SMTP_USER}>" if self.SMTP_USER else "KonkanBite <no-reply@localhost>"


settings = Settings()
