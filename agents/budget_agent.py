"""Budget Planning Agent: estimates 8-category budgets, audits spend, and optimizes costs."""

from __future__ import annotations

import json
from typing import Any

from agents.state import EventPlannerState
from config import BUDGET_CATEGORIES
from services.llm_service import LLMService
from utils.currency import format_inr

# Category-specific baseline percentage allocations (sum to 1.00)
_CATEGORY_WEIGHTS: dict[str, dict[str, float]] = {
    "Birthday": {
        "Venue": 0.24,
        "Catering": 0.34,
        "Decoration": 0.14,
        "Photography": 0.10,
        "Entertainment": 0.08,
        "Transportation": 0.02,
        "Invitations": 0.03,
        "Miscellaneous": 0.05,
    },
    "Wedding": {
        "Venue": 0.26,
        "Catering": 0.32,
        "Decoration": 0.14,
        "Photography": 0.11,
        "Entertainment": 0.06,
        "Transportation": 0.04,
        "Invitations": 0.02,
        "Miscellaneous": 0.05,
    },
    "Corporate": {
        "Venue": 0.30,
        "Catering": 0.28,
        "Decoration": 0.08,
        "Photography": 0.08,
        "Entertainment": 0.07,
        "Transportation": 0.06,
        "Invitations": 0.04,
        "Miscellaneous": 0.09,
    },
    "Anniversary": {
        "Venue": 0.25,
        "Catering": 0.33,
        "Decoration": 0.15,
        "Photography": 0.11,
        "Entertainment": 0.07,
        "Transportation": 0.02,
        "Invitations": 0.02,
        "Miscellaneous": 0.05,
    },
    "College Festival": {
        "Venue": 0.22,
        "Catering": 0.18,
        "Decoration": 0.14,
        "Photography": 0.08,
        "Entertainment": 0.22,
        "Transportation": 0.05,
        "Invitations": 0.04,
        "Miscellaneous": 0.07,
    },
    "Conference": {
        "Venue": 0.32,
        "Catering": 0.26,
        "Decoration": 0.07,
        "Photography": 0.07,
        "Entertainment": 0.05,
        "Transportation": 0.07,
        "Invitations": 0.06,
        "Miscellaneous": 0.10,
    },
    "Other": {
        "Venue": 0.26,
        "Catering": 0.30,
        "Decoration": 0.12,
        "Photography": 0.10,
        "Entertainment": 0.08,
        "Transportation": 0.04,
        "Invitations": 0.03,
        "Miscellaneous": 0.07,
    },
}

_CATEGORY_NOTES_DEFAULT = {
    "Venue": "Hall/lawn rental, seating, power backup, and basic AV.",
    "Catering": "Main meals, welcome drinks, desserts, and service staff.",
    "Decoration": "Stage backdrop, entrance styling, florals, and lighting.",
    "Photography": "Event photography, highlight reel, and edited gallery.",
    "Entertainment": "DJ, sound system, host/emcee, or live performance.",
    "Transportation": "Guest shuttle, VIP transfers, or equipment logistics.",
    "Invitations": "Digital invites, signage, badges, or printed cards.",
    "Miscellaneous": "Contingency reserve for unexpected day-of expenses.",
}


def calculate_budget_summary(
    budget_items: list[dict[str, Any]],
    total_budget: float,
) -> dict[str, Any]:
    """Compute exact budget metrics, percentages, expensive areas, and over-budget flag."""
    total_budget = max(0.0, float(total_budget))
    normalized: list[dict[str, Any]] = []
    by_cat = {str(item.get("category")): item for item in budget_items}

    for cat in BUDGET_CATEGORIES:
        raw = by_cat.get(cat, {})
        cost = max(0.0, round(float(raw.get("estimated_cost", 0.0) or 0.0), 2))
        pct = round((cost / total_budget * 100.0), 1) if total_budget > 0 else 0.0
        normalized.append(
            {
                "category": cat,
                "estimated_cost": cost,
                "percentage": pct,
                "notes": str(raw.get("notes") or _CATEGORY_NOTES_DEFAULT[cat]).strip(),
            }
        )

    total_estimated = round(sum(item["estimated_cost"] for item in normalized), 2)
    remaining = round(total_budget - total_estimated, 2)
    over_budget = remaining < -0.01
    utilization_pct = round((total_estimated / total_budget * 100.0), 1) if total_budget > 0 else 0.0

    sorted_items = sorted(normalized, key=lambda x: x["estimated_cost"], reverse=True)
    expensive_areas = [
        {
            "category": item["category"],
            "estimated_cost": item["estimated_cost"],
            "percentage": item["percentage"],
        }
        for item in sorted_items[:3]
        if item["estimated_cost"] > 0
    ]

    return {
        "items": normalized,
        "total_budget": total_budget,
        "total_estimated": total_estimated,
        "remaining_budget": remaining,
        "over_budget": over_budget,
        "utilization_pct": utilization_pct,
        "expensive_areas": expensive_areas,
    }


