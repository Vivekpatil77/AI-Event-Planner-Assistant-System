"""Venue Research Agent: evaluates venue options using PlacesService + optional LLM reasoning."""

from __future__ import annotations

import json
from typing import Any

from agents.state import EventPlannerState
from services.llm_service import LLMService
from services.places_service import PlacesService


def run_venue_agent(
    state: EventPlannerState,
    llm_service: LLMService,
    places_service: PlacesService,
) -> dict[str, Any]:
    """Research suitable venues based on location, event type, guest count, and venue budget."""
    ev = state["event_input"]
    budget_plan = state.get("budget_plan") or []
    venue_budget = next(
        (float(item.get("estimated_cost", 0)) for item in budget_plan if item.get("category") == "Venue"),
        float(ev.get("total_budget", 50000)) * 0.25,
    )

    search_result = places_service.search_venues(
        location=str(ev.get("location", "")),
        event_category=str(ev.get("category", "Other")),
        guest_count=int(ev.get("guest_count", 50)),
        venue_budget=venue_budget,
        indoor_outdoor=str(ev.get("indoor_outdoor", "Indoor")),
        event_style=str(ev.get("event_style", "Modern")),
        max_results=4,
    )
    venues = list(search_result["items"])
    trace = list(state.get("workflow_trace") or [])
    fallback_reasons = list(state.get("fallback_reasons") or [])
    used_llm = bool(state.get("used_llm", False))

    mode = (
        str(search_result.get("provider_used", "Live Places API"))
        if search_result["is_live_api"]
        else "Sample Reference (Fallback)"
    )

    # Optional LLM enrichment of suitability notes ONLY for the returned items (never inventing venues)
    if llm_service.is_available() and venues:
        system_prompt = (
            "You are the Venue Research Agent in EventPilot. You are given a list of venue options "
            "(either verified Google Places listings or clearly labeled sample venue archetypes). "
            "NEVER invent new business names, addresses, phone numbers, ratings, or guaranteed availability. "
            "Return ONLY valid JSON: {'suitability_notes': [list of concise 1-2 sentence suitability notes "
            "matching the exact order and length of the provided venues]}."
        )
        user_prompt = json.dumps(
            {
                "event": ev,
                "venue_budget_inr": venue_budget,
                "venues": [{"name": v["name"], "venue_type": v.get("venue_type", ""), "location": v["location"]} for v in venues],
            },
            ensure_ascii=False,
        )
        resp = llm_service.generate_json(system_prompt, user_prompt, temperature=0.25)
        if not resp.used_fallback and isinstance(resp.parsed_json, dict):
            notes = resp.parsed_json.get("suitability_notes")
            if isinstance(notes, list) and len(notes) == len(venues):
                for idx, note in enumerate(notes):
                    if str(note).strip():
                        venues[idx]["suitability"] = str(note).strip()
                used_llm = True
                mode = f"{mode} + LLM ({resp.provider})"
        elif resp.error:
            fallback_reasons.append(f"Venue Agent: {resp.error}")

    trace.append(
        {
            "agent": "Venue Research Agent",
            "status": "completed",
            "mode": mode,
            "detail": f"Prepared {len(venues)} venue recommendations. {search_result['status_message']}",
        }
    )

    return {
        "venues": venues,
        "venue_source_status": search_result["status_message"],
        "workflow_trace": trace,
        "used_llm": used_llm,
        "fallback_reasons": fallback_reasons,
    }
