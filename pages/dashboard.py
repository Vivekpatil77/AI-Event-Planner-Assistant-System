"""Dashboard page: live SQLite KPIs, category & budget charts, and recent events."""

from __future__ import annotations

from html import escape

import pandas as pd
import plotly.express as px
import streamlit as st

from services.event_service import EventService
from utils.currency import format_inr, format_inr_compact
from utils.helpers import format_display_date, is_upcoming_event
from utils.ui_theme import (
    badge_html,
    get_palette,
    navigate_to,
    render_empty_state,
    render_kpi_card,
    render_page_header,
    style_plotly_figure,
)


def render_dashboard(service: EventService, theme_name: str) -> None:
    """Render the main EventPilot dashboard backed by live SQLite data."""
    metrics = service.db.get_dashboard_metrics()
    palette = get_palette(theme_name)

    header_col, cta_col = st.columns([4, 1.3], vertical_alignment="center")
    with header_col:
        render_page_header(
            "Event Planning Dashboard",
            "Live portfolio overview of your saved events, budgets, and AI-generated plans.",
        )
    with cta_col:
        if st.button("＋ Create New Event", type="primary", use_container_width=True, key="dash_create_btn"):
            navigate_to("Create New Event")

    # KPI Row (live database figures)
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "Total Events Created",
            str(metrics["total_events"]),
            subtext="Persisted in SQLite",
        )
    with k2:
        render_kpi_card(
            "Upcoming Events",
            str(metrics["upcoming_events"]),
            subtext="Scheduled today or later",
            tone="success" if metrics["upcoming_events"] > 0 else "",
        )
    with k3:
        render_kpi_card(
            "Total Planned Budget",
            format_inr(metrics["total_planned_budget"]),
            subtext=f"Est. spend: {format_inr_compact(metrics['total_estimated_cost'])}",
        )
    with k4:
        render_kpi_card(
            "Average Budget / Event",
            format_inr(metrics["avg_budget_per_event"]),
            subtext="Across all saved events",
        )

    st.markdown("<div style='height: 0.85rem;'></div>", unsafe_allow_html=True)

    # Empty state when database has no events yet
    if metrics["total_events"] == 0:
        render_empty_state(
            "No Event Plans Yet",
            "Create your first event to run EventPilot's 6-agent LangGraph workflow — "
            "including 8-category budget planning, venue & vendor research, timeline generation, and PDF proposal export.",
        )
        c_left, c_mid1, c_mid2, c_right = st.columns([1.2, 1.4, 1.4, 1.2])
        with c_mid1:
            if st.button("Create Your First Event", type="primary", use_container_width=True, key="empty_create_btn"):
                navigate_to("Create New Event")
        with c_mid2:
            if st.button("Load Sample Birthday Event", type="secondary", use_container_width=True, key="empty_sample_btn"):
                with st.spinner("Generating clearly labeled sample birthday event plan..."):
                    sample = service.create_sample_birthday_event()
                st.success(f"Created sample event: {sample['name']}")
                navigate_to("AI Event Planner", event_id=sample["id"])
        return

    # Charts Row
    chart_col1, chart_col2 = st.columns(2)
    with chart_col1:
        st.markdown("<div class='ep-section-title'>Event Category Distribution</div>", unsafe_allow_html=True)
        cat_df = pd.DataFrame(
            [
                {"Category": cat, "Events": count}
                for cat, count in metrics["category_counts"].items()
            ]
        )
        fig_cat = px.pie(
            cat_df,
            names="Category",
            values="Events",
            hole=0.52,
            color_discrete_sequence=palette["chart_colors"],
        )
        fig_cat.update_traces(
            textposition="inside",
            textinfo="percent+label",
            hovertemplate="<b>%{label}</b><br>Events: %{value} (%{percent})<extra></extra>",
        )
        fig_cat = style_plotly_figure(fig_cat, theme_name, height=330)
        st.plotly_chart(fig_cat, use_container_width=True, config={"displayModeBar": False})

    with chart_col2:
        st.markdown("<div class='ep-section-title'>Planned Budget Distribution by Category (₹)</div>", unsafe_allow_html=True)
        bud_df = pd.DataFrame(
            [
                {
                    "Category": cat,
                    "Planned Budget": amount,
                    "Label": format_inr_compact(amount),
                }
                for cat, amount in metrics["category_budgets"].items()
            ]
        ).sort_values("Planned Budget", ascending=False)
        fig_bud = px.bar(
            bud_df,
            x="Category",
            y="Planned Budget",
            text="Label",
            color="Category",
            color_discrete_sequence=palette["chart_colors"],
        )
        fig_bud.update_traces(
            textposition="outside",
            hovertemplate="<b>%{x}</b><br>Budget: ₹%{y:,.0f}<extra></extra>",
        )
        fig_bud.update_layout(showlegend=False, xaxis_title="", yaxis_title="INR (₹)")
        fig_bud = style_plotly_figure(fig_bud, theme_name, height=330)
        st.plotly_chart(fig_bud, use_container_width=True, config={"displayModeBar": False})

    # Recent Event Plans
    st.markdown("<div class='ep-section-title'>Recent Event Plans</div>", unsafe_allow_html=True)
    for ev in metrics["recent_events"]:
        upcoming = is_upcoming_event(ev["event_date"])
        over = ev["remaining_budget"] < 0
        status_pill = badge_html("Upcoming" if upcoming else "Past Date", "success" if upcoming else "neutral")
        budget_pill = badge_html(
            "Over Budget" if over else "Within Budget",
            "danger" if over else "info",
        )

        col_info, col_budget, col_act = st.columns([3.5, 1.8, 1.2], vertical_alignment="center")
        with col_info:
            st.markdown(
                f"""
                <div class="ep-card" style="margin-bottom:0.45rem; padding:0.85rem 1rem;">
                    <div style="display:flex; align-items:center; gap:0.5rem; flex-wrap:wrap;">
                        <strong style="font-size:0.98rem;">{escape(ev['name'])}</strong>
                        {status_pill} {budget_pill}
                    </div>
                    <div style="font-size:0.84rem; color:var(--ep-muted); margin-top:0.25rem;">
                        {escape(ev['category'])} · {escape(ev['location'])} · {escape(format_display_date(ev['event_date']))} · {ev['guest_count']} guests · {escape(ev['event_style'])}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with col_budget:
            st.markdown(
                f"<div style='font-size:0.82rem; color:var(--ep-muted);'>Target / Estimated</div>"
                f"<div style='font-size:0.95rem; font-weight:600;'>{format_inr(ev['total_budget'])} / {format_inr(ev['estimated_total'])}</div>",
                unsafe_allow_html=True,
            )
        with col_act:
            if st.button("Open Plan", key=f"dash_open_{ev['id']}", use_container_width=True):
                navigate_to("AI Event Planner", event_id=ev["id"])