def _compute_rule_based_budget(event: dict[str, Any]) -> list[dict[str, Any]]:
    """Allocate 95% of target budget across 8 categories (leaving a 5% unspent buffer)."""
    category = str(event.get("category", "Other"))
    style = str(event.get("event_style", "Modern"))
    indoor_outdoor = str(event.get("indoor_outdoor", "Indoor"))
    total_budget = float(event.get("total_budget", 50000))
    guests = max(1, int(event.get("guest_count", 50)))

    weights = dict(_CATEGORY_WEIGHTS.get(category, _CATEGORY_WEIGHTS["Other"]))

    # Style adjustments
    if style == "Budget-friendly":
        weights["Decoration"] -= 0.03
        weights["Invitations"] -= 0.01
        weights["Catering"] += 0.02
        weights["Miscellaneous"] += 0.02
    elif style == "Luxury":
        weights["Decoration"] += 0.04
        weights["Photography"] += 0.02
        weights["Venue"] += 0.02
        weights["Miscellaneous"] -= 0.03
        weights["Invitations"] -= 0.01
        weights["Transportation"] -= 0.01
        weights["Catering"] -= 0.03
    elif style == "Traditional":
        weights["Catering"] += 0.02
        weights["Decoration"] += 0.02
        weights["Entertainment"] -= 0.02
        weights["Invitations"] -= 0.02

    # Outdoor needs slightly higher venue/decor buffer for tents & lighting
    if "outdoor" in indoor_outdoor.lower():
        weights["Decoration"] += 0.02
        weights["Venue"] += 0.01
        weights["Invitations"] = max(0.01, weights["Invitations"] - 0.01)
        weights["Entertainment"] = max(0.03, weights["Entertainment"] - 0.02)

    # Ensure strictly positive weights and normalize
    weights = {cat: max(0.01, weights.get(cat, 0.05)) for cat in BUDGET_CATEGORIES}
    weight_sum = sum(weights.values())

    # Target ~96% allocation so initial plan stays responsibly inside budget with a small safety buffer
    target_spend = total_budget * 0.96
    items: list[dict[str, Any]] = []
    for cat in BUDGET_CATEGORIES:
        raw_cost = target_spend * (weights[cat] / weight_sum)
        # Round nicely to nearest ₹100 for budgets >= 10,000, else nearest ₹50
        step = 100 if total_budget >= 10000 else 50
        rounded_cost = max(0.0, round(raw_cost / step) * step)
        note = _CATEGORY_NOTES_DEFAULT[cat]
        if cat == "Catering":
            per_plate = rounded_cost / guests
            note = f"Estimated ~{format_inr(per_plate)}/guest for {guests} guests (food, beverages, service)."
        elif cat == "Venue":
            note = f"{indoor_outdoor} space suitable for {guests} guests, power backup, and seating."
        elif cat == "Invitations" and style == "Budget-friendly":
            note = "Digital WhatsApp/email invitations and simple welcome standee."

        items.append(
            {
                "category": cat,
                "estimated_cost": float(rounded_cost),
                "percentage": round((rounded_cost / total_budget) * 100.0, 1) if total_budget > 0 else 0.0,
                "notes": note,
            }
        )

    return calculate_budget_summary(items, total_budget)["items"]


