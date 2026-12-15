"""Unit tests for SQLite persistence, CRUD, chat history, settings, and dashboard metrics."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from database.db import DatabaseManager


def _sample_event_payload(name: str = "Riya's Birthday", budget: float = 60000.0) -> dict:
    return {
        "name": name,
        "category": "Birthday",
        "location": "Pune",
        "event_date": (date.today() + timedelta(days=20)).isoformat(),
        "guest_count": 50,
        "total_budget": budget,
        "event_style": "Modern",
        "indoor_outdoor": "Indoor",
        "duration_hours": 4,
        "requirements": "Veg buffet",
    }


def test_event_crud_and_persistence_across_restart(tmp_path: Path) -> None:
    db_file = tmp_path / "test_eventpilot.db"
    db1 = DatabaseManager(db_path=db_file)

    plan = {
        "plan_summary": {"executive_summary": "Great birthday plan"},
        "budget": [{"category": "Venue", "estimated_cost": 15000, "percentage": 25.0, "notes": "Hall"}],
        "venues": [{"name": "Sample Option 1", "is_verified": False}],
        "vendors": [{"category": "Catering", "name": "Sample Caterer", "is_verified": False}],
        "schedule": [
            {
                "phase": "Event Day",
                "start_time": "11:00 AM",
                "end_time": "12:00 PM",
                "activity": "Welcome",
                "owner": "Host",
                "notes": "",
            }
        ],
        "ai_suggestions": ["Use digital invites."],
    }

    event_id = db1.create_event(_sample_event_payload(), plan)
    assert event_id > 0

    # Simulate full application restart with a fresh DatabaseManager instance
    db2 = DatabaseManager(db_path=db_file)
    reloaded = db2.get_event(event_id)
    assert reloaded is not None
    assert reloaded["name"] == "Riya's Birthday"
    assert reloaded["estimated_total"] == 15000.0
    assert reloaded["remaining_budget"] == 45000.0
    assert len(reloaded["schedule"]) == 1

    # Update details
    assert db2.update_event_details(event_id, {"guest_count": 80, "total_budget": 80000.0}) is True
    updated = db2.get_event(event_id)
    assert updated is not None
    assert updated["guest_count"] == 80
    assert updated["total_budget"] == 80000.0

    # Chat persistence
    db2.add_chat_message(event_id, "user", "What if guests increase to 100?")
    db2.add_chat_message(event_id, "assistant", "Catering scales proportionally.")
    msgs = db2.get_chat_messages(event_id)
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"

    # Settings persistence
    db2.set_setting("theme", "Dark")
    assert db2.get_setting("theme") == "Dark"

    # Delete cascades chat messages
    assert db2.delete_event(event_id) is True
    assert db2.get_event(event_id) is None
    assert db2.get_chat_messages(event_id) == []


def test_dashboard_metrics_match_database(tmp_path: Path) -> None:
    db = DatabaseManager(db_path=tmp_path / "metrics.db")
    assert db.get_dashboard_metrics()["total_events"] == 0

    db.create_event(_sample_event_payload("Event A", 50000.0), {})
    db.create_event(_sample_event_payload("Event B", 150000.0), {})
    metrics = db.get_dashboard_metrics()
    assert metrics["total_events"] == 2
    assert metrics["upcoming_events"] == 2
    assert metrics["total_planned_budget"] == 200000.0
    assert metrics["avg_budget_per_event"] == 100000.0
    assert metrics["category_counts"]["Birthday"] == 2
