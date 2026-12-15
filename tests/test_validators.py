"""Unit tests for Pydantic event, budget, and schedule validators & conflict detection."""

from __future__ import annotations

from datetime import date, timedelta

from utils.helpers import detect_schedule_conflicts, parse_time_to_minutes
from utils.validators import validate_event_input, validate_schedule_items


def test_valid_event_input_passes() -> None:
    data = {
        "name": "Annual Tech Summit",
        "category": "Conference",
        "location": "Bengaluru",
        "event_date": date.today() + timedelta(days=15),
        "guest_count": 120,
        "total_budget": 250000,
        "event_style": "Modern",
        "indoor_outdoor": "Indoor",
        "duration_hours": 6,
        "requirements": "High-speed Wi-Fi and stage microphones",
    }
    ok, errors, model = validate_event_input(data)
    assert ok is True
    assert errors == []
    assert model is not None
    assert model.guest_count == 120


def test_invalid_inputs_rejected() -> None:
    # Past date, negative budget, zero guests, blank name
    bad_data = {
        "name": " ",
        "category": "Birthday",
        "location": "",
        "event_date": date.today() - timedelta(days=5),
        "guest_count": 0,
        "total_budget": -5000,
        "event_style": "Modern",
        "indoor_outdoor": "Indoor",
    }
    ok, errors, model = validate_event_input(bad_data)
    assert ok is False
    assert model is None
    assert len(errors) >= 3


def test_past_date_rejected_when_disallowed() -> None:
    past_data = {
        "name": "Past Birthday",
        "category": "Birthday",
        "location": "Mumbai",
        "event_date": date.today() - timedelta(days=2),
        "guest_count": 30,
        "total_budget": 30000,
        "event_style": "Budget-friendly",
        "indoor_outdoor": "Indoor",
    }
    ok, errors, _ = validate_event_input(past_data, allow_past_date=False)
    assert ok is False
    assert any("past" in e.lower() for e in errors)


def test_schedule_validation_and_conflict_detection() -> None:
    assert parse_time_to_minutes("10:30 AM") == 630
    assert parse_time_to_minutes("02:15 PM") == 855
    assert parse_time_to_minutes("invalid") is None

    overlapping = [
        {
            "phase": "Event Day",
            "start_time": "12:00 PM",
            "end_time": "01:30 PM",
            "activity": "Welcome & Games",
            "owner": "Emcee",
            "notes": "",
        },
        {
            "phase": "Event Day",
            "start_time": "01:00 PM",
            "end_time": "02:00 PM",
            "activity": "Main Lunch",
            "owner": "Caterer",
            "notes": "",
        },
    ]
    conflicts = detect_schedule_conflicts(overlapping)
    assert len(conflicts) == 1
    assert "overlap" in conflicts[0].lower()

    # Invalid reversed time range rejected by validator
    bad_sched = [
        {
            "phase": "Event Day",
            "start_time": "03:00 PM",
            "end_time": "02:00 PM",
            "activity": "Reversed Slot",
            "owner": "Host",
            "notes": "",
        }
    ]
    ok, errors, _ = validate_schedule_items(bad_sched)
    assert ok is False
    assert len(errors) == 1