def rebalance_budget_to_fit(
    budget_items: list[dict[str, Any]],
    total_budget: float,
    target_ratio: float = 0.97,
) -> list[dict[str, Any]]:
    """Proportionally scale down an over-budget plan so total estimate fits within budget."""
    summary = calculate_budget_summary(budget_items, total_budget)
    if not summary["over_budget"] or summary["total_estimated"] <= 0:
        return summary["items"]

    target_total = total_budget * target_ratio
    scale = target_total / summary["total_estimated"]
    step = 100 if total_budget >= 10000 else 50

    adjusted: list[dict[str, Any]] = []
    for item in summary["items"]:
        scaled = max(0.0, round((item["estimated_cost"] * scale) / step) * step)
        note = item["notes"]
        if "Rebalanced to fit" not in note:
            note = f"{note} (Rebalanced to fit target budget.)"
        adjusted.append(
            {
                "category": item["category"],
                "estimated_cost": float(scaled),
                "percentage": 0.0,
                "notes": note,
            }
        )

    # Final guard against rounding overshoot
    final_sum = sum(x["estimated_cost"] for x in adjusted)
    if final_sum > total_budget and adjusted:
        largest = max(adjusted, key=lambda x: x["estimated_cost"])
        largest["estimated_cost"] = max(0.0, round(largest["estimated_cost"] - (final_sum - total_budget), 2))

    return calculate_budget_summary(adjusted, total_budget)["items"]


def _rule_based_cost_tips(event: dict[str, Any], summary: dict[str, Any]) -> list[str]:
    """Generate practical, event-specific cost-saving recommendations."""
    tips: list[str] = []
    guests = max(1, int(event.get("guest_count", 50)))
    top_areas = summary.get("expensive_areas") or []

    if top_areas:
        top_cat = top_areas[0]["category"]
        tips.append(
            f"Primary cost driver is {top_cat} ({format_inr(top_areas[0]['estimated_cost'])}, "
            f"{top_areas[0]['percentage']}%): collect at least 3 written quotes before booking."
        )

    tips.extend(
        [
            "Switch to digital invitations (WhatsApp/e-cards) to save 60–80% on printing and courier costs.",
            f"Negotiate a per-plate catering package with fixed starter count for {guests} guests to avoid open-ended billing.",
            "Focus decoration budget on the main stage, entrance, and photo corner instead of full-hall draping.",
            "Book weekday or daytime venue slots where possible — halls typically discount off-peak slots by 15–25%.",
        ]
    )
    if summary.get("over_budget"):
        over_amt = abs(summary["remaining_budget"])
        tips.insert(
            0,
            f"Current estimate exceeds budget by {format_inr(over_amt)}. Trim non-core decor, entertainment, and invitation spend first.",
        )
    return tips[:5]


