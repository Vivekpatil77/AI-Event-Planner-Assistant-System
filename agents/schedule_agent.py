"""Schedule Planning Agent: generates dynamic, conflict-free preparation & event-day timelines."""

from __future__ import annotations

import json
from typing import Any

from agents.state import EventPlannerState
from services.llm_service import LLMService
from utils.helpers import (
    detect_schedule_conflicts,
    minutes_to_12h,
    parse_time_to_minutes,
)

# Default event-day start times in minutes from midnight
_DEFAULT_START_MINUTES = {
    "Birthday": 11 * 60,          # 11:00 AM
    "Wedding": 10 * 60,           # 10:00 AM
    "Corporate": 9 * 60 + 30,     # 09:30 AM
    "Anniversary": 17 * 60,       # 05:00 PM
    "College Festival": 9 * 60,   # 09:00 AM
    "Conference": 9 * 60,         # 09:00 AM
    "Other": 10 * 60,             # 10:00 AM
}


def generate_rule_based_schedule(
    event: dict[str, Any],
    start_time_str: str | None = None,
    duration_hours: int | None = None,
) -> list[dict[str, Any]]:
    """Build a dynamic, non-overlapping schedule tailored to category, guests, duration, and notes."""
    category = str(event.get("category", "Other"))
    guests = max(1, int(event.get("guest_count", 50)))
    total_hours = max(2, min(int(duration_hours or event.get("duration_hours", 5)), 16))
    indoor_outdoor = str(event.get("indoor_outdoor", "Indoor"))
    requirements = str(event.get("requirements", "")).strip()
    req_lower = requirements.lower()

    parsed_start = parse_time_to_minutes(start_time_str) if start_time_str else None
    event_start = parsed_start if parsed_start is not None else _DEFAULT_START_MINUTES.get(category, 10 * 60)

    # Setup starts 2 hours prior to main event guest arrival
    setup_start = max(6 * 60, event_start - 120)

    prep_items: list[dict[str, Any]] = [
        {
            "phase": "Pre-Event Preparation",
            "start_time": minutes_to_12h(setup_start),
            "end_time": minutes_to_12h(setup_start + 60),
            "activity": f"Venue handover, seating layout & {indoor_outdoor.lower()} readiness check",
            "owner": "Venue Manager",
            "notes": "Verify power backup, lighting, restrooms, and weather backup if outdoor.",
        },
        {
            "phase": "Pre-Event Preparation",
            "start_time": minutes_to_12h(setup_start + 60),
            "end_time": minutes_to_12h(event_start),
            "activity": "Decoration installation, AV soundcheck & caterer staging",
            "owner": "Decor & Production Lead",
            "notes": f"Final walkthrough for {guests} guests before doors open.",
        },
    ]

    # Category-specific Event-Day blocks expressed as (proportion_of_duration, activity, owner, notes)
    arrival_note = (
        f"Operate 2 registration/welcome desks to smoothly onboard {guests} guests."
        if guests >= 120
        else f"Greet {guests} guests with welcome refreshments and photo corner."
    )

    templates: dict[str, list[tuple[float, str, str, str]]] = {
        "Birthday": [
            (0.14, "Guest arrival & welcome refreshments", "Host / Coordinator", arrival_note),
            (0.16, "Ice-breaker games & interactive welcome activities", "Emcee / Entertainment", "Keep guests engaged while late arrivals settle in."),
            (0.22, "Cake-cutting ceremony, wishes & main celebration", "Host & Photographer", "Coordinate spotlight, music cue, and family photos."),
            (0.24, "Main dining & catering service", "Catering Lead", f"Buffet service planned for {guests} guests."),
            (0.14, "Music, dance floor & candid group photography", "DJ & Photographer", "Capture group portraits and highlight reel."),
            (0.10, "Return favors, thank-you note & event wrap-up", "Event Coordinator", "Distribute favors and complete vendor sign-off."),
        ],
        "Wedding": [
            (0.12, "Guest welcome, refreshments & family reception", "Hospitality Team", arrival_note),
            (0.14, "Procession / ceremonial entry & rituals preparation", "Wedding Planner", "Coordinate floral entry, dhol/music, and priest/officiant."),
            (0.26, "Main wedding ceremony & vows", "Officiant & Coordinator", "Ensure clear microphone audio and unobstructed photography."),
            (0.14, "Couple portraits & family stage photography", "Photography Team", "Follow pre-agreed family shot list to prevent bottlenecks."),
            (0.22, "Grand wedding banquet & dessert service", "Catering Lead", f"Manage dual-sided buffet queues for {guests} guests."),
            (0.12, "Sangeet / dance celebration & farewell send-off", "Entertainment & Host", "Closing toast and coordinated guest departures."),
        ],
        "Corporate": [
            (0.14, "Attendee check-in, badge pickup & morning tea", "Registration Desk", arrival_note),
            (0.16, "Welcome address & leadership keynote", "Program Host", "Confirm presentation clicker and lapel mics."),
            (0.22, "Core sessions / product showcase & panel Q&A", "Moderator & AV Team", "Keep speakers on time with 5-minute cue cards."),
            (0.20, "Networking lunch & refreshments", "Catering Lead", "Label vegetarian, vegan, and allergen-friendly dishes clearly."),
            (0.18, "Interactive workshop / awards & recognition", "Event Coordinator", "Prepare certificates/trophies backstage beforehand."),
            (0.10, "Closing remarks, group photo & checkout", "Program Host", "Share digital feedback form QR code."),
        ],
        "Anniversary": [
            (0.15, "Guest arrival, welcome drinks & memory wall viewing", "Host / Coordinator", arrival_note),
            (0.15, "Welcome toast & milestone photo slideshow", "Emcee & AV Team", "Test video/audio playback 30 minutes prior."),
            (0.22, "Anniversary cake cutting, speeches & tribute", "Host & Photographer", "Seat close family near center stage."),
            (0.24, "Celebratory dinner & dessert service", "Catering Lead", "Coordinate live music at conversational volume during dinner."),
            (0.14, "Couple dance, music & portrait photography", "Entertainment & Photo", "Capture milestone portraits with guests."),
            (0.10, "Thank-you note, parting gifts & conclusion", "Event Coordinator", "Oversee smooth departure and venue clearance."),
        ],
        "College Festival": [
            (0.12, "Student registration, pass verification & crowd entry", "Volunteer Committee", arrival_note),
            (0.13, "Inauguration ceremony & chief guest address", "Student Council", "Keep speeches concise to maintain crowd energy."),
            (0.25, "Inter-college competitions, stalls & technical/cultural rounds", "Event Leads", "Run parallel judges' scoring sheets."),
            (0.15, "Food court peak service & sponsor showcase", "Hospitality & Logistics", "Ensure hydration stations and waste bins are staffed."),
            (0.23, "Main stage showcase, DJ / live band performance", "Production & Security", "Enforce stage barricades and sound curfew rules."),
            (0.12, "Prize distribution, vote of thanks & safe dispersal", "Faculty & Volunteers", "Coordinate security clearance and campus exit."),
        ],
        "Conference": [
            (0.14, "Delegate registration, kit distribution & coffee", "Registration Team", arrival_note),
            (0.16, "Opening keynote & conference theme overview", "Conference Chair", "Record keynote session for post-event archive."),
            (0.22, "Track 1 & Track 2 technical talks / panel discussions", "Session Moderators", "Reserve 10 minutes per session for audience Q&A."),
            (0.18, "Networking lunch & exhibition booth visits", "Catering & Exhibitors", "Provide standing tables to encourage mingling."),
            (0.20, "Fireside chat, demos & closing keynote", "AV & Stage Manager", "Verify live demo internet/backup slides."),
            (0.10, "Awards, closing summary & certificate dispatch", "Organizing Team", "Wrap up on schedule and clear venue equipment."),
        ],
        "Other": [
            (0.15, "Guest arrival & welcome refreshments", "Event Coordinator", arrival_note),
            (0.15, "Opening welcome & introduction", "Host / Emcee", "Outline event flow and key highlights."),
            (0.28, "Main event program & core activities", "Program Lead", "Keep pacing smooth and aligned with guest expectations."),
            (0.20, "Catering & dining service", "Catering Lead", f"Serve {guests} guests efficiently with clear signage."),
            (0.12, "Photography, entertainment & social mingling", "Media & Entertainment", "Capture candid moments and group shots."),
            (0.10, "Closing remarks & event wrap-up", "Event Coordinator", "Final walkthrough and vendor settlement."),
        ],
    }

    blocks = list(templates.get(category, templates["Other"]))
    total_minutes = total_hours * 60

    # Customize activity text if user specified notable requirements
    if "live band" in req_lower or "acoustic" in req_lower:
        blocks[-2] = (
            blocks[-2][0],
            "Live band / acoustic performance & photography",
            "Entertainment & AV",
            "Incorporate requested live music setup with soundcheck.",
        )
    elif "photo booth" in req_lower:
        blocks[1] = (
            blocks[1][0],
            f"{blocks[1][1]} & themed photo booth opening",
            blocks[1][2],
            "Open the requested photo booth early for maximum guest usage.",
        )

    event_day_items: list[dict[str, Any]] = []
    cursor = event_start
    allocated = 0

    for idx, (weight, activity, owner, notes) in enumerate(blocks):
        if idx == len(blocks) - 1:
            block_min = max(15, total_minutes - allocated)
        else:
            # Round to clean 15-minute increments
            raw_min = total_minutes * weight
            block_min = max(15, int(round(raw_min / 15.0) * 15))
            allocated += block_min

        end_cursor = cursor + block_min
        event_day_items.append(
            {
                "phase": "Event Day",
                "start_time": minutes_to_12h(cursor),
                "end_time": minutes_to_12h(end_cursor),
                "activity": activity,
                "owner": owner,
                "notes": notes,
            }
        )
        cursor = end_cursor

    return prep_items + event_day_items


