"""Centralized configuration and domain constants for EventPilot.

This module intentionally has zero Streamlit imports so the backend,
AI agents, and services remain completely decoupled from the UI layer.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# Base project directory
BASE_DIR = Path(__file__).resolve().parent

# Load environment variables from .env if present (without overriding explicit OS env vars)
load_dotenv(BASE_DIR / ".env", override=False)

# Application metadata
APP_NAME = "EventPilot"
APP_TAGLINE = "AI-Powered Event Planning Agent"
APP_VERSION = "1.1.0"

# Domain constants
EVENT_CATEGORIES = [
    "Birthday",
    "Wedding",
    "Corporate",
    "Anniversary",
    "College Festival",
    "Conference",
    "Other",
]

EVENT_STYLES = [
    "Budget-friendly",
    "Elegant",
    "Luxury",
    "Traditional",
    "Modern",
]

VENUE_PREFERENCES = [
    "Indoor",
    "Outdoor",
    "Hybrid (Indoor + Outdoor)",
]

BUDGET_CATEGORIES = [
    "Venue",
    "Catering",
    "Decoration",
    "Photography",
    "Entertainment",
    "Transportation",
    "Invitations",
    "Miscellaneous",
]

VENDOR_CATEGORIES = [
    "Catering",
    "Decoration",
    "Photography",
    "Entertainment",
    "Transportation",
]

THEMES = [
    "Light",
    "Dark",
    "Neutral Professional",
]

SUPPORTED_LLM_PROVIDERS = [
    "gemini",
    "groq",
    "openrouter",
    "huggingface",
    "ollama",
    "openai",
    "openai_compatible",
    "fallback",
]

FREE_TIER_LLM_PROVIDERS = {
    "gemini": "Free API tier (Google AI Studio)",
    "groq": "Free API tier (GroqCloud — fast Llama 3.3)",
    "openrouter": "Free `:free` models (OpenRouter)",
    "huggingface": "Free Inference Router tier (Hugging Face)",
    "ollama": "100% Free Local LLM (No API key needed)",
}

SUPPORTED_PLACES_PROVIDERS = [
    "auto",
    "openstreetmap",
    "google",
    "sample",
]

DEFAULT_LLM_MODELS = {
    "gemini": "gemini-2.0-flash",
    "groq": "llama-3.3-70b-versatile",
    "openrouter": "meta-llama/llama-3.3-70b-instruct:free",
    "huggingface": "meta-llama/Llama-3.1-8B-Instruct",
    "ollama": "llama3.1",
    "openai": "gpt-4o-mini",
    "openai_compatible": "llama3.1",
    "fallback": "rule-based-engine",
}

DEFAULT_DURATION_BY_CATEGORY = {
    "Birthday": 4,
    "Wedding": 8,
    "Corporate": 6,
    "Anniversary": 4,
    "College Festival": 8,
    "Conference": 7,
    "Other": 5,
}


def get_db_path() -> Path:
    """Return the resolved SQLite database file path."""
    raw = os.getenv("EVENTPILOT_DB_PATH", "data/eventpilot.db").strip()
    path = Path(raw)
    if not path.is_absolute():
        path = BASE_DIR / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_llm_timeout() -> int:
    """Return HTTP timeout in seconds for external LLM/API requests."""
    raw = os.getenv("LLM_TIMEOUT_SECONDS", "30").strip()
    try:
        value = int(raw)
        return max(5, min(value, 120))
    except ValueError:
        return 30


def get_active_llm_provider(override_provider: str | None = None) -> str:
    """Return the configured LLM provider name."""
    default_env = os.getenv("LLM_PROVIDER", "").strip().lower()
    if not default_env:
        # Auto-pick whichever API key is already configured in environment
        if os.getenv("GEMINI_API_KEY", "").strip():
            default_env = "gemini"
        elif os.getenv("GROQ_API_KEY", "").strip():
            default_env = "groq"
        elif os.getenv("OPENROUTER_API_KEY", "").strip():
            default_env = "openrouter"
        elif os.getenv("HUGGINGFACE_API_KEY", "").strip() or os.getenv("HF_TOKEN", "").strip():
            default_env = "huggingface"
        elif os.getenv("OPENAI_API_KEY", "").strip():
            default_env = "openai"
        else:
            default_env = "gemini"

    provider = (override_provider or default_env).strip().lower()
    if provider not in SUPPORTED_LLM_PROVIDERS:
        return "gemini"
    return provider


def get_active_llm_model(provider: str | None = None, override_model: str | None = None) -> str:
    """Return the model name for the active LLM provider."""
    active_provider = get_active_llm_provider(provider)
    model = (override_model or os.getenv("LLM_MODEL", "")).strip()
    if model:
        return model
    return DEFAULT_LLM_MODELS.get(active_provider, "gemini-2.0-flash")


def get_llm_api_key(provider: str | None = None) -> str:
    """Read the API key for a provider from environment variables.

    Never log or render the returned value in the UI.
    """
    active_provider = get_active_llm_provider(provider)
    if active_provider == "openai":
        return os.getenv("OPENAI_API_KEY", "").strip()
    if active_provider == "gemini":
        return os.getenv("GEMINI_API_KEY", "").strip()
    if active_provider == "groq":
        return os.getenv("GROQ_API_KEY", "").strip()
    if active_provider == "openrouter":
        return os.getenv("OPENROUTER_API_KEY", "").strip()
    if active_provider == "huggingface":
        return (
            os.getenv("HUGGINGFACE_API_KEY", "").strip()
            or os.getenv("HF_TOKEN", "").strip()
        )
    if active_provider == "openai_compatible":
        return os.getenv("OPENAI_API_KEY", "").strip()
    return ""


def get_openai_base_url() -> str:
    """Return optional OpenAI-compatible base URL."""
    return os.getenv("OPENAI_BASE_URL", "").strip().rstrip("/")


def get_ollama_base_url() -> str:
    """Return local Ollama OpenAI-compatible base URL."""
    return os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1").strip().rstrip("/")


def get_google_maps_api_key() -> str:
    """Read Google Maps / Places API key from environment variables."""
    return os.getenv("GOOGLE_MAPS_API_KEY", "").strip()


def get_places_provider(override_provider: str | None = None) -> str:
    """Return active places lookup provider: auto | openstreetmap | google | sample."""
    raw = (override_provider or os.getenv("PLACES_PROVIDER", "auto")).strip().lower()
    if raw not in SUPPORTED_PLACES_PROVIDERS:
        return "auto"
    return raw


def is_weather_api_enabled() -> bool:
    """Return True if the free Open-Meteo weather API is enabled (no key needed)."""
    raw = os.getenv("ENABLE_WEATHER_API", "true").strip().lower()
    return raw not in ("0", "false", "no", "off")


def is_llm_configured(provider: str | None = None) -> bool:
    """Check whether credentials/endpoint are available for the selected LLM provider."""
    active_provider = get_active_llm_provider(provider)
    if active_provider == "fallback":
        return False
    if active_provider == "ollama":
        return bool(get_ollama_base_url())
    if active_provider == "openai_compatible":
        return bool(get_openai_base_url())
    return bool(get_llm_api_key(active_provider))


def is_places_api_configured() -> bool:
    """Check whether Google Maps / Places API credentials are configured."""
    return bool(get_google_maps_api_key())


def get_api_status(
    override_provider: str | None = None,
    override_places_provider: str | None = None,
) -> dict[str, Any]:
    """Return safe, non-secret status metadata for display in Settings or UI badges."""
    provider = get_active_llm_provider(override_provider)
    model = get_active_llm_model(provider)
    llm_ready = is_llm_configured(provider)
    google_places_ready = is_places_api_configured()
    places_provider = get_places_provider(override_places_provider)

    if places_provider == "sample":
        effective_places = "sample"
    elif places_provider == "google":
        effective_places = "google" if google_places_ready else "sample"
    elif places_provider == "openstreetmap":
        effective_places = "openstreetmap"
    else:
        effective_places = "google" if google_places_ready else "openstreetmap"

    return {
        "llm_provider": provider,
        "llm_model": model,
        "llm_configured": llm_ready,
        "openai_key_set": bool(os.getenv("OPENAI_API_KEY", "").strip()),
        "gemini_key_set": bool(os.getenv("GEMINI_API_KEY", "").strip()),
        "groq_key_set": bool(os.getenv("GROQ_API_KEY", "").strip()),
        "openrouter_key_set": bool(os.getenv("OPENROUTER_API_KEY", "").strip()),
        "huggingface_key_set": bool(
            os.getenv("HUGGINGFACE_API_KEY", "").strip()
            or os.getenv("HF_TOKEN", "").strip()
        ),
        "ollama_base_url": get_ollama_base_url(),
        "openai_base_url_set": bool(get_openai_base_url()),
        "google_maps_configured": google_places_ready,
        "places_provider": places_provider,
        "effective_places_provider": effective_places,
        "weather_api_enabled": is_weather_api_enabled(),
        "timeout_seconds": get_llm_timeout(),
        "db_path": str(get_db_path()),
    }
