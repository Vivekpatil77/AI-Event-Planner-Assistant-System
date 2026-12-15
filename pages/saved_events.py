"""My Saved Events page: view, open, edit, export PDF, and safely delete persisted SQLite events."""

from __future__ import annotations

from html import escape

import streamlit as st

from config import EVENT_CATEGORIES, EVENT_STYLES, VENUE_PREFERENCES
from services.event_service import EventService
from utils.currency import format_inr
from utils.helpers import format_display_date, is_upcoming_event, parse_iso_date
from utils.ui_theme import (
    badge_html,
    navigate_to,
    render_empty_state,
    render_page_header,
)
from utils.validators import validate_event_input


def render_saved_events(service: EventService, theme_name: str) -> None:
    """Render the Saved Events management view."""
    render_page_header(
        "My Saved Events",
        "All event plans persisted in SQLite. Open, edit details, download PDF proposals, or remove events.",
    )

    events = service.db.list_events(order_by="created_at DESC")

    if not events:
        render_empty_state(
            "No Saved Events Yet",
            "Once you create an event plan, it is automatically stored in SQLite and persists across app restarts.",
        )
        if st.button("＋ Create New Event", type="primary", key="saved_empty_create"):
            navigate_to("Create New Event")
        return

    # Search & filter bar
    f1, f2, f3 = st.columns([2.2, 1.2, 1.0])
    with f1:
        search_q = st.text_input("Search by event name or location", placeholder="Filter events...", key="saved_search")
    with f2:
        cat_filter = st.selectbox("Filter by Category", options=["All Categories"] + EVENT_CATEGORIES, key="saved_cat_filter")
    with f3:
        sort_by = st.selectbox(
            "Sort Order",
            options=["Newest First", "Event Date", "Highest Budget"],
            key="saved_sort",
        )

    filtered = list(events)
    if search_q.strip():
        q = search_q.strip().lower()
        filtered = [
            ev for ev in filtered
            if q in ev["name"].lower() or q in ev["location"].lower()
        ]
    if cat_filter != "All Categories":
        filtered = [ev for ev in filtered if ev["category"] == cat_filter]

    if sort_by == "Event Date":
        filtered.sort(key=lambda e: e["event_date"])
    elif sort_by == "Highest Budget":
        filtered.sort(key=lambda e: float(e["total_budget"]), reverse=True)

    st.caption(f"Showing **{len(filtered)}** of **{len(events)}** saved event(s).")

    for ev in filtered:
        eid = ev["id"]
        upcoming = is_upcoming_event(ev["event_date"])
        over = ev["remaining_budget"] < 0
        created_date = format_display_date(ev["created_at"][:10])

        st.markdown(
            f"""
            <div class="ep-card" style="padding:1rem 1.15rem; margin-bottom:0.5rem;">
                <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:0.75rem; flex-wrap:wrap;">
                    <div>
                        <strong style="font-size:1.05rem;">{escape(ev['name'])}</strong>
                        <span style="margin-left:0.45rem;">
                            {badge_html(ev['category'], 'info')}
                            {badge_html('Upcoming' if upcoming else 'Past', 'success' if upcoming else 'neutral')}
                            {badge_html('Over Budget' if over else 'Within Budget', 'danger' if over else 'success')}
                        </span>
                        <div style="font-size:0.85rem; color:var(--ep-muted); margin-top:0.3rem;">
                            📍 {escape(ev['location'])} · 📅 {escape(format_display_date(ev['event_date']))} ·
                            👥 {ev['guest_count']} guests · 🎨 {escape(ev['event_style'])} ({escape(ev['indoor_outdoor'])})
                        </div>
                    </div>
                    <div style="text-align:right;">
                        <div style="font-size:0.78rem; color:var(--ep-muted);">Target Budget / Est. Spend</div>
                        <div style="font-size:0.98rem; font-weight:700;">
                            {format_inr(ev['total_budget'])} / {format_inr(ev['estimated_total'])}
                        </div>
                        <div style="font-size:0.76rem; color:var(--ep-muted);">Saved on {escape(created_date)}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Action row
        a1, a2, a3, a4, a5 = st.columns([1.1, 1.1, 1.3, 1.1, 1.1])
        with a1:
            if st.button("Open Plan", type="primary", use_container_width=True, key=f"open_ev_{eid}"):
                navigate_to("AI Event Planner", event_id=eid)
        with a2:
            if st.button("Budget", use_container_width=True, key=f"open_bud_{eid}"):
                navigate_to("Budget Planner", event_id=eid)
        with a3:
            try:
                pdf_bytes, pdf_name = service.export_proposal_pdf(eid)
                st.download_button(
                    "📄 PDF Proposal",
                    data=pdf_bytes,
                    file_name=pdf_name,
                    mime="application/pdf",
                    use_container_width=True,
                    key=f"pdf_ev_{eid}",
                )
            except Exception as exc:
                st.error(f"PDF error: {exc}")
        with a4:
            edit_key = f"editing_ev_{eid}"
            if st.button("✏️ Edit", use_container_width=True, key=f"toggle_edit_{eid}"):
                st.session_state[edit_key] = not st.session_state.get(edit_key, False)
                st.session_state[f"confirm_del_{eid}"] = False
        with a5:
            del_key = f"confirm_del_{eid}"
            if st.button("🗑️ Delete", use_container_width=True, key=f"req_del_{eid}"):
                st.session_state[del_key] = not st.session_state.get(del_key, False)
                st.session_state[f"editing_ev_{eid}"] = False

        # Delete confirmation box
        if st.session_state.get(f"confirm_del_{eid}"):
            st.warning(f"Are you sure you want to permanently delete **{ev['name']}** and its chat history?")
            dc1, dc2, _ = st.columns([1.2, 1.0, 3.0])
            with dc1:
                if st.button("Confirm Delete", type="primary", use_container_width=True, key=f"do_del_{eid}"):
                    service.db.delete_event(eid)
                    if st.session_state.get("active_event_id") == eid:
                        st.session_state.pop("active_event_id", None)
                    st.session_state.pop(f"confirm_del_{eid}", None)
                    st.success(f"Deleted '{ev['name']}'.")
                    st.rerun()
            with dc2:
                if st.button("Cancel", use_container_width=True, key=f"cancel_del_{eid}"):
                    st.session_state[f"confirm_del_{eid}"] = False
                    st.rerun()

        # Inline Update Form
        if st.session_state.get(f"editing_ev_{eid}"):
            with st.form(f"edit_event_form_{eid}"):
                st.markdown("**Update Event Details**")
                ec1, ec2 = st.columns(2)
                with ec1:
                    u_name = st.text_input("Event Name", value=ev["name"], key=f"u_name_{eid}")
                    u_loc = st.text_input("Location", value=ev["location"], key=f"u_loc_{eid}")
                    u_guests = st.number_input("Guests", min_value=1, max_value=50000, value=int(ev["guest_count"]), key=f"u_guests_{eid}")
                    u_style = st.selectbox(
                        "Style",
                        options=EVENT_STYLES,
                        index=EVENT_STYLES.index(ev["event_style"]) if ev["event_style"] in EVENT_STYLES else 0,
                        key=f"u_style_{eid}",
                    )
                with ec2:
                    u_cat = st.selectbox(
                        "Category",
                        options=EVENT_CATEGORIES,
                        index=EVENT_CATEGORIES.index(ev["category"]) if ev["category"] in EVENT_CATEGORIES else 0,
                        key=f"u_cat_{eid}",
                    )
                    parsed_dt = parse_iso_date(ev["event_date"])
                    u_date = st.date_input("Event Date", value=parsed_dt, key=f"u_date_{eid}")
                    u_budget = st.number_input("Total Budget (₹)", min_value=1000.0, max_value=1_000_000_000.0, value=float(ev["total_budget"]), step=1000.0, key=f"u_bud_{eid}")
                    u_io = st.selectbox(
                        "Indoor / Outdoor",
                        options=VENUE_PREFERENCES,
                        index=VENUE_PREFERENCES.index(ev["indoor_outdoor"]) if ev["indoor_outdoor"] in VENUE_PREFERENCES else 0,
                        key=f"u_io_{eid}",
                    )
                u_req = st.text_area("Additional Requirements", value=ev.get("requirements", ""), key=f"u_req_{eid}")

                uc1, uc2 = st.columns(2)
                with uc1:
                    save_upd = st.form_submit_button("💾 Save Changes", type="primary", use_container_width=True)
                with uc2:
                    cancel_upd = st.form_submit_button("Cancel", use_container_width=True)

            if cancel_upd:
                st.session_state[f"editing_ev_{eid}"] = False
                st.rerun()

            if save_upd:
                payload = {
                    "name": u_name,
                    "category": u_cat,
                    "location": u_loc,
                    "event_date": u_date,
                    "guest_count": int(u_guests),
                    "total_budget": float(u_budget),
                    "event_style": u_style,
                    "indoor_outdoor": u_io,
                    "duration_hours": int(ev.get("duration_hours", 5)),
                    "requirements": u_req,
                }
                ok, errs, validated = validate_event_input(payload, allow_past_date=True)
                if not ok or validated is None:
                    for err in errs:
                        st.error(err)
                else:
                    upd_dict = validated.model_dump()
                    upd_dict["event_date"] = validated.event_date.isoformat()
                    service.db.update_event_details(eid, upd_dict)
                    # Recalculate budget percentages against updated total budget
                    service.save_budget(eid, ev.get("budget") or [])
                    st.session_state[f"editing_ev_{eid}"] = False
                    st.success(f"Updated '{validated.name}' in SQLite.")
                    st.rerun()

        st.markdown("<div style='height:0.35rem;'></div>", unsafe_allow_html=True)
