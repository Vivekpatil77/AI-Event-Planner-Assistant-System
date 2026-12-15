"""Application service facade coordinating database, LangGraph agents, Places, PDF, and AI chat.

Zero Streamlit imports — ready to be wrapped by Streamlit today or FastAPI + React tomorrow.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any

from agents.budget_agent import calculate_budget_summary, optimize_event_budget
from agents.schedule_agent import generate_rule_based_schedule, resolve_schedule_conflicts
from agents.workflow import EventPilotWorkflow, ProgressCallback
from database.db import DatabaseManager
from services.llm_service import LLMService
from services.pdf_service import generate_event_proposal_pdf
from services.places_service import PlacesService
from utils.currency import format_inr
from utils.helpers import detect_schedule_conflicts, format_display_date


class EventService:
    """High-level business logic service for EventPilot."""

    def __init__(
        self,
        db: DatabaseManager | None = None,
        llm_provider: str | None = None,
        llm_model: str | None = None,
        places_provider: str | None = None,
    ) -> None:
        self.db = db or DatabaseManager()
        self.llm_provider = llm_provider
        self.llm_model = llm_model
        self.places_provider = places_provider

    def _get_llm_service(self) -> LLMService:
        provider = self.llm_provider or self.db.get_setting("llm_provider")
        model = self.llm_model or self.db.get_setting("llm_model")
        return LLMService(provider=provider or None, model=model or None)

    def _get_places_service(self) -> PlacesService:
        places_pref = self.places_provider or self.db.get_setting("places_provider")
        return PlacesService(provider_override=places_pref or None)

    # ------------------------------------------------------------------
    # Event Creation & AI Plan Generation
    # ------------------------------------------------------------------
    def create_and_plan_event(
        self,
        event_input: dict[str, Any],
        progress_callback: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        """Run the LangGraph workflow for a new event, persist it to SQLite, and return it."""
        workflow = EventPilotWorkflow(
            llm_service=self._get_llm_service(),
            places_service=self._get_places_service(),
        )
        plan_data = workflow.run(event_input, progress_callback=progress_callback)
        event_id = self.db.create_event(event_input, plan_data)
        saved = self.db.get_event(event_id)
        if saved is None:
            raise RuntimeError("Event was saved but could not be reloaded from SQLite.")
        return saved

    def regenerate_event_plan(
        self,
        event_id: int,
        progress_callback: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        """Re-run the full LangGraph workflow for an existing event and persist updates."""
        event = self.db.get_event(event_id)
        if event is None:
            raise ValueError(f"Event #{event_id} not found.")

        event_input = {
            "name": event["name"],
            "category": event["category"],
            "location": event["location"],
            "event_date": event["event_date"],
            "guest_count": event["guest_count"],
            "total_budget": event["total_budget"],
            "event_style": event["event_style"],
            "indoor_outdoor": event["indoor_outdoor"],
            "duration_hours": event["duration_hours"],
            "requirements": event["requirements"],
        }
        workflow = EventPilotWorkflow(
            llm_service=self._get_llm_service(),
            places_service=self._get_places_service(),
        )
        plan_data = workflow.run(event_input, progress_callback=progress_callback)
        self.db.update_event_plan(event_id, plan_data)
        updated = self.db.get_event(event_id)
        if updated is None:
            raise RuntimeError("Updated event could not be reloaded.")
        return updated

    def create_sample_birthday_event(self) -> dict[str, Any]:
        """Create a clearly labeled sample birthday event for quick exploration or demo."""
        sample_date = (date.today() + timedelta(days=30)).isoformat()
        sample_input = {
            "name": "Sample: Aarav's 25th Birthday Celebration",
            "category": "Birthday",
            "location": "Pune, Maharashtra",
            "event_date": sample_date,
            "guest_count": 60,
            "total_budget": 75000.0,
            "event_style": "Modern",
            "indoor_outdoor": "Indoor",
            "duration_hours": 5,
            "requirements": "Live acoustic music, custom photo booth, vegetarian buffet menu.",
        }
        return self.create_and_plan_event(sample_input)

    # ------------------------------------------------------------------
    # Budget Operations
    # ------------------------------------------------------------------
    def get_budget_summary(self, event: dict[str, Any]) -> dict[str, Any]:
        return calculate_budget_summary(
            event.get("budget") or [],
            float(event.get("total_budget", 0)),
        )

    def save_budget(
        self,
        event_id: int,
        budget_items: list[dict[str, Any]],
        ai_suggestions: list[str] | None = None,
    ) -> dict[str, Any]:
        event = self.db.get_event(event_id)
        if event is None:
            raise ValueError(f"Event #{event_id} not found.")
        summary = calculate_budget_summary(budget_items, float(event["total_budget"]))
        self.db.update_event_budget(event_id, summary["items"], ai_suggestions=ai_suggestions)
        return self.db.get_event(event_id) or event

    def run_budget_optimization(
        self,
        event_id: int,
        current_budget: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        event = self.db.get_event(event_id)
        if event is None:
            raise ValueError(f"Event #{event_id} not found.")
        items = current_budget if current_budget is not None else (event.get("budget") or [])
        return optimize_event_budget(event, items, self._get_llm_service())

    # ------------------------------------------------------------------
    # Venue & Vendor Research
    # ------------------------------------------------------------------
    def research_venues(
        self,
        location: str,
        event_category: str,
        guest_count: int,
        venue_budget: float,
        indoor_outdoor: str,
        event_style: str,
    ) -> dict[str, Any]:
        return self._get_places_service().search_venues(
            location=location,
            event_category=event_category,
            guest_count=guest_count,
            venue_budget=venue_budget,
            indoor_outdoor=indoor_outdoor,
            event_style=event_style,
            max_results=5,
        )

    def research_vendors(
        self,
        location: str,
        event_category: str,
        vendor_category: str,
        guest_count: int,
        category_budget: float,
        event_style: str,
    ) -> dict[str, Any]:
        return self._get_places_service().search_vendors(
            location=location,
            event_category=event_category,
            vendor_category=vendor_category,
            guest_count=guest_count,
            category_budget=category_budget,
            event_style=event_style,
            max_results=4,
        )

    # ------------------------------------------------------------------
    # Schedule Operations
    # ------------------------------------------------------------------
    def regenerate_schedule(
        self,
        event_id: int,
        start_time_str: str = "10:00 AM",
        duration_hours: int | None = None,
    ) -> list[dict[str, Any]]:
        event = self.db.get_event(event_id)
        if event is None:
            raise ValueError(f"Event #{event_id} not found.")

        dur = duration_hours if duration_hours is not None else int(event.get("duration_hours", 5))
        llm = self._get_llm_service()
        schedule: list[dict[str, Any]] | None = None

        if llm.is_available():
            system_prompt = (
                "You are the Schedule Planning Agent in EventPilot. Create a dynamic, conflict-free "
                "event schedule with 2 'Pre-Event Preparation' items and 5-7 'Event Day' items "
                f"starting Event Day at {start_time_str} and lasting ~{dur} hours. "
                "Return ONLY valid JSON: {'schedule': [{'phase': str, 'start_time': 'HH:MM AM/PM', "
                "'end_time': 'HH:MM AM/PM', 'activity': str, 'owner': str, 'notes': str}]}."
            )
            user_prompt = json.dumps(
                {
                    "name": event["name"],
                    "category": event["category"],
                    "event_date": event["event_date"],
                    "guest_count": event["guest_count"],
                    "indoor_outdoor": event["indoor_outdoor"],
                    "duration_hours": dur,
                    "start_time": start_time_str,
                    "requirements": event.get("requirements", ""),
                },
                ensure_ascii=False,
            )
            resp = llm.generate_json(system_prompt, user_prompt, temperature=0.3)
            if not resp.used_fallback and isinstance(resp.parsed_json, dict):
                raw = resp.parsed_json.get("schedule")
                if isinstance(raw, list) and len(raw) >= 4:
                    cleaned = [
                        {
                            "phase": str(i.get("phase", "Event Day")).strip(),
                            "start_time": str(i.get("start_time", "")).strip(),
                            "end_time": str(i.get("end_time", "")).strip(),
                            "activity": str(i.get("activity", "")).strip(),
                            "owner": str(i.get("owner", "Event Coordinator")).strip(),
                            "notes": str(i.get("notes", "")).strip(),
                        }
                        for i in raw
                        if isinstance(i, dict) and i.get("activity")
                    ]
                    if len(cleaned) >= 4:
                        schedule = resolve_schedule_conflicts(cleaned)

        if not schedule:
            schedule = generate_rule_based_schedule(
                event,
                start_time_str=start_time_str,
                duration_hours=dur,
            )

        self.db.update_event_schedule(event_id, schedule)
        return schedule

    def save_schedule(self, event_id: int, schedule_items: list[dict[str, Any]]) -> list[str]:
        """Save schedule items to SQLite and return any detected conflict warnings."""
        conflicts = detect_schedule_conflicts(schedule_items)
        self.db.update_event_schedule(event_id, schedule_items)
        return conflicts

    # ------------------------------------------------------------------
    # PDF Proposal Export
    # ------------------------------------------------------------------
    def export_proposal_pdf(self, event_id: int) -> tuple[bytes, str]:
        """Generate a ReportLab PDF proposal for the event and return (pdf_bytes, filename)."""
        event = self.db.get_event(event_id)
        if event is None:
            raise ValueError(f"Event #{event_id} not found.")
        pdf_bytes = generate_event_proposal_pdf(event)
        safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", event["name"]).strip("_") or f"event_{event_id}"
        filename = f"EventPilot_{safe_slug[:40]}_Proposal.pdf"
        return pdf_bytes, filename

    # ------------------------------------------------------------------
    # Context-Aware AI Chat Assistant
    # ------------------------------------------------------------------
    def answer_event_question(
        self,
        event_id: int,
        user_question: str,
    ) -> dict[str, Any]:
        """Answer a follow-up question using the saved event context and persist the chat turn."""
        event = self.db.get_event(event_id)
        if event is None:
            raise ValueError(f"Event #{event_id} not found.")

        question = user_question.strip()
        if not question:
            raise ValueError("Please enter a question.")

        history = self.db.get_chat_messages(event_id)
        self.db.add_chat_message(event_id, "user", question)

        llm = self._get_llm_service()
        budget_summary = calculate_budget_summary(
            event.get("budget") or [],
            float(event["total_budget"]),
        )

        context_snapshot = {
            "event_name": event["name"],
            "category": event["category"],
            "location": event["location"],
            "event_date": format_display_date(event["event_date"]),
            "guest_count": event["guest_count"],
            "total_budget_inr": event["total_budget"],
            "estimated_total_inr": budget_summary["total_estimated"],
            "remaining_budget_inr": budget_summary["remaining_budget"],
            "event_style": event["event_style"],
            "indoor_outdoor": event["indoor_outdoor"],
            "duration_hours": event["duration_hours"],
            "requirements": event.get("requirements", ""),
            "budget_breakdown": budget_summary["items"],
            "schedule_slots": [
                f"{s.get('phase')}: {s.get('start_time')}–{s.get('end_time')} {s.get('activity')}"
                for s in (event.get("schedule") or [])
            ],
            "venues_count": len(event.get("venues") or []),
            "vendors_count": len(event.get("vendors") or []),
        }

        answer_text = ""
        mode = "Rule-Based Contextual Assistant"

        if llm.is_available():
            system_prompt = (
                "You are EventPilot's AI Event Assistant. Answer the user's question specifically "
                "using the active saved event context provided below. Always format currency in "
                "Indian Rupees (₹). Be practical, structured, and concise. Never fabricate real "
                "business phone numbers, addresses, ratings, or claim vendor availability is verified.\n\n"
                f"ACTIVE EVENT CONTEXT:\n{json.dumps(context_snapshot, ensure_ascii=False)}"
            )
            resp = llm.generate_text(
                system_prompt=system_prompt,
                user_prompt=question,
                history=[{"role": m["role"], "content": m["content"]} for m in history[-6:]],
                temperature=0.4,
            )
            if not resp.used_fallback and resp.content:
                answer_text = resp.content
                mode = f"LLM ({resp.provider}/{resp.model})"

        if not answer_text:
            answer_text = self._rule_based_chat_answer(event, budget_summary, question)

        self.db.add_chat_message(event_id, "assistant", answer_text)
        return {
            "answer": answer_text,
            "mode": mode,
        }

    def _rule_based_chat_answer(
        self,
        event: dict[str, Any],
        budget_summary: dict[str, Any],
        question: str,
    ) -> str:
        """Provide context-grounded quantitative answers when no external LLM API is configured."""
        q_lower = question.lower()
        name = event["name"]
        category = event["category"]
        guests = max(1, int(event["guest_count"]))
        total_budget = float(event["total_budget"])
        est_total = float(budget_summary["total_estimated"])
        items_by_cat = {i["category"]: i for i in budget_summary["items"]}

        header = f"**Context: {name}** ({category} · {guests} guests · Target {format_inr(total_budget)})\n\n"
        footer = (
            "\n\n*Note: Generated using EventPilot's rule-based contextual assistant "
            "(configure an LLM API key in `.env` for open-ended AI reasoning).*"
        )

        # 1. Specific target budget question (e.g. "within ₹30,000" or "under 50000")
        money_match = re.search(r"(?:₹|rs\.?|inr|within|under|for)\s*([\d,]+(?:\.\d+)?)", q_lower)
        if money_match and any(k in q_lower for k in ("within", "under", "budget", "organize", "plan", "cost", "reduce")):
            raw_num = money_match.group(1).replace(",", "")
            try:
                target_amt = float(raw_num)
            except ValueError:
                target_amt = 0.0
            if target_amt >= 1000:
                per_guest = target_amt / guests
                scale = target_amt / est_total if est_total > 0 else 1.0
                lines = [
                    f"To organize **{name}** for **{guests} guests** within **{format_inr(target_amt)}** "
                    f"(~{format_inr(per_guest)} per guest), here is a scaled allocation from your current plan:\n"
                ]
                for item in budget_summary["items"]:
                    adj = round((item["estimated_cost"] * scale) / 50) * 50
                    lines.append(f"- **{item['category']}**: {format_inr(adj)} (down from {format_inr(item['estimated_cost'])})")
                lines.append("\n**Key adjustments to hit this target:**")
                lines.append("1. Use digital WhatsApp invitations and focus decor strictly on the backdrop/entrance.")
                lines.append("2. Negotiate a fixed-menu per-plate catering rate or combo venue+food package.")
                lines.append("3. Trim event duration to 3.5–4 hours to cut venue overtime and AV charges.")
                return header + "\n".join(lines) + footer

        # 2. Guest count change question (e.g. "what if guests increase to 100")
        guest_match = re.search(r"(\d+)\s*(?:guests?|people|attendees|persons?)", q_lower)
        if not guest_match and "guest" in q_lower:
            guest_match = re.search(r"to\s+(\d+)", q_lower)
        if guest_match:
            new_guests = max(1, int(guest_match.group(1)))
            delta = new_guests - guests
            catering_now = float(items_by_cat.get("Catering", {}).get("estimated_cost", 0))
            per_plate = catering_now / guests if guests > 0 else 450.0
            new_catering = round(per_plate * new_guests / 100) * 100
            extra_catering = new_catering - catering_now
            # Venue/seating scales modestly (~30% elasticity)
            venue_now = float(items_by_cat.get("Venue", {}).get("estimated_cost", 0))
            venue_delta = round(venue_now * (delta / guests) * 0.30 / 100) * 100 if delta > 0 else 0
            projected_total = est_total + extra_catering + venue_delta
            gap = projected_total - total_budget

            lines = [
                f"If guest count changes from **{guests}** to **{new_guests}** ({delta:+d} guests):\n",
                f"- **Current Catering Rate**: ~{format_inr(per_plate)}/guest → New Catering estimate: **{format_inr(new_catering)}** ({extra_catering:+,.0f} INR)",
                f"- **Estimated Venue/Seating Adjustment**: {format_inr(venue_delta)}",
                f"- **Projected Total Event Cost**: **{format_inr(projected_total)}** vs Target Budget **{format_inr(total_budget)}**",
            ]
            if gap > 0:
                lines.append(
                    f"- **Budget Impact**: Over budget by **{format_inr(gap)}**. "
                    "Consider optimizing Decoration/Entertainment or trimming starter items to keep per-plate costs controlled."
                )
            else:
                lines.append(
                    f"- **Budget Impact**: Still within budget with **{format_inr(abs(gap))}** buffer remaining."
                )
            lines.append(
                f"- **Logistics Tip**: Verify venue capacity for {new_guests} seated guests and add a second buffet counter if guests exceed 100."
            )
            return header + "\n".join(lines) + footer

        # 3. Catering question
        if "cater" in q_lower or "food" in q_lower or "menu" in q_lower:
            catering_amt = float(items_by_cat.get("Catering", {}).get("estimated_cost", 0))
            per_guest_food = catering_amt / guests
            lean_amt = round(catering_amt * 0.85 / 100) * 100
            return (
                header
                + f"Your current **Catering** allocation is **{format_inr(catering_amt)}** "
                f"(**{format_inr(per_guest_food)}/guest** for {guests} guests).\n\n"
                "**Practical Catering Recommendations:**\n"
                f"- **Optimized Catering Target**: {format_inr(lean_amt)} (~{format_inr(lean_amt / guests)}/guest) saves **{format_inr(catering_amt - lean_amt)}**.\n"
                "- Lock a structured menu (2 starters, 2 main courses, 1 rice/bread combo, 1 dessert, 1 welcome drink) instead of open live counters.\n"
                "- Confirm guaranteed plate count 48 hours before the event and cap buffer plates at 10%.\n"
                "- Compare venue in-house catering vs outside caterer + venue kitchen fee before signing."
                + footer
            )

        # 4. Decoration question
        if "decor" in q_lower or "theme" in q_lower or "stage" in q_lower:
            decor_amt = float(items_by_cat.get("Decoration", {}).get("estimated_cost", 0))
            return (
                header
                + f"Your current **Decoration** allocation is **{format_inr(decor_amt)}** for a "
                f"**{event['event_style']} {event['indoor_outdoor']} {category}**.\n\n"
                "**High-Impact Decoration Ideas Within Budget:**\n"
                "1. **Hero Photo Backdrop (45% of decor budget)**: Custom arch/backdrop with warm fairy lights and event signage.\n"
                "2. **Entrance Welcome Zone (25%)**: Minimalist welcome easel with balloons/seasonal florals.\n"
                "3. **Ambient Lighting & Tables (30%)**: Warm LED uplighting and simple table runners—far cheaper than heavy ceiling draping.\n"
                f"4. Reuse ceremonial/stage floral arrangements near the dining area to maximize your {format_inr(decor_amt)} spend."
                + footer
            )

        # 5. Schedule / affordable timeline question
        if "schedule" in q_lower or "timeline" in q_lower or "time" in q_lower or "hour" in q_lower:
            curr_hours = int(event.get("duration_hours", 5))
            shorter_hours = max(3, curr_hours - 1)
            return (
                header
                + f"Your current schedule covers **{len(event.get('schedule') or [])} slots** across ~**{curr_hours} hours**.\n\n"
                "**How to Make the Schedule More Affordable & Efficient:**\n"
                f"1. **Trim Main Event Duration to {shorter_hours} Hours**: Cuts venue hall overtime, DJ/AV hourly fees, and photographer hours.\n"
                "2. **Daytime Slot (11:00 AM – 03:00 PM)**: Daytime lighting reduces extra decor illumination costs and often gets 15–20% venue discounts.\n"
                "3. **Combine Welcome + Photo Hour**: Overlap welcome drinks with candid photography so you don't pay for an extra idle hour.\n"
                "4. You can regenerate a shorter timeline directly in the **Event Schedule** page."
                + footer
            )

        # 6. General contextual summary & guidance
        top_areas = budget_summary.get("expensive_areas") or []
        top_text = ", ".join(
            f"{a['category']} ({format_inr(a['estimated_cost'])})" for a in top_areas[:3]
        )
        return (
            header
            + f"Here is the live status of your event plan for **{name}** in **{event['location']}** "
            f"on **{format_display_date(event['event_date'])}**:\n\n"
            f"- **Estimated Cost**: {format_inr(est_total)} vs Budget {format_inr(total_budget)} "
            f"({'Over budget' if budget_summary['over_budget'] else 'Within budget'})\n"
            f"- **Top Expense Drivers**: {top_text or 'Not calculated yet'}\n"
            f"- **Saved Venues / Vendors**: {len(event.get('venues') or [])} venue options, {len(event.get('vendors') or [])} vendor options\n"
            f"- **Schedule Items**: {len(event.get('schedule') or [])} planned slots\n\n"
            "You can ask me specific questions like:\n"
            f"- *\"How can I organize this event within {format_inr(max(10000, round(total_budget * 0.7 / 1000) * 1000))}?\"*\n"
            f"- *\"What if the guest count increases to {guests + 40}?\"*\n"
            "- *\"Suggest a better catering budget\"* or *\"Suggest decoration ideas\"*"
            + footer
        )
