"""Vendor Planning Agent: recommends catering, decoration, photography, entertainment, and transport."""

from __future__ import annotations

import json
from typing import Any

from agents.state import EventPlannerState
from services.llm_service import LLMService
from services.places_service import PlacesService


def run_vendor_agent(
    state: EventPlannerState,
    llm_service: LLMService,
    places_service: PlacesService,
) -> dict[str, Any]:
    """Recommend vendors across core event service categories with transparent sourcing."""
    ev = state["event_input"]
    budget_plan = state.get("budget_plan") or []
    budget_by_cat = {
        str(item.get("category")): float(item.get("estimated_cost", 0) or 0)
        for item in budget_plan
    }

    target_categories = ["Catering", "Decoration", "Photography", "Entertainment"]
    if int(ev.get("guest_count", 0)) >= 60 or ev.get("category") in ("Wedding", "Corporate", "Conference"):
        target_categories.append("Transportation")

    all_vendors: list[dict[str, Any]] = []
    any_live = False
    live_provider_label = ""
    status_messages: list[str] = []

    for vcat in target_categories:
        cat_budget = budget_by_cat.get(vcat, float(ev.get("total_budget", 50000)) * 0.12)
        res = places_service.search_vendors(
            location=str(ev.get("location", "")),
            event_category=str(ev.get("category", "Other")),
            vendor_category=vcat,
            guest_count=int(ev.get("guest_count", 50)),
            category_budget=cat_budget,
            event_style=str(ev.get("event_style", "Modern")),
            max_results=2,
        )
        if res["is_live_api"]:
            any_live = True
            live_provider_label = str(res.get("provider_used", "Live Places API"))
        if res["status_message"] not in status_messages:
            status_messages.append(res["status_message"])
        # Keep top 1-2 per category so the main plan stays crisp and readable
        all_vendors.extend(res["items"][:2])

    trace = list(state.get("workflow_trace") or [])
    fallback_reasons = list(state.get("fallback_reasons") or [])
    used_llm = bool(state.get("used_llm", False))
    mode = live_provider_label if any_live else "Sample Reference (Fallback)"

    if llm_service.is_available() and all_vendors:
        system_prompt = (
            "You are the Vendor Planning Agent in EventPilot. For each vendor entry provided, "
            "write a concise 1-2 sentence explanation of why that service category/option fits "
            "the event's guest count, style, and budget. NEVER fabricate business names, prices, "
            "phone numbers, or claim date availability. "
            "Return ONLY valid JSON: {'suitability_notes': [list matching exact length/order of vendors]}."
        )
        user_prompt = json.dumps(
            {
                "event": ev,
                "vendors": [
                    {
                        "category": v["category"],
                        "name": v["name"],
                        "estimated_budget_fit": v.get("estimated_budget_fit", ""),
                    }
                    for v in all_vendors
                ],
            },
            ensure_ascii=False,
        )
        resp = llm_service.generate_json(system_prompt, user_prompt, temperature=0.25)
        if not resp.used_fallback and isinstance(resp.parsed_json, dict):
            notes = resp.parsed_json.get("suitability_notes")
            if isinstance(notes, list) and len(notes) == len(all_vendors):
                for idx, note in enumerate(notes):
                    if str(note).strip():
                        all_vendors[idx]["suitability"] = str(note).strip()
                used_llm = True
                mode = f"{mode} + LLM ({resp.provider})"
        elif resp.error:
            fallback_reasons.append(f"Vendor Agent: {resp.error}")

    combined_status = status_messages[0] if status_messages else "Vendor planning complete."
    trace.append(
        {
            "agent": "Vendor Planning Agent",
            "status": "completed",
            "mode": mode,
            "detail": f"Curated {len(all_vendors)} vendor recommendations across {len(target_categories)} categories.",
        }
    )

    return {
        "vendors": all_vendors,
        "vendor_source_status": combined_status,
        "workflow_trace": trace,
        "used_llm": used_llm,
        "fallback_reasons": fallback_reasons,
    }
