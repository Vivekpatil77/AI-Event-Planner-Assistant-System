"""Tests for free APIs: OpenStreetMap Places, Open-Meteo Weather, and Free-Tier LLM providers."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from config import get_api_status, is_llm_configured
from services.places_service import PlacesService, _GEOCODE_CACHE
from services.weather_service import WeatherService


class _DummyResponse:
    def __init__(self, status_code: int, payload: Any) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> Any:
        return self._payload


def test_free_llm_providers_config_detection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("HUGGINGFACE_API_KEY", raising=False)
    monkeypatch.delenv("HF_TOKEN", raising=False)

    # Ollama needs no API key (uses default local base URL)
    assert is_llm_configured("ollama") is True

    # OpenRouter and HuggingFace activate when keys are set
    assert is_llm_configured("openrouter") is False
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-or-key")
    assert is_llm_configured("openrouter") is True

    assert is_llm_configured("huggingface") is False
    monkeypatch.setenv("HUGGINGFACE_API_KEY", "test-hf-key")
    assert is_llm_configured("huggingface") is True

    status = get_api_status(override_provider="openrouter", override_places_provider="auto")
    assert status["openrouter_key_set"] is True
    assert status["huggingface_key_set"] is True
    # Without Google Maps key, auto mode defaults to free OpenStreetMap
    assert status["effective_places_provider"] == "openstreetmap"


def test_free_openstreetmap_places_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    _GEOCODE_CACHE.clear()

    def fake_get(url: str, **kwargs: Any) -> _DummyResponse:
        assert "nominatim" in url
        return _DummyResponse(200, [{"lat": "18.5204", "lon": "73.8567", "display_name": "Pune, India"}])

    def fake_post(url: str, **kwargs: Any) -> _DummyResponse:
        assert "overpass" in url
        return _DummyResponse(
            200,
            {
                "elements": [
                    {
                        "type": "way",
                        "id": 123456,
                        "tags": {
                            "name": "Shivaji Nagar Community Hall",
                            "amenity": "community_centre",
                            "addr:street": "JM Road",
                            "addr:city": "Pune",
                            "website": "https://example.org",
                        },
                    }
                ]
            },
        )

    monkeypatch.setattr("services.places_service.requests.get", fake_get)
    monkeypatch.setattr("services.places_service.requests.post", fake_post)

    svc = PlacesService(provider_override="openstreetmap")
    res = svc.search_venues(
        location="Pune",
        event_category="Birthday",
        guest_count=60,
        venue_budget=20000,
        indoor_outdoor="Indoor",
    )
    assert res["is_live_api"] is True
    assert res["provider_used"] == "OpenStreetMap Free API"
    assert len(res["items"]) == 1
    venue = res["items"][0]
    assert venue["name"] == "Shivaji Nagar Community Hall"
    assert venue["is_verified"] is True
    assert venue["source_type"] == "Verified (OpenStreetMap Free API)"
    assert venue["source_url"] == "https://www.openstreetmap.org/way/123456"
    assert venue["rating"] is None  # Never fabricated


def test_free_open_meteo_weather_forecast_and_horizon(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_WEATHER_API", "true")
    ws = WeatherService()

    # >15 days out should honestly report forecast window instead of fabricating weather
    far_date = (date.today() + timedelta(days=30)).isoformat()
    far_res = ws.get_event_weather("Pune", far_date, "Outdoor")
    assert far_res["is_live"] is False
    assert "15 days" in far_res["status_message"]

    # Within 15 days with mocked Open-Meteo response
    near_date = (date.today() + timedelta(days=3)).isoformat()

    def fake_get(url: str, **kwargs: Any) -> _DummyResponse:
        if "geocoding-api" in url:
            return _DummyResponse(
                200,
                {
                    "results": [
                        {
                            "name": "Pune",
                            "admin1": "Maharashtra",
                            "country": "India",
                            "latitude": 18.52,
                            "longitude": 73.85,
                        }
                    ]
                },
            )
        return _DummyResponse(
            200,
            {
                "daily": {
                    "weathercode": [63],
                    "temperature_2m_max": [30.5],
                    "temperature_2m_min": [21.2],
                    "precipitation_probability_max": [75],
                }
            },
        )

    monkeypatch.setattr("services.weather_service.requests.get", fake_get)
    near_res = ws.get_event_weather("Pune", near_date, "Outdoor")
    assert near_res["is_live"] is True
    assert near_res["condition"] == "Moderate rain"
    assert near_res["rain_probability_pct"] == 75
    assert "waterproof canopy" in near_res["advisory"].lower()
