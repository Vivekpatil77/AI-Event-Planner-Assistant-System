"""Event Manager Agent: analyzes requirements and coordinates planning strategy."""

from __future__ import annotations

import json
from typing import Any

from agents.state import EventPlannerState
from services.llm_service import LLMService
from services.weather_service import WeatherService
from utils.currency import format_inr
from utils.helpers import days_until_event, format_display_date

# Indicative per-guest INR benchmarks used only for budget-tightness diagnostics
_BENCHMARK_PER_GUEST_INR = {
    "Birthday": 900,
    "Wedding": 2200,
    "Corporate": 1500,
    "Anniversary": 1100,
    "College Festival": 450,
    "Conference": 1400,
    "Other": 1000,
}


def _classify_scale(guest_count: int) -> str:
    if guest_count <= 40:
        return "Intimate Gathering"
    if guest_count <= 120:
        return "Mid-Size Event"
    if guest_count <= 350:
        return "Large Event"
    return "Major / High-Capacity Event"


def _classify_budget_tier(category: str, per_guest: float) -> str:
    baseline = _BENCHMARK_PER_GUEST_INR.get(category, 1000)
    if per_guest < baseline * 0.65:
        return "Tight (Cost-Sensitive)"
    if per_guest <= baseline * 1.45:
        return "Balanced"
    return "Comfortable / Premium"


def run_event_manager_agent(
    state: EventPlannerState,
    llm_service: LLMService,
) -> dict[str, Any]:
    """Understand event requirements, classify scale & budget tier, and set priorities."""
    ev = state["event_input"]
    name = str(ev.get("name", "Untitled Event"))
    category = str(ev.get("category", "Other"))
    location = str(ev.get("location", ""))
    event_date = str(ev.get("event_date", ""))
    guests = max(1, int(ev.get("guest_count", 1)))
    budget = max(1.0, float(ev.get("total_budget", 1000)))
    style = str(ev.get("event_style", "Modern"))
    indoor_outdoor = str(ev.get("indoor_outdoor", "Indoor"))
    duration_hours = int(ev.get("duration_hours", 5))
    requirements = str(ev.get("requirements", "")).strip()

    per_guest_budget = round(budget / guests, 2)
    scale_tier = _classify_scale(guests)
    budget_tier = _classify_budget_tier(category, per_guest_budget)
    days_left = days_until_event(event_date)
    weather_info = WeatherService().get_event_weather(location, event_date, indoor_outdoor)

    trace = list(state.get("workflow_trace") or [])
    fallback_reasons = list(state.get("fallback_reasons") or [])
    used_llm = bool(state.get("used_llm", False))

    brief: dict[str, Any] = {
        "event_name": name,
        "category": category,
        "location": location,
        "event_date_display": format_display_date(event_date),
        "days_until_event": days_left,
        "guest_count": guests,
        "total_budget": budget,
        "per_guest_budget": per_guest_budget,
        "scale_tier": scale_tier,
        "budget_tier": budget_tier,
        "style": style,
        "indoor_outdoor": indoor_outdoor,
        "duration_hours": duration_hours,
        "weather": weather_info,
        "executive_summary": "",
        "priorities": [],
        "risk_factors": [],
    }

    mode = "Rule-Based Fallback"
    if llm_service.is_available():
        system_prompt = (
            "You are the Event Manager Agent in EventPilot. Analyze the event details "
            "and return ONLY valid JSON with keys: "
            "'executive_summary' (2-3 crisp sentences), "
            "'priorities' (list of 4 concise action priorities), "
            "'risk_factors' (list of 2-3 practical logistical risks). "
            "Use Indian Rupees (₹) when referencing currency. Never fabricate vendor names."
        )
        user_prompt = json.dumps(
            {
                "event": ev,
                "computed_metrics": {
                    "per_guest_budget_inr": per_guest_budget,
                    "scale_tier": scale_tier,
                    "budget_tier": budget_tier,
                    "days_until_event": days_left,
                },
            },
            ensure_ascii=False,
        )
        resp = llm_service.generate_json(system_prompt, user_prompt, temperature=0.3)
        if not resp.used_fallback and isinstance(resp.parsed_json, dict):
            data = resp.parsed_json
            if data.get("executive_summary"):
                brief["executive_summary"] = str(data["executive_summary"]).strip()
                brief["priorities"] = [
                    str(p).strip() for p in (data.get("priorities") or []) if str(p).strip()
                ][:5]
                brief["risk_factors"] = [
                    str(r).strip() for r in (data.get("risk_factors") or []) if str(r).strip()
                ][:4]
                used_llm = True
                mode = f"LLM ({resp.provider}/{resp.model})"
        elif resp.error:
            fallback_reasons.append(f"Event Manager: {resp.error}")

    if not brief["executive_summary"]:
        req_clause = f" Special focus areas: {requirements}." if requirements else ""
        brief["executive_summary"] = (
            f"{name} is planned as a {style.lower()}, {indoor_outdoor.lower()} {category.lower()} "
            f"in {location} on {brief['event_date_display']} for {guests} guests ({scale_tier}) "
            f"with a target budget of {format_inr(budget)} (~{format_inr(per_guest_budget)} per guest; "
            f"{budget_tier}).{req_clause}"
        )
        priorities = [
            f"Lock a {indoor_outdoor.lower()} venue in {location} comfortably fitting {guests} guests within budget.",
            f"Balance catering quality (~{format_inr(per_guest_budget)}/guest overall envelope) with zero food waste.",
            f"Align decor and lighting with the {style.lower()} theme while focusing spend on high-visibility focal points.",
            f"Sequence a conflict-free {duration_hours}-hour event timeline covering setup, guest flow, and wrap-up.",
        ]
        if requirements:
            priorities.insert(0, f"Deliver custom requirement: {requirements[:120]}")
        brief["priorities"] = priorities[:5]

        risks: list[str] = []
        if "outdoor" in indoor_outdoor.lower():
            risks.append("Weather exposure: ensure a waterproof tent/canopy or indoor backup room.")
        if budget_tier.startswith("Tight"):
            risks.append(
                f"Tight per-guest budget ({format_inr(per_guest_budget)}/guest): prioritize bundled venue+catering deals."
            )
        if days_left is not None and days_left < 21:
            risks.append(f"Short planning lead time ({days_left} days): confirm venue and caterer immediately.")
        if guests >= 150:
            risks.append("High guest volume: plan staggered entry registration, parking marshals, and dual buffet counters.")
        if weather_info.get("is_live") and weather_info.get("advisory"):
            risks.insert(0, f"Weather ({weather_info.get('condition')}): {weather_info['advisory']}")
        if not risks:
            risks.append("Confirm GST/service charges and cancellation clauses in writing before paying vendor advances.")
        brief["risk_factors"] = risks[:4]

    trace.append(
        {
            "agent": "Event Manager Agent",
            "status": "completed",
            "mode": mode,
            "detail": f"Classified as {scale_tier} ({budget_tier}, {format_inr(per_guest_budget)}/guest).",
        }
    )

    return {
        "event_brief": brief,
        "workflow_trace": trace,
        "used_llm": used_llm,
        "fallback_reasons": fallback_reasons,
    }
