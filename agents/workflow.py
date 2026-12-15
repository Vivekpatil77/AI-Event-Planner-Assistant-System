"""LangGraph StateGraph orchestration for EventPilot's multi-agent event planning workflow."""

from __future__ import annotations

from typing import Any, Callable

from langgraph.graph import END, START, StateGraph

from agents.budget_agent import (
    calculate_budget_summary,
    rebalance_budget_to_fit,
    run_budget_agent,
)
from agents.event_manager import run_event_manager_agent
from agents.review_agent import run_review_agent
from agents.schedule_agent import resolve_schedule_conflicts, run_schedule_agent
from agents.state import EventPlannerState
from agents.vendor_agent import run_vendor_agent
from agents.venue_agent import run_venue_agent
from services.llm_service import LLMService
from services.places_service import PlacesService
from utils.currency import format_inr

ProgressCallback = Callable[[str, str], None]


class EventPilotWorkflow:
    """Compiles and runs the 6-agent LangGraph workflow with conditional review routing."""

    def __init__(
        self,
        llm_service: LLMService | None = None,
        places_service: PlacesService | None = None,
    ) -> None:
        self.llm_service = llm_service or LLMService()
        self.places_service = places_service or PlacesService()

    def _build_graph(self, progress_callback: ProgressCallback | None = None):
        def notify(agent_name: str, message: str) -> None:
            if progress_callback is not None:
                try:
                    progress_callback(agent_name, message)
                except Exception:
                    pass

        def event_manager_node(state: EventPlannerState) -> dict[str, Any]:
            notify("Event Manager Agent", "Analyzing requirements, guest tier, and budget strategy...")
            return run_event_manager_agent(state, self.llm_service)

        def budget_node(state: EventPlannerState) -> dict[str, Any]:
            notify("Budget Planning Agent", "Estimating 8-category expenses and identifying cost drivers...")
            return run_budget_agent(state, self.llm_service)

        def venue_node(state: EventPlannerState) -> dict[str, Any]:
            notify("Venue Research Agent", "Evaluating suitable venues for location, capacity, and budget...")
            return run_venue_agent(state, self.llm_service, self.places_service)

        def vendor_node(state: EventPlannerState) -> dict[str, Any]:
            notify("Vendor Planning Agent", "Curating catering, decor, photography, and entertainment options...")
            return run_vendor_agent(state, self.llm_service, self.places_service)

        def schedule_node(state: EventPlannerState) -> dict[str, Any]:
            notify("Schedule Planning Agent", "Building preparation and event-day timeline...")
            return run_schedule_agent(state, self.llm_service)

        def review_node(state: EventPlannerState) -> dict[str, Any]:
            notify("Review Agent", "Auditing budget limits, schedule overlaps, and missing logistics...")
            return run_review_agent(state, self.llm_service)

        def revise_plan_node(state: EventPlannerState) -> dict[str, Any]:
            notify("Plan Revision Node", "Rebalancing over-budget items and resolving schedule overlaps...")
            ev = state["event_input"]
            total_budget = float(ev.get("total_budget", 50000))
            review = state.get("review_report") or {}
            trace = list(state.get("workflow_trace") or [])

            updated_budget = list(state.get("budget_plan") or [])
            updated_analysis = dict(state.get("budget_analysis") or {})
            updated_schedule = list(state.get("schedule") or [])
            actions: list[str] = []

            if review.get("over_budget"):
                updated_budget = rebalance_budget_to_fit(updated_budget, total_budget)
                summary = calculate_budget_summary(updated_budget, total_budget)
                updated_analysis.update(
                    {
                        "total_estimated": summary["total_estimated"],
                        "remaining_budget": summary["remaining_budget"],
                        "over_budget": summary["over_budget"],
                        "utilization_pct": summary["utilization_pct"],
                        "expensive_areas": summary["expensive_areas"],
                    }
                )
                actions.append(
                    f"Rebalanced budget to {format_inr(summary['total_estimated'])}."
                )

            if review.get("schedule_conflicts"):
                updated_schedule = resolve_schedule_conflicts(updated_schedule)
                actions.append("Shifted overlapping event-day slots to remove conflicts.")

            trace.append(
                {
                    "agent": "Revision Coordinator",
                    "status": "completed",
                    "mode": "Conditional Graph Loop",
                    "detail": " ".join(actions) if actions else "Verified plan alignment.",
                }
            )

            return {
                "budget_plan": updated_budget,
                "budget_analysis": updated_analysis,
                "schedule": updated_schedule,
                "revision_count": int(state.get("revision_count", 0)) + 1,
                "workflow_trace": trace,
            }

        def route_after_review(state: EventPlannerState) -> str:
            review = state.get("review_report") or {}
            if review.get("needs_revision") and int(state.get("revision_count", 0)) < 1:
                return "revise"
            return "approve"

        graph = StateGraph(EventPlannerState)
        graph.add_node("event_manager", event_manager_node)
        graph.add_node("budget_planner", budget_node)
        graph.add_node("venue_research", venue_node)
        graph.add_node("vendor_planner", vendor_node)
        graph.add_node("schedule_planner", schedule_node)
        graph.add_node("review_agent", review_node)
        graph.add_node("revise_plan", revise_plan_node)

        graph.add_edge(START, "event_manager")
        graph.add_edge("event_manager", "budget_planner")
        graph.add_edge("budget_planner", "venue_research")
        graph.add_edge("venue_research", "vendor_planner")
        graph.add_edge("vendor_planner", "schedule_planner")
        graph.add_edge("schedule_planner", "review_agent")
        graph.add_conditional_edges(
            "review_agent",
            route_after_review,
            {
                "revise": "revise_plan",
                "approve": END,
            },
        )
        graph.add_edge("revise_plan", "review_agent")

        return graph.compile()

    def run(
        self,
        event_input: dict[str, Any],
        progress_callback: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        """Execute the compiled LangGraph workflow and return a structured event plan payload."""
        compiled = self._build_graph(progress_callback=progress_callback)
        initial_state: EventPlannerState = {
            "event_input": dict(event_input),
            "revision_count": 0,
            "workflow_trace": [],
            "used_llm": False,
            "fallback_reasons": [],
        }

        final_state = compiled.invoke(initial_state)

        used_llm = bool(final_state.get("used_llm", False))
        mode_label = (
            f"AI-Powered ({self.llm_service.provider.upper()} / {self.llm_service.model})"
            if used_llm
            else "Rule-Based Fallback Mode (No LLM API Key Configured)"
        )

        brief = final_state.get("event_brief") or {}
        review = final_state.get("review_report") or {}
        budget_analysis = final_state.get("budget_analysis") or {}

        suggestions: list[str] = []
        for s in review.get("suggestions", []) + budget_analysis.get("cost_reduction_tips", []):
            if s and s not in suggestions:
                suggestions.append(s)

        plan_summary = {
            "executive_summary": brief.get("executive_summary", ""),
            "event_brief": brief,
            "budget_analysis": budget_analysis,
            "venue_source_status": final_state.get("venue_source_status", ""),
            "vendor_source_status": final_state.get("vendor_source_status", ""),
            "review": review,
            "workflow_trace": final_state.get("workflow_trace") or [],
            "used_llm": used_llm,
            "generation_mode_label": mode_label,
            "fallback_reasons": list(dict.fromkeys(final_state.get("fallback_reasons") or [])),
            "revision_count": int(final_state.get("revision_count", 0)),
        }

        return {
            "plan_summary": plan_summary,
            "budget": final_state.get("budget_plan") or [],
            "venues": final_state.get("venues") or [],
            "vendors": final_state.get("vendors") or [],
            "schedule": final_state.get("schedule") or [],
            "ai_suggestions": suggestions[:8],
        }