def run_budget_agent(
    state: EventPlannerState,
    llm_service: LLMService,
) -> dict[str, Any]:
    """LangGraph node: produce structured 8-category budget plan and cost-saving tips."""
    ev = state["event_input"]
    total_budget = float(ev.get("total_budget", 50000))
    trace = list(state.get("workflow_trace") or [])
    fallback_reasons = list(state.get("fallback_reasons") or [])
    used_llm = bool(state.get("used_llm", False))

    budget_items: list[dict[str, Any]] | None = None
    cost_tips: list[str] = []
    mode = "Rule-Based Fallback"

    if llm_service.is_available():
        system_prompt = (
            "You are the Budget Planning Agent in EventPilot. Allocate an Indian event budget in INR "
            "across EXACTLY these 8 categories: "
            f"{', '.join(BUDGET_CATEGORIES)}. "
            "Return ONLY valid JSON with keys: "
            "'items' (list of 8 objects with 'category', 'estimated_cost' number >= 0, 'notes' string) "
            "and 'cost_reduction_tips' (list of 4 practical tips referencing ₹ amounts). "
            "Ensure the sum of estimated_cost stays within or very close to total_budget."
        )
        user_prompt = json.dumps(
            {
                "event": ev,
                "brief": state.get("event_brief", {}),
            },
            ensure_ascii=False,
        )
        resp = llm_service.generate_json(system_prompt, user_prompt, temperature=0.2)
        if not resp.used_fallback and isinstance(resp.parsed_json, dict):
            raw_items = resp.parsed_json.get("items")
            if isinstance(raw_items, list) and len(raw_items) >= 4:
                budget_items = calculate_budget_summary(raw_items, total_budget)["items"]
                cost_tips = [
                    str(t).strip()
                    for t in (resp.parsed_json.get("cost_reduction_tips") or [])
                    if str(t).strip()
                ][:5]
                used_llm = True
                mode = f"LLM ({resp.provider}/{resp.model})"
        elif resp.error:
            fallback_reasons.append(f"Budget Agent: {resp.error}")

    if not budget_items:
        budget_items = _compute_rule_based_budget(ev)

    summary = calculate_budget_summary(budget_items, total_budget)
    if not cost_tips:
        cost_tips = _rule_based_cost_tips(ev, summary)

    budget_analysis = {
        "total_budget": summary["total_budget"],
        "total_estimated": summary["total_estimated"],
        "remaining_budget": summary["remaining_budget"],
        "over_budget": summary["over_budget"],
        "utilization_pct": summary["utilization_pct"],
        "expensive_areas": summary["expensive_areas"],
        "cost_reduction_tips": cost_tips,
    }

    trace.append(
        {
            "agent": "Budget Planning Agent",
            "status": "completed",
            "mode": mode,
            "detail": (
                f"Estimated {format_inr(summary['total_estimated'])} vs budget "
                f"{format_inr(total_budget)} ({summary['utilization_pct']}%)."
            ),
        }
    )

    return {
        "budget_plan": summary["items"],
        "budget_analysis": budget_analysis,
        "workflow_trace": trace,
        "used_llm": used_llm,
        "fallback_reasons": fallback_reasons,
    }


