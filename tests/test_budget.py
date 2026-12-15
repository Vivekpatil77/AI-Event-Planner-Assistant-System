"""Unit tests for budget calculations, INR formatting, rebalancing, and optimization."""

from __future__ import annotations

from agents.budget_agent import (
    calculate_budget_summary,
    optimize_event_budget,
    rebalance_budget_to_fit,
)
from config import BUDGET_CATEGORIES
from services.llm_service import LLMService
from utils.currency import format_inr, format_inr_compact, format_inr_pdf


def test_format_inr_indian_numbering() -> None:
    assert format_inr(0) == "₹0"
    assert format_inr(500) == "₹500"
    assert format_inr(15000) == "₹15,000"
    assert format_inr(150000) == "₹1,50,000"
    assert format_inr(12500000) == "₹1,25,00,000"
    assert format_inr(-25000) == "-₹25,000"
    assert format_inr_compact(150000) == "₹1.50L"
    assert format_inr_pdf(75000, supports_rupee_glyph=False) == "INR 75,000"


def test_budget_summary_over_budget_detection() -> None:
    items = [
        {"category": "Venue", "estimated_cost": 40000, "notes": "Hall"},
        {"category": "Catering", "estimated_cost": 35000, "notes": "Food"},
        {"category": "Decoration", "estimated_cost": 15000, "notes": "Decor"},
    ]
    summary = calculate_budget_summary(items, total_budget=75000)
    assert len(summary["items"]) == len(BUDGET_CATEGORIES)
    assert summary["total_estimated"] == 90000.0
    assert summary["remaining_budget"] == -15000.0
    assert summary["over_budget"] is True
    assert summary["expensive_areas"][0]["category"] == "Venue"


def test_rebalance_budget_brings_over_budget_within_limit() -> None:
    over_items = [
        {"category": cat, "estimated_cost": 20000, "notes": ""}
        for cat in BUDGET_CATEGORIES
    ]
    rebalanced = rebalance_budget_to_fit(over_items, total_budget=100000)
    summary = calculate_budget_summary(rebalanced, total_budget=100000)
    assert summary["over_budget"] is False
    assert summary["total_estimated"] <= 100000.0


def test_optimize_event_budget_reduces_cost_in_fallback_mode() -> None:
    event = {
        "name": "Birthday Party",
        "category": "Birthday",
        "guest_count": 60,
        "total_budget": 75000.0,
        "event_style": "Modern",
        "indoor_outdoor": "Indoor",
        "requirements": "",
    }
    current = [
        {"category": "Venue", "estimated_cost": 25000, "notes": ""},
        {"category": "Catering", "estimated_cost": 30000, "notes": ""},
        {"category": "Decoration", "estimated_cost": 15000, "notes": ""},
        {"category": "Photography", "estimated_cost": 10000, "notes": ""},
        {"category": "Entertainment", "estimated_cost": 8000, "notes": ""},
        {"category": "Transportation", "estimated_cost": 3000, "notes": ""},
        {"category": "Invitations", "estimated_cost": 3000, "notes": ""},
        {"category": "Miscellaneous", "estimated_cost": 4000, "notes": ""},
    ]
    llm = LLMService(provider="fallback")
    result = optimize_event_budget(event, current, llm)
    assert result["optimized_total"] < result["previous_total"]
    assert result["optimized_total"] <= 75000.0
    assert result["estimated_savings"] > 0
    assert len(result["recommendations"]) >= 1