def resolve_schedule_conflicts(schedule_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sequentially shift overlapping Event Day slots so the timeline is strictly conflict-free."""
    prep: list[dict[str, Any]] = []
    event_day: list[tuple[int, int, dict[str, Any]]] = []

    for item in schedule_items:
        phase = str(item.get("phase", "Event Day")).strip() or "Event Day"
        s_min = parse_time_to_minutes(str(item.get("start_time", "")))
        e_min = parse_time_to_minutes(str(item.get("end_time", "")))
        if s_min is None:
            s_min = 10 * 60
        if e_min is None or e_min <= s_min:
            e_min = s_min + 45

        cleaned = {
            "phase": phase,
            "start_time": minutes_to_12h(s_min),
            "end_time": minutes_to_12h(e_min),
            "activity": str(item.get("activity", "Scheduled Activity")).strip() or "Scheduled Activity",
            "owner": str(item.get("owner", "Event Coordinator")).strip() or "Event Coordinator",
            "notes": str(item.get("notes", "")).strip(),
        }
        if phase.lower().startswith("pre-event") or phase.lower() == "preparation":
            prep.append(cleaned)
        else:
            event_day.append((s_min, e_min - s_min, cleaned))

    event_day.sort(key=lambda x: x[0])
    fixed_day: list[dict[str, Any]] = []
    last_end: int | None = None
    for start_m, duration_m, entry in event_day:
        adj_start = start_m if (last_end is None or start_m >= last_end) else last_end
        adj_end = adj_start + max(15, duration_m)
        entry["start_time"] = minutes_to_12h(adj_start)
        entry["end_time"] = minutes_to_12h(adj_end)
        fixed_day.append(entry)
        last_end = adj_end

    return prep + fixed_day


def run_schedule_agent(
    state: EventPlannerState,
    llm_service: LLMService,
) -> dict[str, Any]:
    """LangGraph node: generate a structured preparation + event-day schedule."""
    ev = state["event_input"]
    trace = list(state.get("workflow_trace") or [])
    fallback_reasons = list(state.get("fallback_reasons") or [])
    used_llm = bool(state.get("used_llm", False))

    schedule: list[dict[str, Any]] | None = None
    mode = "Rule-Based Fallback"

    if llm_service.is_available():
        system_prompt = (
            "You are the Schedule Planning Agent in EventPilot. Generate a practical, conflict-free "
            "event schedule including 2 'Pre-Event Preparation' items and 5-7 'Event Day' items. "
            "Return ONLY valid JSON: {'schedule': [{'phase': 'Pre-Event Preparation' or 'Event Day', "
            "'start_time': 'HH:MM AM/PM', 'end_time': 'HH:MM AM/PM', 'activity': str, 'owner': str, 'notes': str}]}. "
            "Ensure Event Day times do not overlap and fit the requested duration."
        )
        user_prompt = json.dumps(
            {"event": ev, "brief": state.get("event_brief", {})},
            ensure_ascii=False,
        )
        resp = llm_service.generate_json(system_prompt, user_prompt, temperature=0.3)
        if not resp.used_fallback and isinstance(resp.parsed_json, dict):
            raw_sched = resp.parsed_json.get("schedule")
            if isinstance(raw_sched, list) and len(raw_sched) >= 4:
                cleaned = []
                for item in raw_sched:
                    if isinstance(item, dict) and item.get("activity") and item.get("start_time") and item.get("end_time"):
                        cleaned.append(
                            {
                                "phase": str(item.get("phase", "Event Day")).strip(),
                                "start_time": str(item["start_time"]).strip(),
                                "end_time": str(item["end_time"]).strip(),
                                "activity": str(item["activity"]).strip(),
                                "owner": str(item.get("owner", "Event Coordinator")).strip(),
                                "notes": str(item.get("notes", "")).strip(),
                            }
                        )
                if len(cleaned) >= 4:
                    schedule = cleaned
                    used_llm = True
                    mode = f"LLM ({resp.provider}/{resp.model})"
        elif resp.error:
            fallback_reasons.append(f"Schedule Agent: {resp.error}")

    if not schedule:
        schedule = generate_rule_based_schedule(ev)

    conflicts = detect_schedule_conflicts(schedule)
    trace.append(
        {
            "agent": "Schedule Planning Agent",
            "status": "completed",
            "mode": mode,
            "detail": f"Created {len(schedule)} timeline items ({len(conflicts)} conflict(s) detected pre-review).",
        }
    )

    return {
        "schedule": schedule,
        "workflow_trace": trace,
        "used_llm": used_llm,
        "fallback_reasons": fallback_reasons,
    }
