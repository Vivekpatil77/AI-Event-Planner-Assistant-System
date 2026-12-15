"""Shared typed state definition for the EventPilot LangGraph workflow."""

from __future__ import annotations

from typing import Any, TypedDict


class EventPlannerState(TypedDict, total=False):
    """State passed across all nodes in the EventPilot LangGraph StateGraph."""

    event_input: dict[str, Any]
    event_brief: dict[str, Any]
    budget_plan: list[dict[str, Any]]
    budget_analysis: dict[str, Any]
    venues: list[dict[str, Any]]
    venue_source_status: str
    vendors: list[dict[str, Any]]
    vendor_source_status: str
    schedule: list[dict[str, Any]]
    review_report: dict[str, Any]
    revision_count: int
    workflow_trace: list[dict[str, str]]
    used_llm: bool
    fallback_reasons: list[str]
