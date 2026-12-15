"""Streamlit AppTest end-to-end UI tests exercising all 8 sidebar pages and persistence."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest


def _new_app(db_path: Path, monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.setenv("EVENTPILOT_DB_PATH", str(db_path))
    monkeypatch.setenv("LLM_PROVIDER", "fallback")
    monkeypatch.setenv("PLACES_PROVIDER", "sample")
    monkeypatch.setenv("ENABLE_WEATHER_API", "false")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("HUGGINGFACE_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)
    app_path = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=30)
    at.run()
    assert not at.exception, f"App raised exception on load: {at.exception}"
    return at


def _click_sidebar_nav(at: AppTest, page_name: str) -> None:
    btn = at.sidebar.button(key=f"nav_{page_name}")
    btn.click().run()
    assert not at.exception, f"Exception navigating to {page_name}: {at.exception}"


def test_all_eight_pages_birthday_flow_and_restart_persistence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_file = tmp_path / "ui_e2e.db"
    at = _new_app(db_file, monkeypatch)

    # 1. Dashboard empty state renders cleanly
    assert at.session_state["current_page"] == "Dashboard"

    # 2. Navigate to Create New Event & test invalid inputs
    _click_sidebar_nav(at, "Create New Event")
    assert at.session_state["current_page"] == "Create New Event"

    # Submit blank / invalid input (guest_count = 0, negative budget, past date)
    at.text_input[0].set_value("")
    at.text_input[1].set_value("")
    at.number_input[0].set_value(0)
    at.number_input[1].set_value(-5000.0)
    at.date_input[0].set_value(date.today() - timedelta(days=3))
    at.button[0]  # verify sidebar buttons exist
    # Submit form via form submit button
    submit_btn = [b for b in at.button if "Generate My Event Plan" in b.label][0]
    submit_btn.click().run()
    assert not at.exception
    assert len(at.error) >= 1, "Expected validation error for invalid inputs"

    # 3. Now submit a valid Birthday event
    at.text_input[0].set_value("Kabir's 24th Birthday Party")
    at.text_input[1].set_value("Pune, Maharashtra")
    at.number_input[0].set_value(60)
    at.number_input[1].set_value(75000.0)
    at.date_input[0].set_value(date.today() + timedelta(days=20))
    at.text_area[0].set_value("Vegetarian menu, photo booth, and acoustic music.")
    submit_btn = [b for b in at.button if "Generate My Event Plan" in b.label][0]
    submit_btn.click().run()
    assert not at.exception
    assert at.session_state["current_page"] == "AI Event Planner"
    event_id = at.session_state["active_event_id"]
    assert event_id is not None

    # 4. Budget Planner: check charts & run Optimize My Budget
    _click_sidebar_nav(at, "Budget Planner")
    opt_btn = [b for b in at.button if "Optimize My Budget" in b.label][0]
    opt_btn.click().run()
    assert not at.exception
    apply_btn = at.button(key=f"apply_opt_{event_id}")
    apply_btn.click().run()
    assert not at.exception

    # 5. Venue & Vendor Research
    _click_sidebar_nav(at, "Venue & Vendor Research")
    at.button(key="run_venue_search").click().run()
    assert not at.exception

    # 6. Event Schedule: regenerate schedule
    _click_sidebar_nav(at, "Event Schedule")
    at.button(key=f"regen_sched_{event_id}").click().run()
    assert not at.exception

    # 7. My Saved Events
    _click_sidebar_nav(at, "My Saved Events")
    assert not at.exception

    # 8. Settings: switch theme to Dark & Neutral Professional
    _click_sidebar_nav(at, "Settings")
    at.radio(key="settings_theme_radio").set_value("Dark").run()
    assert not at.exception
    assert at.session_state["theme"] == "Dark"
    at.radio(key="settings_theme_radio").set_value("Neutral Professional").run()
    assert not at.exception
    assert at.session_state["theme"] == "Neutral Professional"

    # 9. Simulate full Streamlit restart and verify SQLite data & theme persist
    at_restarted = _new_app(db_file, monkeypatch)
    assert at_restarted.session_state["theme"] == "Neutral Professional"
    _click_sidebar_nav(at_restarted, "My Saved Events")
    assert not at_restarted.exception
    # Confirm open button for the saved birthday event exists after restart
    open_btn = at_restarted.button(key=f"open_ev_{event_id}")
    open_btn.click().run()
    assert not at_restarted.exception
    assert at_restarted.session_state["current_page"] == "AI Event Planner"
    assert at_restarted.session_state["active_event_id"] == event_id
