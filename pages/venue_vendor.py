"""Venue & Vendor Research page with Google Places API integration and transparent sample fallback."""

from __future__ import annotations

from html import escape
from typing import Any

import streamlit as st

from config import (
    EVENT_CATEGORIES,
    EVENT_STYLES,
    VENDOR_CATEGORIES,
    VENUE_PREFERENCES,
    get_api_status,
)
from services.event_service import EventService
from services.places_service import AVAILABILITY_DISCLAIMER
from utils.currency import format_inr
from utils.ui_theme import (
    badge_html,
    render_event_selector,
    render_page_header,
)


def _render_result_card(item: dict[str, Any], is_venue: bool = True) -> None:
    is_verified = bool(item.get("is_verified", False))
    source_type = str(item.get("source_type") or ("Verified (Google Places API)" if is_verified else "Sample Reference"))
    tone = "success" if is_verified else "warning"

    rating_html = ""
    if is_verified and item.get("rating") is not None:
        rc = item.get("rating_count")
        rc_str = f" ({rc} reviews)" if rc else ""
        rating_html = f" · ★ {item['rating']}{rc_str}"

    subtitle_label = item.get("venue_type") if is_venue else item.get("category")
    extra_line = item.get("capacity_guidance", "") if is_venue else ""

    st.markdown(
        f"""
        <div class="ep-card" style="padding:0.95rem 1.1rem;">
            <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:0.75rem; flex-wrap:wrap;">
                <div>
                    <strong style="font-size:1rem;">{escape(str(item.get('name', 'Option')))}</strong>
                    <div style="font-size:0.82rem; color:var(--ep-muted); margin-top:0.15rem;">
                        {escape(str(subtitle_label or ''))}{escape(rating_html)}
                    </div>
                </div>
                {badge_html(source_type, tone)}
            </div>
            <div style="font-size:0.85rem; color:var(--ep-muted); margin-top:0.45rem;">
                📍 {escape(str(item.get('location', '')))}
            </div>
            <div style="font-size:0.88rem; margin-top:0.45rem; line-height:1.45;">
                {escape(str(item.get('suitability', '')))}
            </div>
            <div style="font-size:0.82rem; color:var(--ep-muted); margin-top:0.4rem;">
                {escape(str(item.get('estimated_budget_fit', '')))}
                {(' · ' + escape(str(extra_line))) if extra_line else ''}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    links = []
    if item.get("source_url"):
        if is_verified and "openstreetmap.org" in str(item["source_url"]):
            link_label = "View on OpenStreetMap ↗"
        elif is_verified:
            link_label = "View on Google Maps ↗"
        else:
            link_label = "Search real local listings on Google Maps ↗"
        links.append(f"[{link_label}]({item['source_url']})")
    if item.get("website_url"):
        links.append(f"[Official Website ↗]({item['website_url']})")
    if links:
        st.markdown("  &nbsp;|&nbsp;  ".join(links))


def render_venue_vendor(service: EventService, theme_name: str) -> None:
    """Render the Venue & Vendor Research page."""
    places_pref = service.db.get_setting("places_provider")
    api_status = get_api_status(override_places_provider=places_pref)
    eff_places = api_status["effective_places_provider"]

    if eff_places == "google":
        header_badge, badge_tone = "Google Places API Active", "success"
    elif eff_places == "openstreetmap":
        header_badge, badge_tone = "OpenStreetMap Free API Active (No Key Needed)", "success"
    else:
        header_badge, badge_tone = "Sample Reference Mode", "warning"

    render_page_header(
        "Venue & Vendor Research",
        "Discover suitable venues, caterers, decorators, photographers, and entertainment options with transparent sourcing.",
        badge_text=header_badge,
        badge_tone=badge_tone,
    )

    if eff_places == "openstreetmap":
        st.info(
            "**Free Live API Active:** Using **OpenStreetMap (Nominatim + Overpass API)** — 100% free with no API key required. "
            "If a specialized vendor category isn't tagged locally in OpenStreetMap (or when offline), EventPilot safely "
            "falls back to clearly labeled **Sample Reference** archetypes with real Google Maps search links."
        )
    elif eff_places == "sample":
        st.info(
            "**Transparency Notice:** Sample Reference Mode is selected in Settings. "
            "EventPilot never fabricates real business names, phone numbers, addresses, or vendor quotes. "
            "Switch to **OpenStreetMap (Free)** or configure `GOOGLE_MAPS_API_KEY` in Settings for live listings."
        )

    events = service.db.list_events()
    active_event = render_event_selector(events, key_prefix="vv_page") if events else None

    # Default search parameters derived from active event (or sensible standalone defaults)
    default_loc = active_event["location"] if active_event else "Pune, Maharashtra"
    default_cat = active_event["category"] if active_event else "Birthday"
    default_guests = int(active_event["guest_count"]) if active_event else 60
    default_budget = float(active_event["total_budget"]) if active_event else 75000.0
    default_style = active_event["event_style"] if active_event else "Modern"
    default_io = active_event["indoor_outdoor"] if active_event else "Indoor"

    # Extract category budgets from active event if available
    budget_map: dict[str, float] = {}
    if active_event:
        for b in active_event.get("budget") or []:
            budget_map[str(b.get("category"))] = float(b.get("estimated_cost", 0) or 0)

    with st.expander("🔎 Research Filters & Parameters", expanded=True):
        f1, f2, f3 = st.columns(3)
        with f1:
            search_location = st.text_input("Location (City / Area)", value=default_loc, key="vv_loc")
            search_style = st.selectbox(
                "Event Style",
                options=EVENT_STYLES,
                index=EVENT_STYLES.index(default_style) if default_style in EVENT_STYLES else 0,
                key="vv_style",
            )
        with f2:
            search_category = st.selectbox(
                "Event Category",
                options=EVENT_CATEGORIES,
                index=EVENT_CATEGORIES.index(default_cat) if default_cat in EVENT_CATEGORIES else 0,
                key="vv_cat",
            )
            search_io = st.selectbox(
                "Indoor / Outdoor",
                options=VENUE_PREFERENCES,
                index=VENUE_PREFERENCES.index(default_io) if default_io in VENUE_PREFERENCES else 0,
                key="vv_io",
            )
        with f3:
            search_guests = st.number_input("Guest Count", min_value=1, max_value=50000, value=default_guests, step=5, key="vv_guests")
            search_budget = st.number_input("Total Event Budget (₹)", min_value=1000.0, max_value=1_000_000_000.0, value=default_budget, step=5000.0, key="vv_budget")

    tab_venues, tab_vendors, tab_saved = st.tabs(
        ["🏛️ Venues", "🤝 Vendors (Catering, Decor, Photo, Entertainment)", "📌 Saved in Active Event"]
    )

    with tab_venues:
        venue_target = budget_map.get("Venue", search_budget * 0.25)
        st.caption(f"Target Venue Allocation: **{format_inr(venue_target)}** · {AVAILABILITY_DISCLAIMER}")

        if st.button("🔎 Search Venues", type="primary", key="run_venue_search"):
            with st.spinner(f"Researching venues in {search_location}..."):
                st.session_state["vv_venue_results"] = service.research_venues(
                    location=search_location,
                    event_category=search_category,
                    guest_count=int(search_guests),
                    venue_budget=venue_target,
                    indoor_outdoor=search_io,
                    event_style=search_style,
                )

        venue_res = st.session_state.get("vv_venue_results")
        if venue_res is None:
            # Show current event's venues if present, else run initial safe preview
            if active_event and active_event.get("venues"):
                saved_are_sample = not any(v.get("is_verified") for v in active_event["venues"])
                msg = (active_event.get("plan_summary") or {}).get(
                    "venue_source_status",
                    "Showing saved venue recommendations for the active event.",
                )
                if saved_are_sample and eff_places in ("openstreetmap", "google"):
                    msg = (
                        "Showing older saved sample venues for this event. "
                        "Click '🔎 Search Venues' above to fetch live listings now!"
                    )
                venue_res = {
                    "items": active_event["venues"],
                    "is_live_api": not saved_are_sample,
                    "status_message": msg,
                }
            else:
                venue_res = service.research_venues(
                    location=search_location,
                    event_category=search_category,
                    guest_count=int(search_guests),
                    venue_budget=venue_target,
                    indoor_outdoor=search_io,
                    event_style=search_style,
                )

        st.caption(venue_res.get("status_message", ""))
        for item in venue_res.get("items", []):
            _render_result_card(item, is_venue=True)

        if active_event and venue_res.get("items"):
            if st.button("💾 Save These Venues to Active Event", key="save_venues_btn"):
                service.db.update_event_venues_vendors(active_event["id"], venues=venue_res["items"])
                st.success(f"Saved {len(venue_res['items'])} venue options to '{active_event['name']}'.")

    with tab_vendors:
        v_sel_col, v_btn_col = st.columns([2.2, 1.0], vertical_alignment="bottom")
        with v_sel_col:
            selected_vendor_cat = st.selectbox(
                "Vendor Service Category",
                options=VENDOR_CATEGORIES,
                index=0,
                key="vv_vendor_cat_select",
            )
        with v_btn_col:
            run_vendor_btn = st.button("🔎 Search Vendors", type="primary", use_container_width=True, key="run_vendor_search")

        cat_budget = budget_map.get(selected_vendor_cat, search_budget * 0.15)
        st.caption(
            f"Target {selected_vendor_cat} Allocation: **{format_inr(cat_budget)}** · {AVAILABILITY_DISCLAIMER}"
        )

        cache_key = f"vv_vendor_results_{selected_vendor_cat}"
        if run_vendor_btn or cache_key not in st.session_state:
            with st.spinner(f"Researching {selected_vendor_cat.lower()} options in {search_location}..."):
                st.session_state[cache_key] = service.research_vendors(
                    location=search_location,
                    event_category=search_category,
                    vendor_category=selected_vendor_cat,
                    guest_count=int(search_guests),
                    category_budget=cat_budget,
                    event_style=search_style,
                )

        vendor_res = st.session_state.get(cache_key) or {"items": [], "status_message": ""}
        st.caption(vendor_res.get("status_message", ""))
        for item in vendor_res.get("items", []):
            _render_result_card(item, is_venue=False)

        if active_event and vendor_res.get("items"):
            if st.button(f"💾 Add {selected_vendor_cat} Options to Active Event", key=f"save_vnd_{selected_vendor_cat}"):
                existing = [
                    v for v in (active_event.get("vendors") or [])
                    if v.get("category") != selected_vendor_cat
                ]
                merged = existing + vendor_res["items"]
                service.db.update_event_venues_vendors(active_event["id"], vendors=merged)
                st.success(f"Updated {selected_vendor_cat} recommendations for '{active_event['name']}'.")

    with tab_saved:
        if not active_event:
            st.info("Create or select a saved event to view its shortlisted venues and vendors.")
        else:
            st.markdown("<div class='ep-section-title'>Saved Venues</div>", unsafe_allow_html=True)
            for v in active_event.get("venues") or []:
                _render_result_card(v, is_venue=True)
            if not active_event.get("venues"):
                st.caption("No venues saved yet for this event.")

            st.divider()
            st.markdown("<div class='ep-section-title'>Saved Vendors</div>", unsafe_allow_html=True)
            for vnd in active_event.get("vendors") or []:
                _render_result_card(vnd, is_venue=False)
            if not active_event.get("vendors"):
                st.caption("No vendors saved yet for this event.")
