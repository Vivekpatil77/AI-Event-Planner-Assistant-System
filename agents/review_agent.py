"""Review Agent: audits budget overrun, schedule conflicts, missing info, and improvements."""

from __future__ import annotations

import json
from typing import Any

from agents.budget_agent import calculate_budget_summary
from agents.state import EventPlannerState
from services.llm_service import LLMService
from utils.currency import format_inr
from utils.helpers import days_until_event, detect_schedule_conflicts


def run_review_agent(
    state: EventPlannerState,
    llm_service: LLMService,
) -> dict[str, Any]:
    """Audit budget, schedule conflicts, missing logistics details, and decide if revision is needed."""
    ev = state["event_input"]
    total_budget = float(ev.get("total_budget", 50000))
    guests = max(1, int(ev.get("guest_count", 50)))
    indoor_outdoor = str(ev.get("indoor_outdoor", "Indoor"))
    requirements = str(ev.get("requirements", "")).strip()

    budget_plan = state.get("budget_plan") or []
    schedule = state.get("schedule") or []
    budget_summary = calculate_budget_summary(budget_plan, total_budget)
    schedule_conflicts = detect_schedule_conflicts(schedule)

    # Deterministic checks for missing information & operational gaps
    missing_info: list[str] = []
    if not requirements:
        missing_info.append("No dietary preferences (veg/non-veg/Jain) or special accessibility needs specified yet.")
    if "outdoor" in indoor_outdoor.lower() and "tent" not in requirements.lower() and "backup" not in requirements.lower():
        missing_info.append("Outdoor venue selected without an explicit rain/heat contingency plan.")
    if guests >= 100 and "parking" not in requirements.lower():
        missing_info.append(f"Parking and crowd-flow logistics should be confirmed for {guests} guests.")

    days_left = days_until_event(str(ev.get("event_date", "")))
    if days_left is not None and days_left < 14:
        missing_info.append(f"Event is only {days_left} days away — confirm immediate vendor availability.")

    misc_item = next((i for i in budget_summary["items"] if i["category"] == "Miscellaneous"), None)
    if misc_item and misc_item["percentage"] < 3.0:
        missing_info.append("Contingency reserve (Miscellaneous) is below 3% of total budget.")

    suggestions: list[str] = []
    if budget_summary["over_budget"]:
        over_amt = abs(budget_summary["remaining_budget"])
        suggestions.append(
            f"Estimated expenses exceed budget by {format_inr(over_amt)} — trigger automatic rebalancing or trim discretionary items."
        )
    else:
        suggestions.append(
            f"Budget is healthy with {format_inr(budget_summary['remaining_budget'])} unallocated buffer remaining."
        )

    if schedule_conflicts:
        suggestions.append(
            f"Detected {len(schedule_conflicts)} schedule timing conflict(s) requiring adjustment."
        )
    else:
        suggestions.append("Event-day timeline is sequential with zero overlapping slots.")

    # Merge top budget reduction tips
    budget_tips = (state.get("budget_analysis") or {}).get("cost_reduction_tips") or []
    for tip in budget_tips[:3]:
        if tip not in suggestions:
            suggestions.append(tip)

    trace = list(state.get("workflow_trace") or [])
    fallback_reasons = list(state.get("fallback_reasons") or [])
    used_llm = bool(state.get("used_llm", False))
    mode = "Rule-Based Audit"

    if llm_service.is_available():
        system_prompt = (
            "You are the Review Agent in EventPilot. Audit this generated event plan for realism, "
            "missing logistics, and practical improvement opportunities. "
            "Return ONLY valid JSON: {'additional_missing_info': [up to 2 concise strings], "
            "'improvement_suggestions': [2-3 concrete, actionable suggestions referencing ₹ if relevant]}."
        )
        user_prompt = json.dumps(
            {
                "event": ev,
                "budget_total": total_budget,
                "estimated_total": budget_summary["total_estimated"],
                "over_budget": budget_summary["over_budget"],
                "schedule_item_count": len(schedule),
                "schedule_conflicts": schedule_conflicts,
            },
            ensure_ascii=False,
        )
        resp = llm_service.generate_json(system_prompt, user_prompt, temperature=0.25)
        if not resp.used_fallback and isinstance(resp.parsed_json, dict):
            extra_missing = resp.parsed_json.get("additional_missing_info") or []
            extra_sugg = resp.parsed_json.get("improvement_suggestions") or []
            for m in extra_missing:
                ms = str(m).strip()
                if ms and ms not in missing_info:
                    missing_info.append(ms)
            for s in extra_sugg:
                ss = str(s).strip()
                if ss and ss not in suggestions:
                    suggestions.append(ss)
            used_llm = True
            mode = f"Rule-Based + LLM ({resp.provider})"
        elif resp.error:
            fallback_reasons.append(f"Review Agent: {resp.error}")

    revision_count = int(state.get("revision_count", 0))
    needs_revision = (budget_summary["over_budget"] or bool(schedule_conflicts)) and revision_count < 1

    review_report = {
        "over_budget": budget_summary["over_budget"],
        "estimated_total": budget_summary["total_estimated"],
        "remaining_budget": budget_summary["remaining_budget"],
        "budget_status": (
            f"Over budget by {format_inr(abs(budget_summary['remaining_budget']))}"
            if budget_summary["over_budget"]
            else f"Within budget ({format_inr(budget_summary['remaining_budget'])} remaining)"
        ),
        "schedule_conflicts": schedule_conflicts,
        "missing_info": missing_info[:6],
        "suggestions": suggestions[:6],
        "needs_revision": needs_revision,
        "passed_review": not budget_summary["over_budget"] and not schedule_conflicts,
    }

    action_note = (
        "Routing to Revise Plan node to fix budget/schedule issues."
        if needs_revision
        else "Plan passed audit and approved."
    )
    trace.append(
        {
            "agent": "Review Agent",
            "status": "revision_requested" if needs_revision else "approved",
            "mode": mode,
            "detail": f"{review_report['budget_status']} | {len(schedule_conflicts)} conflict(s). {action_note}",
        }
    )

    return {
        "review_report": review_report,
        "workflow_trace": trace,
        "used_llm": used_llm,
        "fallback_reasons": fallback_reasons,
    }
