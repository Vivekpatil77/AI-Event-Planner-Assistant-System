"""Event Schedule page: dynamic schedule generator, timeline chart, inline editor, and conflict audit."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from services.event_service import EventService
from utils.helpers import (
    detect_schedule_conflicts,
    format_display_date,
    parse_time_to_minutes,
)
from utils.ui_theme import (
    get_palette,
    navigate_to,
    render_empty_state,
    render_event_selector,
    render_page_header,
    style_plotly_figure,
)
from utils.validators import validate_schedule_items


def _render_timeline_chart(schedule: list[dict], theme_name: str) -> None:
    """Render a clean horizontal Plotly timeline bar chart for parsed schedule slots."""
    palette = get_palette(theme_name)
    rows = []
    for item in schedule:
        s_min = parse_time_to_minutes(str(item.get("start_time", "")))
        e_min = parse_time_to_minutes(str(item.get("end_time", "")))
        if s_min is not None and e_min is not None and e_min > s_min:
            rows.append(
                {
                    "activity": str(item.get("activity", "Activity"))[:46],
                    "phase": str(item.get("phase", "Event Day")),
                    "start_hr": s_min / 60.0,
                    "duration_hr": (e_min - s_min) / 60.0,
                    "slot": f"{item.get('start_time')} – {item.get('end_time')}",
                    "owner": str(item.get("owner", "")),
                }
            )
    if not rows:
        return

    # Reverse so earliest activity appears at the top
    rows.reverse()
    colors_map = {
        "Pre-Event Preparation": palette["chart_colors"][6],
        "Event Day": palette["accent"],
    }

    fig = go.Figure()
    for row in rows:
        color = colors_map.get(row["phase"], palette["chart_colors"][1])
        fig.add_trace(
            go.Bar(
                y=[row["activity"]],
                x=[row["duration_hr"]],
                base=[row["start_hr"]],
                orientation="h",
                marker_color=color,
                name=row["phase"],
                showlegend=False,
                text=row["slot"],
                textposition="inside",
                hovertemplate=(
                    f"<b>{row['activity']}</b><br>"
                    f"Phase: {row['phase']}<br>"
                    f"Time: {row['slot']}<br>"
                    f"Owner: {row['owner']}<extra></extra>"
                ),
            )
        )

    min_hr = max(0, int(min(r["start_hr"] for r in rows)))
    max_hr = min(24, int(max(r["start_hr"] + r["duration_hr"] for r in rows)) + 1)
    tick_vals = list(range(min_hr, max_hr + 1))
    tick_text = [
        f"{(h % 12) or 12} {'AM' if h < 12 else 'PM'}" for h in tick_vals
    ]

    fig.update_layout(
        barmode="overlay",
        xaxis=dict(
            title="Time of Day",
            tickvals=tick_vals,
            ticktext=tick_text,
            range=[min_hr - 0.2, max_hr + 0.2],
        ),
        yaxis=dict(title=""),
    )
    height = max(280, min(520, 42 * len(rows) + 80))
    st.plotly_chart(
        style_plotly_figure(fig, theme_name, height=height),
        use_container_width=True,
        config={"displayModeBar": False},
    )


def render_event_schedule(service: EventService, theme_name: str) -> None:
    """Render the Event Schedule Generator & Editor page."""
    events = service.db.list_events()
    render_page_header(
        "Event Schedule & Run-of-Show",
        "Generate dynamic preparation and event-day timelines, detect timing overlaps, edit rows, and save to SQLite.",
    )

    if not events:
        render_empty_state(
            "No Event Selected",
            "Create an event first to generate a tailored run-of-show schedule.",
        )
        if st.button("＋ Create New Event", type="primary", key="sched_empty_create"):
            navigate_to("Create New Event")
        return

    event = render_event_selector(events, key_prefix="schedule_page")
    if event is None:
        return

    event_id = event["id"]
    st.caption(
        f"**{event['name']}** · {event['category']} · {format_display_date(event['event_date'])} · "
        f"{event['guest_count']} guests · {event['indoor_outdoor']}"
    )

    # Dynamic Regenerate Controls
    with st.expander("⚡ Regenerate Dynamic Schedule", expanded=False):
        g1, g2, g3 = st.columns([1.4, 1.2, 1.2], vertical_alignment="bottom")
        with g1:
            start_time_opt = st.selectbox(
                "Main Event Start Time",
                options=[
                    "09:00 AM",
                    "10:00 AM",
                    "11:00 AM",
                    "12:00 PM",
                    "02:00 PM",
                    "04:00 PM",
                    "05:00 PM",
                    "06:00 PM",
                    "07:00 PM",
                ],
                index=2,
                key=f"sched_start_{event_id}",
            )
        with g2:
            dur_opt = st.slider(
                "Main Event Duration (Hours)",
                min_value=2,
                max_value=14,
                value=max(2, min(int(event.get("duration_hours", 5)), 14)),
                key=f"sched_dur_{event_id}",
            )
        with g3:
            if st.button("🔄 Generate Fresh Schedule", type="primary", use_container_width=True, key=f"regen_sched_{event_id}"):
                with st.spinner("Generating tailored event schedule..."):
                    service.regenerate_schedule(
                        event_id,
                        start_time_str=start_time_opt,
                        duration_hours=int(dur_opt),
                    )
                    service.db.update_event_details(event_id, {"duration_hours": int(dur_opt)})
                st.success("New dynamic schedule generated and saved!")
                st.rerun()

    schedule = event.get("schedule") or []
    conflicts = detect_schedule_conflicts(schedule)
    if conflicts:
        st.warning("Schedule Conflict Warning:")
        for c in conflicts:
            st.markdown(f"- {c}")
    elif schedule:
        st.success(f"Timeline verified: {len(schedule)} activities with zero Event Day overlaps.")

    # Visual Timeline Chart
    if schedule:
        st.markdown("<div class='ep-section-title'>Visual Timeline</div>", unsafe_allow_html=True)
        _render_timeline_chart(schedule, theme_name)

    # Editable Schedule Table
    st.markdown("<div class='ep-section-title'>Edit Schedule Items</div>", unsafe_allow_html=True)
    st.caption("Edit cells directly, add new rows at the bottom, or delete rows, then click **Save Schedule**.")

    sched_df = pd.DataFrame(
        schedule
        if schedule
        else [
            {
                "phase": "Event Day",
                "start_time": "10:00 AM",
                "end_time": "11:00 AM",
                "activity": "Guest arrival & welcome",
                "owner": "Event Coordinator",
                "notes": "",
            }
        ]
    )
    # Ensure consistent column order
    for col in ["phase", "start_time", "end_time", "activity", "owner", "notes"]:
        if col not in sched_df.columns:
            sched_df[col] = ""
    sched_df = sched_df[["phase", "start_time", "end_time", "activity", "owner", "notes"]]

    edited_df = st.data_editor(
        sched_df,
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        key=f"sched_editor_{event_id}",
        column_config={
            "phase": st.column_config.SelectboxColumn(
                "Phase",
                options=["Pre-Event Preparation", "Event Day", "Post-Event Wrap-Up"],
                required=True,
            ),
            "start_time": st.column_config.TextColumn(
                "Start Time",
                help="Format: HH:MM AM/PM (e.g., 10:00 AM)",
                required=True,
            ),
            "end_time": st.column_config.TextColumn(
                "End Time",
                help="Format: HH:MM AM/PM (e.g., 11:00 AM)",
                required=True,
            ),
            "activity": st.column_config.TextColumn("Activity / Task Description", required=True, width="large"),
            "owner": st.column_config.TextColumn("Responsible Team / Owner"),
            "notes": st.column_config.TextColumn("Notes", width="medium"),
        },
    )

    save_col, add_col = st.columns([1.3, 2.7])
    with save_col:
        if st.button("💾 Save Schedule Changes", type="primary", use_container_width=True, key=f"save_sched_btn_{event_id}"):
            records = edited_df.fillna("").to_dict(orient="records")
            # Drop completely blank rows added accidentally
            records = [r for r in records if str(r.get("activity", "")).strip()]
            if not records:
                st.error("Please include at least one schedule item before saving.")
                return

            is_valid, errors, validated = validate_schedule_items(records)
            if not is_valid:
                st.error("Please fix these schedule timing/format errors:")
                for err in errors:
                    st.markdown(f"- {err}")
                return

            cleaned = [m.model_dump() for m in validated]
            new_conflicts = service.save_schedule(event_id, cleaned)
            if new_conflicts:
                st.warning("Schedule saved, but overlapping slots were detected:")
                for c in new_conflicts:
                    st.markdown(f"- {c}")
            else:
                st.success("Schedule saved to SQLite with zero conflicts!")
            st.rerun()
