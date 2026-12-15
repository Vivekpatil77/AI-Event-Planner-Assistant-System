"""Create New Event page: validated event form that triggers the LangGraph workflow."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from config import (
    DEFAULT_DURATION_BY_CATEGORY,
    EVENT_CATEGORIES,
    EVENT_STYLES,
    VENUE_PREFERENCES,
    get_api_status,
)
from services.event_service import EventService
from utils.currency import format_inr
from utils.ui_theme import navigate_to, render_page_header
from utils.validators import validate_event_input


def render_create_event(service: EventService, theme_name: str) -> None:
    """Render the Create New Event form and invoke the multi-agent planning pipeline."""
    api_status = get_api_status(service.db.get_setting("llm_provider"))
    badge = (
        f"LLM Ready: {api_status['llm_provider'].upper()}"
        if api_status["llm_configured"]
        else "Rule-Based Fallback Mode"
    )
    render_page_header(
        "Create New Event",
        "Enter your event requirements to run EventPilot's 6-agent LangGraph planning workflow.",
        badge_text=badge,
        badge_tone="success" if api_status["llm_configured"] else "warning",
    )

    if not api_status["llm_configured"]:
        st.info(
            "No LLM API key is currently configured. EventPilot will generate a complete, "
            "structured plan using its clearly labeled rule-based fallback engine. "
            "You can configure an API key anytime in `.env` (see **Settings**)."
        )

    default_date = date.today() + timedelta(days=30)

    with st.form("create_event_form", clear_on_submit=False):
        st.markdown("<div class='ep-section-title'>Core Event Details</div>", unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        with c1:
            event_name = st.text_input(
                "Event Name *",
                placeholder="e.g., Riya's 21st Birthday Party, TechFest 2026, Annual Summit",
                max_chars=120,
            )
            event_location = st.text_input(
                "Event Location (City / Area) *",
                placeholder="e.g., Pune, Bengaluru, Mumbai, Jaipur",
                max_chars=120,
            )
            guest_count = st.number_input(
                "Number of Guests *",
                min_value=0,
                max_value=50000,
                value=60,
                step=5,
                help="Must be greater than 0.",
            )
            event_style = st.selectbox(
                "Preferred Event Style *",
                options=EVENT_STYLES,
                index=EVENT_STYLES.index("Modern"),
            )

        with c2:
            event_category = st.selectbox(
                "Event Category *",
                options=EVENT_CATEGORIES,
                index=0,
            )
            event_date = st.date_input(
                "Event Date *",
                value=default_date,
                help="Select today or a future date.",
            )
            total_budget = st.number_input(
                "Total Budget (INR ₹) *",
                min_value=-10000.0,
                max_value=1_000_000_000.0,
                value=75000.0,
                step=5000.0,
                help="Enter your total target budget in Indian Rupees (must be positive).",
            )
            indoor_outdoor = st.selectbox(
                "Indoor or Outdoor Preference *",
                options=VENUE_PREFERENCES,
                index=0,
            )

        default_dur = DEFAULT_DURATION_BY_CATEGORY.get(event_category, 5)
        d1, d2 = st.columns([1, 2])
        with d1:
            duration_hours = st.slider(
                "Estimated Event Duration (Hours)",
                min_value=2,
                max_value=16,
                value=default_dur,
                help="Used by the Schedule Planning Agent to pace event-day activities.",
            )
        with d2:
            if guest_count > 0 and total_budget > 0:
                per_guest = total_budget / guest_count
                st.markdown(
                    f"""
                    <div class="ep-card" style="margin-top:0.5rem; padding:0.75rem 1rem;">
                        <div style="font-size:0.78rem; color:var(--ep-muted); text-transform:uppercase; font-weight:600;">
                            Quick Budget Preview
                        </div>
                        <div style="font-size:0.95rem; margin-top:0.2rem;">
                            Total: <strong>{format_inr(total_budget)}</strong> ·
                            Approx. <strong>{format_inr(per_guest)} / guest</strong> for {int(guest_count)} guests
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        requirements = st.text_area(
            "Additional Requirements & Preferences (Optional)",
            placeholder=(
                "e.g., Vegetarian buffet, kids play corner, live acoustic music, "
                "wheelchair accessibility, custom photo booth, rain backup..."
            ),
            height=95,
            max_chars=2000,
        )

        st.markdown("<div style='height:0.35rem;'></div>", unsafe_allow_html=True)
        submitted = st.form_submit_button(
            "✨ Generate My Event Plan",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        raw_payload = {
            "name": event_name,
            "category": event_category,
            "location": event_location,
            "event_date": event_date,
            "guest_count": int(guest_count),
            "total_budget": float(total_budget),
            "event_style": event_style,
            "indoor_outdoor": indoor_outdoor,
            "duration_hours": int(duration_hours),
            "requirements": requirements,
        }

        is_valid, errors, validated = validate_event_input(raw_payload, allow_past_date=False)
        if not is_valid or validated is None:
            st.error("Please fix the following input issues before generating your plan:")
            for err in errors:
                st.markdown(f"- {err}")
            return

        event_dict = validated.model_dump()
        event_dict["event_date"] = validated.event_date.isoformat()

        try:
            with st.status("Running EventPilot LangGraph Multi-Agent Workflow...", expanded=True) as status_box:
                def on_progress(agent_name: str, detail: str) -> None:
                    status_box.write(f"**{agent_name}**: {detail}")

                saved_event = service.create_and_plan_event(
                    event_dict,
                    progress_callback=on_progress,
                )
                status_box.update(
                    label="Event plan generated and saved to SQLite!",
                    state="complete",
                    expanded=False,
                )

            st.session_state["active_event_id"] = saved_event["id"]
            st.session_state["just_created_event_name"] = saved_event["name"]
            navigate_to("AI Event Planner", event_id=saved_event["id"])
        except Exception as exc:
            st.error(f"Could not generate event plan: {exc}")
