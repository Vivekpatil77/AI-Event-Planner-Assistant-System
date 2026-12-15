"""Free Open-Meteo weather forecast service (100% free, zero API key required).

Provides live event-date weather forecasts for events within the next 15 days
to help Event Manager and Review agents advise on outdoor/hybrid logistics.
Never fabricates weather forecasts when offline or beyond the forecast horizon.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import requests

from config import is_weather_api_enabled
from utils.helpers import parse_iso_date

_WMO_CODE_LABELS: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Light snow",
    73: "Moderate snow",
    75: "Heavy snow",
    80: "Rain showers",
    81: "Moderate rain showers",
    82: "Heavy rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
    99: "Severe thunderstorm with hail",
}


class WeatherService:
    """Queries Open-Meteo's free Geocoding and Forecast APIs without requiring any API key."""

    GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
    FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

    def __init__(self, timeout: int = 8) -> None:
        self.timeout = timeout

    def get_event_weather(
        self,
        location: str,
        event_date_str: str,
        indoor_outdoor: str = "Indoor",
    ) -> dict[str, Any]:
        """Fetch live forecast for the event date if within 15 days, else return honest status."""
        if not is_weather_api_enabled():
            return {
                "is_live": False,
                "source_type": "Weather API Disabled",
                "status_message": "Free Open-Meteo weather lookup is disabled in configuration.",
            }

        target_date = parse_iso_date(event_date_str)
        if target_date is None:
            return {
                "is_live": False,
                "source_type": "Unavailable",
                "status_message": "Invalid event date for weather lookup.",
            }

        days_ahead = (target_date - date.today()).days
        if days_ahead < 0:
            return {
                "is_live": False,
                "source_type": "Open-Meteo Free API",
                "status_message": "Live forecast is only available for today and upcoming dates.",
            }
        if days_ahead > 15:
            return {
                "is_live": False,
                "source_type": "Open-Meteo Free API (No Key Required)",
                "status_message": (
                    f"Live weather forecasts become available within 15 days of your event "
                    f"(currently {days_ahead} days away). Re-check closer to {target_date.isoformat()}."
                ),
            }

        city_query = location.split(",")[0].strip() or location.strip()
        try:
            geo_resp = requests.get(
                self.GEOCODE_URL,
                params={"name": city_query, "count": 1, "language": "en", "format": "json"},
                timeout=self.timeout,
            )
            if geo_resp.status_code != 200:
                return {
                    "is_live": False,
                    "source_type": "Open-Meteo Free API",
                    "status_message": f"Weather geocoding returned HTTP {geo_resp.status_code}.",
                }
            geo_results = (geo_resp.json() or {}).get("results") or []
            if not geo_results:
                return {
                    "is_live": False,
                    "source_type": "Open-Meteo Free API",
                    "status_message": f"Could not resolve coordinates for '{city_query}'.",
                }

            place = geo_results[0]
            lat = place["latitude"]
            lon = place["longitude"]
            resolved_name = ", ".join(
                str(p) for p in [place.get("name"), place.get("admin1"), place.get("country")] if p
            )

            iso_day = target_date.isoformat()
            fc_resp = requests.get(
                self.FORECAST_URL,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "daily": "weathercode,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                    "timezone": "auto",
                    "start_date": iso_day,
                    "end_date": iso_day,
                },
                timeout=self.timeout,
            )
            if fc_resp.status_code != 200:
                return {
                    "is_live": False,
                    "source_type": "Open-Meteo Free API",
                    "status_message": f"Weather forecast API returned HTTP {fc_resp.status_code}.",
                }

            daily = (fc_resp.json() or {}).get("daily") or {}
            codes = daily.get("weathercode") or []
            tmax = daily.get("temperature_2m_max") or []
            tmin = daily.get("temperature_2m_min") or []
            rain = daily.get("precipitation_probability_max") or []

            if not codes:
                return {
                    "is_live": False,
                    "source_type": "Open-Meteo Free API",
                    "status_message": "No daily forecast returned for that date.",
                }

            code = int(codes[0])
            condition = _WMO_CODE_LABELS.get(code, f"Weather code {code}")
            temp_max_c = float(tmax[0]) if tmax else None
            temp_min_c = float(tmin[0]) if tmin else None
            rain_prob = int(rain[0]) if rain and rain[0] is not None else 0

            is_outdoor = "outdoor" in indoor_outdoor.lower()
            if rain_prob >= 45 or code >= 61:
                advisory = (
                    f"High rain risk ({rain_prob}%): arrange a waterproof canopy or indoor backup room."
                    if is_outdoor
                    else f"Rain likely ({rain_prob}%): arrange covered guest drop-off and valet/umbrella assistance."
                )
            elif temp_max_c is not None and temp_max_c >= 36:
                advisory = (
                    f"High daytime heat ({temp_max_c:.0f}°C): add mist coolers, shaded seating, and cold hydration stations."
                    if is_outdoor
                    else f"Warm weather ({temp_max_c:.0f}°C): confirm venue air-conditioning capacity and welcome drinks."
                )
            else:
                advisory = "Forecast looks favorable for event logistics and guest comfort."

            return {
                "is_live": True,
                "source_type": "Live Forecast (Open-Meteo Free API)",
                "resolved_location": resolved_name,
                "event_date": iso_day,
                "condition": condition,
                "temp_max_c": temp_max_c,
                "temp_min_c": temp_min_c,
                "rain_probability_pct": rain_prob,
                "advisory": advisory,
                "source_url": "https://open-meteo.com/",
                "status_message": f"Live forecast retrieved for {resolved_name} via Open-Meteo (free, no key).",
            }
        except requests.Timeout:
            return {
                "is_live": False,
                "source_type": "Open-Meteo Free API",
                "status_message": "Free weather API timed out; continuing without live weather data.",
            }
        except requests.RequestException:
            return {
                "is_live": False,
                "source_type": "Open-Meteo Free API",
                "status_message": "Unable to reach Open-Meteo weather API (offline or network restricted).",
            }
        except Exception as exc:
            return {
                "is_live": False,
                "source_type": "Open-Meteo Free API",
                "status_message": f"Weather lookup unavailable: {exc}",
            }
