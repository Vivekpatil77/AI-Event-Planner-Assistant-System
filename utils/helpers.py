"""General helper utilities for dates, times, schedule conflicts, and JSON extraction."""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from typing import Any


_TIME_12H_RE = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*([AaPp][Mm])\s*$")
_TIME_24H_RE = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*$")


def parse_time_to_minutes(time_str: str) -> int | None:
    """Parse '10:30 AM' or '14:30' into minutes since midnight (0-1439)."""
    if not isinstance(time_str, str):
        return None
    text = time_str.strip()

    match_12 = _TIME_12H_RE.match(text)
    if match_12:
        hour = int(match_12.group(1))
        minute = int(match_12.group(2))
        meridiem = match_12.group(3).upper()
        if not (1 <= hour <= 12 and 0 <= minute <= 59):
            return None
        if meridiem == "AM":
            hour = 0 if hour == 12 else hour
        else:
            hour = 12 if hour == 12 else hour + 12
        return hour * 60 + minute

    match_24 = _TIME_24H_RE.match(text)
    if match_24:
        hour = int(match_24.group(1))
        minute = int(match_24.group(2))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return None
        return hour * 60 + minute

    return None


def minutes_to_12h(total_minutes: int) -> str:
    """Convert minutes since midnight into formatted 12-hour time like '02:30 PM'."""
    clamped = total_minutes % (24 * 60)
    hour_24 = clamped // 60
    minute = clamped % 60
    meridiem = "AM" if hour_24 < 12 else "PM"
    hour_12 = hour_24 % 12
    if hour_12 == 0:
        hour_12 = 12
    return f"{hour_12:02d}:{minute:02d} {meridiem}"


def detect_schedule_conflicts(schedule_items: list[dict[str, Any]]) -> list[str]:
    """Detect overlapping time slots within the same schedule phase or invalid intervals."""
    conflicts: list[str] = []
    by_phase: dict[str, list[tuple[int, int, str, str, str]]] = {}

    for idx, item in enumerate(schedule_items, start=1):
        phase = str(item.get("phase", "Event Day")).strip() or "Event Day"
        start_str = str(item.get("start_time", "")).strip()
        end_str = str(item.get("end_time", "")).strip()
        activity = str(item.get("activity", f"Task {idx}")).strip()

        start_m = parse_time_to_minutes(start_str)
        end_m = parse_time_to_minutes(end_str)
        if start_m is None or end_m is None:
            conflicts.append(
                f"Invalid time format in '{activity}' ({start_str} - {end_str})."
            )
            continue
        if end_m <= start_m:
            conflicts.append(
                f"'{activity}' ends before or at its start time ({start_str} - {end_str})."
            )
            continue
        by_phase.setdefault(phase, []).append((start_m, end_m, start_str, end_str, activity))

    for phase, entries in by_phase.items():
        # Only detect overlaps for same-day timed phases (e.g. Event Day, Pre-Event Setup)
        # Preparation items spanning days before the event can run in parallel if labeled differently,
        # so we check exact overlaps within Event Day and any timed same-day block.
        if phase.lower().startswith("pre-event") or phase.lower() == "preparation":
            continue
        entries.sort(key=lambda x: x[0])
        for i in range(len(entries) - 1):
            curr = entries[i]
            nxt = entries[i + 1]
            if nxt[0] < curr[1]:
                conflicts.append(
                    f"Schedule overlap in {phase}: '{curr[4]}' ({curr[2]}–{curr[3]}) "
                    f"overlaps with '{nxt[4]}' ({nxt[2]}–{nxt[3]})."
                )

    return conflicts


def extract_json_from_text(text: str) -> Any:
    """Safely extract and parse JSON from raw LLM output (handles markdown fences)."""
    if not text or not isinstance(text, str):
        raise ValueError("Empty text provided for JSON extraction.")

    cleaned = text.strip()
    # Strip markdown code fences if present
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, flags=re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Fallback: locate outermost JSON object or array
    obj_start = cleaned.find("{")
    obj_end = cleaned.rfind("}")
    arr_start = cleaned.find("[")
    arr_end = cleaned.rfind("]")

    candidates: list[str] = []
    if obj_start != -1 and obj_end > obj_start:
        candidates.append(cleaned[obj_start : obj_end + 1])
    if arr_start != -1 and arr_end > arr_start:
        candidates.append(cleaned[arr_start : arr_end + 1])

    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue

    raise ValueError("Could not parse valid JSON from model response.")


def parse_iso_date(date_value: str | date | datetime) -> date | None:
    """Safely parse ISO date string into a date object."""
    if isinstance(date_value, datetime):
        return date_value.date()
    if isinstance(date_value, date):
        return date_value
    if isinstance(date_value, str):
        try:
            return date.fromisoformat(date_value.strip()[:10])
        except ValueError:
            return None
    return None


def format_display_date(date_value: str | date | datetime) -> str:
    """Format a date into a clean readable string like '18 Jan 2027'."""
    parsed = parse_iso_date(date_value)
    if parsed is None:
        return str(date_value)
    return parsed.strftime("%d %b %Y")


def is_upcoming_event(date_value: str | date | datetime) -> bool:
    """Return True if the event date is today or in the future."""
    parsed = parse_iso_date(date_value)
    if parsed is None:
        return False
    return parsed >= date.today()


def days_until_event(date_value: str | date | datetime) -> int | None:
    """Return integer days from today until the event date."""
    parsed = parse_iso_date(date_value)
    if parsed is None:
        return None
    return (parsed - date.today()).days
