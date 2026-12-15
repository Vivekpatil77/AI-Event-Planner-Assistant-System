"""Venue and vendor research service supporting Google Places API and FREE OpenStreetMap API.

Provider Priority (when PLACES_PROVIDER='auto'):
1. Google Places API (New v1) if GOOGLE_MAPS_API_KEY is configured.
2. FREE OpenStreetMap (Nominatim Geocoding + Overpass API) — zero API key required!
3. Clearly labeled Sample Reference archetypes if offline or no listings match.

Reliability rules enforced:
- Never fabricate real business names, phone numbers, addresses, ratings, or vendor prices.
- Clearly distinguish verified API results from clearly labeled sample reference archetypes.
- Always include verifiable source links.
- Never claim date availability unless explicitly verified.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus

import requests

from config import (
    get_google_maps_api_key,
    get_llm_timeout,
    get_places_provider,
    is_places_api_configured,
)
from utils.currency import format_inr

AVAILABILITY_DISCLAIMER = (
    "Availability on your event date and final pricing are not verified automatically "
    "and must be confirmed directly with the venue or vendor."
)

_OSM_HEADERS = {
    "User-Agent": "EventPilot-AI-EventPlanner/1.1 (Student Portfolio Project)",
    "Accept": "application/json",
}

# Simple in-process geocode cache so a single workflow run doesn't re-geocode the same city 6 times
_GEOCODE_CACHE: dict[str, tuple[float, float, str] | None] = {}


def build_google_maps_search_url(query: str) -> str:
    """Build a legitimate Google Maps search link so users can inspect real local listings."""
    return f"https://www.google.com/maps/search/?api=1&query={quote_plus(query.strip())}"


def _format_osm_address(tags: dict[str, Any], fallback_city: str) -> str:
    """Build a clean address strictly from real OSM tags without fabricating anything."""
    parts = [
        tags.get("addr:housenumber"),
        tags.get("addr:street"),
        tags.get("addr:suburb") or tags.get("addr:neighbourhood"),
        tags.get("addr:city") or tags.get("addr:town") or fallback_city,
    ]
    cleaned = [str(p).strip() for p in parts if p and str(p).strip()]
    if cleaned:
        return ", ".join(dict.fromkeys(cleaned))
    return f"{fallback_city} (exact pin on OpenStreetMap)"


class PlacesService:
    """Searches Google Places API or FREE OpenStreetMap API with transparent sample fallback."""

    PLACES_V1_URL = "https://places.googleapis.com/v1/places:searchText"
    NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
    OVERPASS_URL = "https://overpass-api.de/api/interpreter"

    def __init__(
        self,
        timeout: int | None = None,
        provider_override: str | None = None,
    ) -> None:
        self.timeout = timeout if timeout is not None else min(get_llm_timeout(), 12)
        self.provider_override = provider_override

    def is_google_configured(self) -> bool:
        return is_places_api_configured()

    def is_configured(self) -> bool:
        """Backward-compatible helper indicating whether Google Places API key is set."""
        return self.is_google_configured()

    def get_effective_provider(self) -> str:
        """Resolve which provider will be used: google | openstreetmap | sample."""
        pref = get_places_provider(self.provider_override)
        if pref == "sample":
            return "sample"
        if pref == "google":
            return "google" if self.is_google_configured() else "sample"
        if pref == "openstreetmap":
            return "openstreetmap"
        # auto: prefer Google if key is set, else free OpenStreetMap
        return "google" if self.is_google_configured() else "openstreetmap"

    # ------------------------------------------------------------------
    # Provider 1: Google Places API (New v1)
    # ------------------------------------------------------------------
    def _search_google_places(
        self,
        text_query: str,
        max_results: int = 5,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Call Google Places API (New) Text Search endpoint."""
        api_key = get_google_maps_api_key()
        if not api_key:
            return [], "Google Maps API key is not configured."

        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": (
                "places.displayName,places.formattedAddress,places.rating,"
                "places.userRatingCount,places.googleMapsUri,places.websiteUri,"
                "places.primaryTypeDisplayName"
            ),
        }
        payload = {
            "textQuery": text_query,
            "pageSize": max(1, min(max_results, 10)),
        }

        try:
            resp = requests.post(
                self.PLACES_V1_URL,
                headers=headers,
                json=payload,
                timeout=self.timeout,
            )
            if resp.status_code >= 400:
                return [], f"Google Places API returned HTTP {resp.status_code}."

            data = resp.json()
            raw_places = data.get("places") or []
            results: list[dict[str, Any]] = []
            for place in raw_places:
                display_name = (place.get("displayName") or {}).get("text", "").strip()
                if not display_name:
                    continue
                maps_uri = place.get("googleMapsUri") or build_google_maps_search_url(
                    f"{display_name} {place.get('formattedAddress', '')}"
                )
                website_uri = place.get("websiteUri") or ""
                primary_type = (place.get("primaryTypeDisplayName") or {}).get("text", "")
                results.append(
                    {
                        "name": display_name,
                        "address": place.get("formattedAddress") or "Address listed on Google Maps",
                        "rating": place.get("rating"),
                        "rating_count": place.get("userRatingCount"),
                        "place_type": primary_type,
                        "source_url": maps_uri,
                        "website_url": website_uri,
                        "source_type": "Verified (Google Places API)",
                        "is_verified": True,
                        "availability_note": AVAILABILITY_DISCLAIMER,
                    }
                )
            return results, None
        except requests.Timeout:
            return [], "Google Places API request timed out."
        except requests.RequestException:
            return [], "Unable to reach Google Places API (network error)."
        except Exception as exc:
            return [], f"Google Places API parsing error: {exc}"

    # ------------------------------------------------------------------
    # Provider 2: FREE OpenStreetMap (Nominatim + Overpass API — No Key!)
    # ------------------------------------------------------------------
    def _geocode_osm(self, location: str) -> tuple[float, float, str] | None:
        """Resolve city/area name into (lat, lon, display_name) via free Nominatim API."""
        cache_key = location.strip().lower()
        if cache_key in _GEOCODE_CACHE:
            return _GEOCODE_CACHE[cache_key]

        try:
            resp = requests.get(
                self.NOMINATIM_URL,
                params={"q": location, "format": "json", "limit": 1},
                headers=_OSM_HEADERS,
                timeout=min(self.timeout, 8),
            )
            if resp.status_code != 200:
                _GEOCODE_CACHE[cache_key] = None
                return None
            items = resp.json()
            if not items:
                _GEOCODE_CACHE[cache_key] = None
                return None
            first = items[0]
            result = (float(first["lat"]), float(first["lon"]), str(first.get("display_name", location)))
            _GEOCODE_CACHE[cache_key] = result
            return result
        except Exception:
            return None

    def _search_openstreetmap(
        self,
        location: str,
        osm_filters: list[str],
        radius_m: int = 8000,
        max_results: int = 5,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Query free Overpass API around a geocoded location for real named places."""
        coords = self._geocode_osm(location)
        if coords is None:
            return [], f"Free OpenStreetMap could not geocode '{location}' (offline or unrecognized location)."

        lat, lon, _ = coords
        query_clauses = "\n".join(
            f'  nwr[{flt}]["name"](around:{radius_m},{lat:.5f},{lon:.5f});'
            for flt in osm_filters
        )
        overpass_ql = f"[out:json][timeout:8];\n(\n{query_clauses}\n);\nout center {max_results * 3};"

        try:
            resp = requests.post(
                self.OVERPASS_URL,
                data={"data": overpass_ql},
                headers=_OSM_HEADERS,
                timeout=min(self.timeout, 10),
            )
            if resp.status_code >= 400:
                return [], f"OpenStreetMap Overpass API returned HTTP {resp.status_code}."

            elements = (resp.json() or {}).get("elements") or []
            seen_names: set[str] = set()
            results: list[dict[str, Any]] = []

            for el in elements:
                tags = el.get("tags") or {}
                name = str(tags.get("name", "")).strip()
                if not name:
                    continue
                norm_name = name.lower()
                if norm_name in seen_names:
                    continue
                seen_names.add(norm_name)

                el_type = el.get("type", "node")
                el_id = el.get("id")
                osm_url = (
                    f"https://www.openstreetmap.org/{el_type}/{el_id}"
                    if el_id
                    else build_google_maps_search_url(f"{name} {location}")
                )
                website = str(tags.get("website") or tags.get("contact:website") or "").strip()
                place_type = (
                    str(
                        tags.get("amenity")
                        or tags.get("tourism")
                        or tags.get("leisure")
                        or tags.get("shop")
                        or tags.get("craft")
                        or "Event Place"
                    )
                    .replace("_", " ")
                    .title()
                )

                results.append(
                    {
                        "name": name,
                        "address": _format_osm_address(tags, location),
                        "rating": None,  # OSM does not provide ratings; never fabricate
                        "rating_count": None,
                        "place_type": place_type,
                        "source_url": osm_url,
                        "website_url": website,
                        "source_type": "Verified (OpenStreetMap Free API)",
                        "is_verified": True,
                        "availability_note": AVAILABILITY_DISCLAIMER,
                    }
                )
                if len(results) >= max_results:
                    break

            if not results:
                return [], f"No matching OpenStreetMap listings found near {location}."
            return results, None
        except requests.Timeout:
            return [], "Free OpenStreetMap Overpass API timed out."
        except requests.RequestException:
            return [], "Unable to reach free OpenStreetMap API (offline or network restricted)."
        except Exception as exc:
            return [], f"OpenStreetMap lookup error: {exc}"

    # ------------------------------------------------------------------
    # Public Research Methods
    # ------------------------------------------------------------------
    def search_venues(
        self,
        location: str,
        event_category: str,
        guest_count: int,
        venue_budget: float,
        indoor_outdoor: str = "Indoor",
        event_style: str = "Modern",
        max_results: int = 4,
    ) -> dict[str, Any]:
        """Search suitable venues via Google Places, FREE OpenStreetMap, or sample archetypes."""
        loc = location.strip() or "your city"
        env_keyword = (
            "lawn garden outdoor venue"
            if "outdoor" in indoor_outdoor.lower() and "hybrid" not in indoor_outdoor.lower()
            else "banquet hall event venue"
        )
        query = f"{event_category} {env_keyword} in {loc}"
        provider = self.get_effective_provider()
        fallback_reason = ""

        if provider == "google":
            live_places, error = self._search_google_places(query, max_results=max_results)
            if live_places:
                return self._format_live_venues(
                    live_places, loc, event_category, guest_count, venue_budget, indoor_outdoor, query, "Google Places API"
                )
            fallback_reason = error or "No matching venues returned by Google Places API."

        if provider in ("openstreetmap", "google") and provider != "sample":
            # Free OpenStreetMap query (works without any API key!)
            if "outdoor" in indoor_outdoor.lower() and "hybrid" not in indoor_outdoor.lower():
                osm_filters = [
                    '"amenity"="events_venue"',
                    '"leisure"="garden"',
                    '"tourism"="resort"',
                    '"amenity"="community_centre"',
                ]
            elif event_category in ("Conference", "College Festival"):
                osm_filters = [
                    '"amenity"="conference_centre"',
                    '"amenity"="events_venue"',
                    '"amenity"="theatre"',
                    '"amenity"="community_centre"',
                    '"tourism"="hotel"',
                ]
            else:
                osm_filters = [
                    '"amenity"="events_venue"',
                    '"amenity"="community_centre"',
                    '"amenity"="conference_centre"',
                    '"tourism"="hotel"',
                ]

            osm_places, osm_error = self._search_openstreetmap(
                loc, osm_filters, radius_m=10000, max_results=max_results
            )
            if osm_places:
                return self._format_live_venues(
                    osm_places, loc, event_category, guest_count, venue_budget, indoor_outdoor, query, "OpenStreetMap Free API"
                )
            fallback_reason = osm_error or fallback_reason or "OpenStreetMap returned no local venue matches."

        if not fallback_reason:
            fallback_reason = (
                "Sample Reference Mode selected. Showing clearly labeled venue archetypes "
                "with direct Google Maps search links."
            )

        sample_venues = self._build_sample_venues(
            location=loc,
            event_category=event_category,
            guest_count=guest_count,
            venue_budget=venue_budget,
            indoor_outdoor=indoor_outdoor,
            event_style=event_style,
        )
        return {
            "items": sample_venues,
            "is_live_api": False,
            "provider_used": "sample",
            "status_message": f"{fallback_reason} Showing clearly labeled sample venue archetypes.",
            "search_query": query,
        }

    def _format_live_venues(
        self,
        live_places: list[dict[str, Any]],
        loc: str,
        event_category: str,
        guest_count: int,
        venue_budget: float,
        indoor_outdoor: str,
        query: str,
        provider_label: str,
    ) -> dict[str, Any]:
        enriched = []
        for p in live_places:
            enriched.append(
                {
                    "name": p["name"],
                    "location": p["address"],
                    "venue_type": p["place_type"] or f"{indoor_outdoor} Venue",
                    "capacity_guidance": f"Verify capacity for ~{guest_count} guests",
                    "estimated_budget_fit": (
                        f"Target venue allocation: {format_inr(venue_budget)} "
                        "(AI estimate — request official quote)"
                    ),
                    "rating": p["rating"],
                    "rating_count": p["rating_count"],
                    "suitability": (
                        f"Listed in {loc} via {provider_label}; confirm {indoor_outdoor.lower()} setup "
                        f"and {guest_count}-guest capacity for your {event_category.lower()}."
                    ),
                    "source_url": p["source_url"],
                    "website_url": p["website_url"],
                    "source_type": p["source_type"],
                    "is_verified": True,
                    "availability_note": AVAILABILITY_DISCLAIMER,
                }
            )
        return {
            "items": enriched,
            "is_live_api": True,
            "provider_used": provider_label,
            "status_message": f"Showing {len(enriched)} verified listings from {provider_label}.",
            "search_query": query,
        }

    def search_vendors(
        self,
        location: str,
        event_category: str,
        vendor_category: str,
        guest_count: int,
        category_budget: float,
        event_style: str = "Modern",
        max_results: int = 3,
    ) -> dict[str, Any]:
        """Search vendors via Google Places, FREE OpenStreetMap, or sample archetypes."""
        loc = location.strip() or "your city"
        query_map = {
            "Catering": f"event caterers in {loc}",
            "Decoration": f"event decorators in {loc}",
            "Photography": f"{event_category} event photographers in {loc}",
            "Entertainment": f"event DJ live band entertainment in {loc}",
            "Transportation": f"event bus tempo traveller rental in {loc}",
        }
        query = query_map.get(vendor_category, f"{vendor_category} services for events in {loc}")
        provider = self.get_effective_provider()
        fallback_reason = ""

        if provider == "google":
            live_places, error = self._search_google_places(query, max_results=max_results)
            if live_places:
                return self._format_live_vendors(
                    live_places, loc, event_category, vendor_category, guest_count, category_budget, event_style, query, "Google Places API"
                )
            fallback_reason = error or f"No matching {vendor_category} listings found via Google Places."

        if provider in ("openstreetmap", "google") and provider != "sample":
            osm_vendor_filters: dict[str, list[str]] = {
                "Catering": ['"craft"="caterer"', '"amenity"="restaurant"'],
                "Decoration": ['"shop"="florist"', '"shop"="party"'],
                "Photography": ['"craft"="photographer"', '"shop"="photo"'],
                "Entertainment": ['"amenity"="music_venue"', '"amenity"="nightclub"', '"shop"="musical_instrument"'],
                "Transportation": ['"amenity"="car_rental"', '"office"="travel_agent"'],
            }
            filters = osm_vendor_filters.get(vendor_category, ['"amenity"="events_venue"'])
            osm_places, osm_error = self._search_openstreetmap(
                loc, filters, radius_m=8000, max_results=max_results
            )
            if osm_places:
                return self._format_live_vendors(
                    osm_places, loc, event_category, vendor_category, guest_count, category_budget, event_style, query, "OpenStreetMap Free API"
                )
            fallback_reason = osm_error or fallback_reason or f"No {vendor_category} tags found on OpenStreetMap near {loc}."

        if not fallback_reason:
            fallback_reason = (
                "Sample Reference Mode selected. Showing clearly labeled vendor archetypes "
                "with direct Google Maps search links."
            )

        sample_vendors = self._build_sample_vendors(
            location=loc,
            event_category=event_category,
            vendor_category=vendor_category,
            guest_count=guest_count,
            category_budget=category_budget,
            event_style=event_style,
        )
        return {
            "items": sample_vendors,
            "is_live_api": False,
            "provider_used": "sample",
            "status_message": f"{fallback_reason} Showing clearly labeled sample vendor archetypes.",
            "search_query": query,
        }

    def _format_live_vendors(
        self,
        live_places: list[dict[str, Any]],
        loc: str,
        event_category: str,
        vendor_category: str,
        guest_count: int,
        category_budget: float,
        event_style: str,
        query: str,
        provider_label: str,
    ) -> dict[str, Any]:
        enriched = []
        for p in live_places:
            enriched.append(
                {
                    "category": vendor_category,
                    "name": p["name"],
                    "location": p["address"],
                    "estimated_budget_fit": (
                        f"Planned {vendor_category.lower()} budget: {format_inr(category_budget)} "
                        "(AI estimate — confirm actual quote)"
                    ),
                    "rating": p["rating"],
                    "rating_count": p["rating_count"],
                    "suitability": (
                        f"Verified local {vendor_category.lower()} listing near {loc} ({provider_label}) "
                        f"suitable to evaluate for a {event_style.lower()} {event_category.lower()} "
                        f"of {guest_count} guests."
                    ),
                    "source_url": p["source_url"],
                    "website_url": p["website_url"],
                    "source_type": p["source_type"],
                    "is_verified": True,
                    "availability_note": AVAILABILITY_DISCLAIMER,
                }
            )
        return {
            "items": enriched,
            "is_live_api": True,
            "provider_used": provider_label,
            "status_message": f"Showing {len(enriched)} verified {vendor_category} listings from {provider_label}.",
            "search_query": query,
        }

    # ------------------------------------------------------------------
    # Transparent Sample Reference Archetypes (when APIs unavailable)
    # ------------------------------------------------------------------
    def _build_sample_venues(
        self,
        location: str,
        event_category: str,
        guest_count: int,
        venue_budget: float,
        indoor_outdoor: str,
        event_style: str,
    ) -> list[dict[str, Any]]:
        """Generate honest, non-fabricated venue type recommendations with real Maps search links."""
        capacity_tier = (
            "Intimate (up to 60 guests)"
            if guest_count <= 60
            else "Mid-Size (60–200 guests)"
            if guest_count <= 200
            else "Large Capacity (200+ guests)"
        )

        archetypes: list[tuple[str, str, str, str]] = []
        if "outdoor" in indoor_outdoor.lower():
            archetypes.append(
                (
                    f"Sample Option 1: Open-Air Garden Lawn ({capacity_tier})",
                    "Outdoor Lawn / Garden",
                    f"garden lawn event venue in {location}",
                    f"Well suited for an outdoor {event_style.lower()} {event_category.lower()} with flexible stage and seating layout. Keep a waterproof canopy backup.",
                )
            )
            archetypes.append(
                (
                    f"Sample Option 2: Boutique Resort Courtyard ({capacity_tier})",
                    "Resort / Courtyard Venue",
                    f"resort party lawn venue in {location}",
                    f"Offers scenic evening lighting and built-in hospitality support for {guest_count} guests.",
                )
            )
        else:
            archetypes.append(
                (
                    f"Sample Option 1: Air-Conditioned Banquet Hall ({capacity_tier})",
                    "Indoor Banquet Hall",
                    f"banquet hall for {event_category} in {location}",
                    f"Weather-proof indoor setting ideal for a {event_style.lower()} {event_category.lower()} with built-in audio/lighting options.",
                )
            )
            archetypes.append(
                (
                    f"Sample Option 2: Hotel Conference / Party Hall ({capacity_tier})",
                    "Hotel Event Space",
                    f"hotel banquet hall in {location}",
                    f"Bundled venue + in-house catering packages often help keep {guest_count}-guest logistics streamlined.",
                )
            )

        if event_category in ("College Festival", "Conference"):
            archetypes.append(
                (
                    f"Sample Option 3: Auditorium / Convention Center ({capacity_tier})",
                    "Auditorium / Convention Center",
                    f"auditorium convention center in {location}",
                    f"Provides tiered seating, AV acoustics, and registration lobby space for {guest_count} attendees.",
                )
            )
        elif event_style == "Budget-friendly" or venue_budget < 25000:
            archetypes.append(
                (
                    f"Sample Option 3: Community Hall / Rooftop Cafe ({capacity_tier})",
                    "Community Hall / Private Lounge",
                    f"party hall cafe venue in {location}",
                    "Cost-effective space with minimal decor overhead while staying within a tight venue budget.",
                )
            )
        else:
            archetypes.append(
                (
                    f"Sample Option 3: Hybrid Banquet + Terrace Venue ({capacity_tier})",
                    "Hybrid Indoor-Outdoor Venue",
                    f"banquet hall with lawn terrace in {location}",
                    "Combines an indoor dining/main area with an outdoor photo and welcome zone.",
                )
            )

        results: list[dict[str, Any]] = []
        for title, vtype, search_q, reason in archetypes:
            results.append(
                {
                    "name": title,
                    "location": f"{location} (Sample reference — search live listings via link)",
                    "venue_type": vtype,
                    "capacity_guidance": f"Recommended for ~{guest_count} guests",
                    "estimated_budget_fit": (
                        f"Estimated target allocation: {format_inr(venue_budget)} (AI estimate)"
                    ),
                    "rating": None,
                    "rating_count": None,
                    "suitability": reason,
                    "source_url": build_google_maps_search_url(search_q),
                    "website_url": "",
                    "source_type": "Sample Reference (Offline / Fallback)",
                    "is_verified": False,
                    "availability_note": AVAILABILITY_DISCLAIMER,
                }
            )
        return results

    def _build_sample_vendors(
        self,
        location: str,
        event_category: str,
        vendor_category: str,
        guest_count: int,
        category_budget: float,
        event_style: str,
    ) -> list[dict[str, Any]]:
        """Generate honest sample vendor archetypes with clickable Google Maps search links."""
        per_guest = category_budget / max(guest_count, 1)
        templates: dict[str, list[tuple[str, str, str]]] = {
            "Catering": [
                (
                    f"Sample Caterer Option 1: Multi-Cuisine Buffet Caterer ({event_style})",
                    f"buffet event caterers in {location}",
                    f"Ideal for {guest_count} guests at an estimated ~{format_inr(per_guest)}/guest; offers customizable veg/non-veg counters.",
                ),
                (
                    "Sample Caterer Option 2: Live Chaat & Regional Specialty Caterer",
                    f"veg party caterers in {location}",
                    f"Adds interactive food stations well-suited to {event_category.lower()} celebrations while controlling per-plate waste.",
                ),
            ],
            "Decoration": [
                (
                    f"Sample Decorator Option 1: {event_style} Theme & Stage Decor Specialist",
                    f"event decorators in {location}",
                    f"Covers entrance arch, backdrop, table centerpieces, and ambient lighting tailored to a {event_style.lower()} {event_category.lower()}.",
                ),
                (
                    "Sample Decorator Option 2: Floral & Balloon Minimalist Stylist",
                    f"balloon floral party decorators in {location}",
                    "High visual impact per rupee using focused photo-booth zones instead of full-venue draping.",
                ),
            ],
            "Photography": [
                (
                    "Sample Photographer Option 1: Candid Photo + Highlight Reel Team",
                    f"{event_category} event photographers in {location}",
                    f"Captures key milestones and candid guest moments for {guest_count} guests with quick digital delivery.",
                ),
                (
                    "Sample Photographer Option 2: Single-Shooter Event Coverage Package",
                    f"budget event photographer in {location}",
                    "Streamlined 4–6 hour coverage suitable when optimizing photography spend without losing core memories.",
                ),
            ],
            "Entertainment": [
                (
                    "Sample Entertainment Option 1: Event DJ & Sound System Package",
                    f"event DJ sound system in {location}",
                    f"Provides curated playlists, wireless mics for announcements, and dance-floor lighting for {guest_count} guests.",
                ),
                (
                    "Sample Entertainment Option 2: Emcee / Live Acoustic Host",
                    f"event anchor emcee live music in {location}",
                    f"Keeps guest energy high with interactive games, transitions, and crowd engagement for a {event_category.lower()}.",
                ),
            ],
            "Transportation": [
                (
                    "Sample Transport Option 1: Tempo Traveller / Shuttle Fleet",
                    f"tempo traveller mini bus rental in {location}",
                    f"Convenient group shuttle for outstation guests or vendor equipment logistics in {location}.",
                ),
            ],
        }

        chosen = templates.get(
            vendor_category,
            [
                (
                    f"Sample {vendor_category} Specialist",
                    f"{vendor_category} services in {location}",
                    f"Recommended service profile for a {event_style.lower()} {event_category.lower()} in {location}.",
                )
            ],
        )

        results: list[dict[str, Any]] = []
        for title, search_q, reason in chosen:
            results.append(
                {
                    "category": vendor_category,
                    "name": title,
                    "location": f"{location} (Sample reference — search live listings via link)",
                    "estimated_budget_fit": (
                        f"Planned allocation: {format_inr(category_budget)} (AI estimate)"
                    ),
                    "rating": None,
                    "rating_count": None,
                    "suitability": reason,
                    "source_url": build_google_maps_search_url(search_q),
                    "website_url": "",
                    "source_type": "Sample Reference (Offline / Fallback)",
                    "is_verified": False,
                    "availability_note": AVAILABILITY_DISCLAIMER,
                }
            )
        return results
