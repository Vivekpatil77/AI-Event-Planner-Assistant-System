"""EventPilot — AI-Powered Event Planning Agent (Streamlit Entrypoint)."""

from __future__ import annotations

from html import escape

import streamlit as st

from config import APP_NAME, APP_TAGLINE, APP_VERSION, THEMES, get_api_status
from database.db import DatabaseError, DatabaseManager
from pages.ai_planner import render_ai_planner
from pages.budget_planner import render_budget_planner
from pages.create_event import render_create_event
from pages.dashboard import render_dashboard
from pages.event_schedule import render_event_schedule
from pages.saved_events import render_saved_events
from pages.settings import render_settings
from pages.venue_vendor import render_venue_vendor
from services.event_service import EventService
from utils.helpers import format_display_date
from utils.ui_theme import apply_theme, badge_html

NAV_ITEMS: list[tuple[str, str]] = [
    ("Dashboard", "📊"),
    ("Create New Event", "✨"),
    ("AI Event Planner", "🤖"),
    ("Budget Planner", "💰"),
    ("Venue & Vendor Research", "📍"),
    ("Event Schedule", "🗓️"),
    ("My Saved Events", "📁"),
    ("Settings", "⚙️"),
]


def _get_service() -> EventService:
    """Return a cached DatabaseManager + EventService instance."""
    if "event_service" not in st.session_state:
        db = DatabaseManager()
        st.session_state["event_service"] = EventService(db=db)
    return st.session_state["event_service"]


def _init_session_state(service: EventService) -> str:
    """Initialize navigation, active event, and persisted theme preference."""
    if "current_page" not in st.session_state:
        st.session_state["current_page"] = "Dashboard"

    if "theme" not in st.session_state:
        saved_theme = service.db.get_setting("theme", "Light")
        st.session_state["theme"] = saved_theme if saved_theme in THEMES else "Light"

    return str(st.session_state["theme"])


def _render_sidebar(service: EventService, current_page: str) -> None:
    """Render the modern SaaS sidebar navigation and status footer."""
    with st.sidebar:
        st.markdown(
            f"""
            <div class="ep-sidebar-brand">
                <div class="ep-sidebar-brand-title">🧭 {escape(APP_NAME)}</div>
                <div class="ep-sidebar-brand-sub">{escape(APP_TAGLINE)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        for page_name, icon in NAV_ITEMS:
            is_active = page_name == current_page
            if st.button(
                f"{icon}  {page_name}",
                key=f"nav_{page_name}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                if not is_active:
                    st.session_state["current_page"] = page_name
                    st.rerun()

        # Active Event Summary Card in Sidebar
        active_id = st.session_state.get("active_event_id")
        active_ev = service.db.get_event(active_id) if active_id is not None else None
        if active_ev is not None:
            st.markdown(
                f"""
                <div class="ep-sidebar-meta">
                    <div style="font-size:0.7rem; text-transform:uppercase; font-weight:600; color:var(--ep-muted); letter-spacing:0.04em;">
                        Active Event
                    </div>
                    <div style="font-weight:600; margin-top:0.2rem;">{escape(active_ev['name'])}</div>
                    <div style="font-size:0.76rem; color:var(--ep-muted); margin-top:0.1rem;">
                        {escape(active_ev['category'])} · {escape(format_display_date(active_ev['event_date']))}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        # Transparent Engine & API Status
        provider_pref = service.db.get_setting("llm_provider")
        places_pref = service.db.get_setting("places_provider")
        api_status = get_api_status(provider_pref, places_pref)
        llm_badge = (
            badge_html(f"LLM: {api_status['llm_provider'].upper()}", "success")
            if api_status["llm_configured"]
            else badge_html("LLM: Fallback Mode", "warning")
        )
        eff_places = api_status["effective_places_provider"]
        if eff_places == "google":
            places_badge = badge_html("Places: Google Live", "success")
        elif eff_places == "openstreetmap":
            places_badge = badge_html("Places: OSM Free", "success")
        else:
            places_badge = badge_html("Places: Sample", "neutral")
        st.markdown(
            f"""
            <div class="ep-sidebar-meta">
                <div style="display:flex; flex-wrap:wrap; gap:0.35rem; margin-bottom:0.35rem;">
                    {llm_badge} {places_badge}
                </div>
                <div style="font-size:0.73rem; color:var(--ep-muted);">
                    {escape(APP_NAME)} v{escape(APP_VERSION)} · LangGraph + SQLite
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def main() -> None:
    st.set_page_config(
        page_title=f"{APP_NAME} — {APP_TAGLINE}",
        page_icon="🧭",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    try:
        service = _get_service()
        theme_name = _init_session_state(service)
    except DatabaseError as exc:
        st.error(f"Database initialization error: {exc}")
        st.stop()
        return

    apply_theme(theme_name)
    current_page = str(st.session_state.get("current_page", "Dashboard"))
    _render_sidebar(service, current_page)

    page_router = {
        "Dashboard": render_dashboard,
        "Create New Event": render_create_event,
        "AI Event Planner": render_ai_planner,
        "Budget Planner": render_budget_planner,
        "Venue & Vendor Research": render_venue_vendor,
        "Event Schedule": render_event_schedule,
        "My Saved Events": render_saved_events,
        "Settings": render_settings,
    }

    renderer = page_router.get(current_page, render_dashboard)
    try:
        renderer(service, theme_name)
    except DatabaseError as exc:
        st.error(f"A database error occurred: {exc}")
    except Exception as exc:
        st.error(f"An unexpected error occurred while rendering '{current_page}': {exc}")


if __name__ == "__main__":
    main()
