"""End-to-end integration tests for LangGraph workflow, EventService, Chat Assistant, and PDF generation."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from database.db import DatabaseManager
from services.event_service import EventService
from utils.helpers import detect_schedule_conflicts


def test_full_end_to_end_birthday_event_lifecycle(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ENABLE_WEATHER_API", "false")
    db = DatabaseManager(db_path=tmp_path / "e2e.db")
    service = EventService(db=db, llm_provider="fallback", places_provider="sample")

    event_input = {
        "name": "Ananya's 22nd Birthday Bash",
        "category": "Birthday",
        "location": "Pune, Maharashtra",
        "event_date": (date.today() + timedelta(days=25)).isoformat(),
        "guest_count": 55,
        "total_budget": 60000.0,
        "event_style": "Modern",
        "indoor_outdoor": "Indoor",
        "duration_hours": 5,
        "requirements": "Custom photo booth and vegetarian catering",
    }

    steps_seen: list[str] = []
    saved = service.create_and_plan_event(
        event_input,
        progress_callback=lambda agent, _msg: steps_seen.append(agent),
    )

    # All 6 specialized agents executed in LangGraph
    assert "Event Manager Agent" in steps_seen
    assert "Budget Planning Agent" in steps_seen
    assert "Venue Research Agent" in steps_seen
    assert "Vendor Planning Agent" in steps_seen
    assert "Schedule Planning Agent" in steps_seen
    assert "Review Agent" in steps_seen

    assert len(saved["budget"]) == 8
    assert saved["estimated_total"] <= 60000.0
    assert len(saved["venues"]) >= 2
    assert len(saved["vendors"]) >= 4
    assert len(saved["schedule"]) >= 6
    assert detect_schedule_conflicts(saved["schedule"]) == []

    # Verify strict transparency (no fabricated live verification when key is unset)
    for venue in saved["venues"]:
        if not venue["is_verified"]:
            assert "Sample Reference" in venue["source_type"]
            assert venue["source_url"].startswith("https://")

    # Test budget optimization
    opt = service.run_budget_optimization(saved["id"])
    assert opt["optimized_total"] < opt["previous_total"]
    updated = service.save_budget(saved["id"], opt["optimized_items"])
    assert updated["estimated_total"] == opt["optimized_total"]

    # Test schedule regeneration
    new_sched = service.regenerate_schedule(saved["id"], start_time_str="04:00 PM", duration_hours=4)
    assert len(new_sched) >= 6
    assert detect_schedule_conflicts(new_sched) == []

    # Test context-aware AI Chat Assistant
    reply1 = service.answer_event_question(saved["id"], "How can I organize this event within ₹30,000?")
    assert "₹30,000" in reply1["answer"]
    assert "Ananya's 22nd Birthday Bash" in reply1["answer"]

    reply2 = service.answer_event_question(saved["id"], "What if the guest count increases to 100?")
    assert "100" in reply2["answer"]

    # Test PDF export produces valid non-empty PDF bytes
    pdf_bytes, filename = service.export_proposal_pdf(saved["id"])
    assert filename.endswith(".pdf")
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 4000

    # Test restart persistence
    db_restarted = DatabaseManager(db_path=tmp_path / "e2e.db")
    persisted = db_restarted.get_event(saved["id"])
    assert persisted is not None
    assert persisted["name"] == "Ananya's 22nd Birthday Bash"
    assert len(db_restarted.get_chat_messages(saved["id"])) == 4