def optimize_event_budget(
    event: dict[str, Any],
    current_budget: list[dict[str, Any]],
    llm_service: LLMService,
) -> dict[str, Any]:
    """Optimize an event's current budget to reduce cost without harming core event priorities."""
    total_budget = float(event.get("total_budget", 50000))
    current_summary = calculate_budget_summary(current_budget, total_budget)
    current_total = current_summary["total_estimated"]

    # Target savings: if over budget, bring down to <= 95% of budget; otherwise trim 10-12% smartly
    if current_summary["over_budget"]:
        target_total = total_budget * 0.94
    else:
        target_total = min(total_budget * 0.90, current_total * 0.88)

    if llm_service.is_available():
        system_prompt = (
            "You are the Budget Optimization Agent in EventPilot. Reduce estimated event expenses "
            "practically without compromising the event's core guest experience (especially Catering and Venue safety). "
            f"Return ONLY valid JSON with keys: 'optimized_items' (all 8 categories: {', '.join(BUDGET_CATEGORIES)}, "
            "each with 'category', 'estimated_cost', 'notes'), 'recommendations' (list of 4-5 specific money-saving steps with ₹ impact), "
            "and 'summary' (1-2 sentence overview)."
        )
        user_prompt = json.dumps(
            {
                "event": {
                    "name": event.get("name"),
                    "category": event.get("category"),
                    "guest_count": event.get("guest_count"),
                    "total_budget": total_budget,
                    "event_style": event.get("event_style"),
                    "indoor_outdoor": event.get("indoor_outdoor"),
                    "requirements": event.get("requirements", ""),
                },
                "current_budget": current_summary["items"],
                "current_estimated_total": current_total,
                "target_optimized_total": round(target_total, 2),
            },
            ensure_ascii=False,
        )
        resp = llm_service.generate_json(system_prompt, user_prompt, temperature=0.25)
        if not resp.used_fallback and isinstance(resp.parsed_json, dict):
            raw_opt = resp.parsed_json.get("optimized_items")
            if isinstance(raw_opt, list) and len(raw_opt) >= 4:
                opt_summary = calculate_budget_summary(raw_opt, total_budget)
                if opt_summary["total_estimated"] < current_total:
                    savings = round(current_total - opt_summary["total_estimated"], 2)
                    return {
                        "optimized_items": opt_summary["items"],
                        "previous_total": current_total,
                        "optimized_total": opt_summary["total_estimated"],
                        "estimated_savings": savings,
                        "recommendations": [
                            str(r).strip()
                            for r in (resp.parsed_json.get("recommendations") or [])
                            if str(r).strip()
                        ][:6],
                        "summary": str(
                            resp.parsed_json.get("summary")
                            or f"Optimized budget saves {format_inr(savings)} while keeping core event quality intact."
                        ),
                        "mode": f"LLM ({resp.provider}/{resp.model})",
                    }

    # Deterministic rule-based optimization (protects Catering more than discretionary categories)
    reduction_factors = {
        "Invitations": 0.45,       # Move to digital invites
        "Decoration": 0.22,        # Focal-point decor
        "Entertainment": 0.20,     # Curated playlist/DJ package
        "Transportation": 0.20,    # Consolidated shuttles
        "Photography": 0.14,       # Digital-only package
        "Venue": 0.12,             # Off-peak / bundled slot
        "Catering": 0.08,          # Streamlined menu without cutting quality
        "Miscellaneous": 0.10,     # Tighter vendor scope
    }

    # Scale reductions so we hit the target cleanly
    raw_savings_potential = sum(
        item["estimated_cost"] * reduction_factors.get(item["category"], 0.10)
        for item in current_summary["items"]
    )
    desired_savings = max(0.0, current_total - target_total)
    multiplier = (
        min(1.35, desired_savings / raw_savings_potential)
        if raw_savings_potential > 0
        else 1.0
    )

    step = 100 if total_budget >= 10000 else 50
    optimized_raw: list[dict[str, Any]] = []
    recs: list[str] = []

    rec_templates = {
        "Invitations": "Switch from printed cards to custom digital WhatsApp/email invitations",
        "Decoration": "Focus decor on stage backdrop and entrance photo zone rather than full-hall draping",
        "Entertainment": "Opt for a bundled DJ + sound package or curated emcee session",
        "Photography": "Choose digital gallery + highlight reel instead of printed luxury albums",
        "Venue": "Negotiate a bundled venue + basic AV package or daytime/weekday slot",
        "Catering": "Trim redundant side dishes while keeping signature starters and main courses",
        "Transportation": "Consolidate guest pickup points to reduce vehicle count",
        "Miscellaneous": "Pre-confirm vendor inclusions (power backup, corkage, overtime) to avoid hidden fees",
    }

    for item in current_summary["items"]:
        cat = item["category"]
        old_cost = item["estimated_cost"]
        cut_pct = min(0.55, reduction_factors.get(cat, 0.10) * multiplier)
        new_cost = max(0.0, round((old_cost * (1.0 - cut_pct)) / step) * step)
        saved = round(old_cost - new_cost, 2)
        note = item["notes"]
        if saved > 0:
            recs.append(f"{cat}: {rec_templates[cat]} — saves ~{format_inr(saved)}.")
            note = f"{rec_templates[cat]}."
        optimized_raw.append(
            {
                "category": cat,
                "estimated_cost": new_cost,
                "percentage": 0.0,
                "notes": note,
            }
        )

    opt_summary = calculate_budget_summary(optimized_raw, total_budget)
    if opt_summary["over_budget"]:
        opt_items = rebalance_budget_to_fit(opt_summary["items"], total_budget, target_ratio=0.95)
        opt_summary = calculate_budget_summary(opt_items, total_budget)

    actual_savings = max(0.0, round(current_total - opt_summary["total_estimated"], 2))
    return {
        "optimized_items": opt_summary["items"],
        "previous_total": current_total,
        "optimized_total": opt_summary["total_estimated"],
        "estimated_savings": actual_savings,
        "recommendations": recs[:6]
        or ["Current allocations are already lean; compare 3 vendor quotes before signing."],
        "summary": (
            f"Rule-based optimization reduces estimated spend from {format_inr(current_total)} "
            f"to {format_inr(opt_summary['total_estimated'])}, saving {format_inr(actual_savings)} "
            f"while protecting core guest catering and venue requirements."
        ),
        "mode": "Rule-Based Fallback",
    }
