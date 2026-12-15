"""AI Event Planner page: LangGraph output viewer, agent trace, PDF export, and context-aware AI Chat."""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from services.event_service import EventService
from utils.currency import format_inr
from utils.helpers import format_display_date
from utils.ui_theme import (
    badge_html,
    navigate_to,
    render_empty_state,
    render_event_selector,
    render_kpi_card,
    render_page_header,
)


def render_ai_planner(service: EventService, theme_name: str) -> None:
    """Display the active event's complete AI-generated plan and context-aware assistant."""
    events = service.db.list_events()
    render_page_header(
        "AI Event Planner & Assistant",
        "Inspect outputs from all 6 LangGraph agents, review audits, export PDF proposals, and ask event-specific follow-up questions.",
    )

    if st.session_state.get("just_created_event_name"):
        created_name = st.session_state.pop("just_created_event_name")
        st.success(f"Event plan for **{created_name}** was generated and saved to SQLite.")

    if not events:
        render_empty_state(
            "No Event Selected",
            "Create a new event first to run the LangGraph multi-agent workflow and unlock the AI Event Assistant.",
        )
        if st.button("＋ Create New Event", type="primary", key="ai_empty_create"):
            navigate_to("Create New Event")
        return

    event = render_event_selector(events, key_prefix="ai_planner")
    if event is None:
        return

    plan_summary = event.get("plan_summary") or {}
    used_llm = bool(plan_summary.get("used_llm", False))
    mode_label = plan_summary.get(
        "generation_mode_label",
        "Rule-Based Fallback Mode",
    )
    budget_summary = service.get_budget_summary(event)
    review = plan_summary.get("review") or {}
    brief = plan_summary.get("event_brief") or {}

    # Action toolbar
    b1, b2, b3, b4 = st.columns([2.2, 1.1, 1.2, 1.3], vertical_alignment="center")
    with b1:
        st.markdown(
            f"{badge_html(mode_label, 'success' if used_llm else 'warning')} "
            f"{badge_html(event['event_style'], 'info')} "
            f"{badge_html(event['indoor_outdoor'], 'neutral')}",
            unsafe_allow_html=True,
        )
    with b2:
        if st.button("🔄 Regenerate Plan", use_container_width=True, key="regen_plan_btn"):
            try:
                with st.status("Re-running LangGraph agents...", expanded=True) as status_box:
                    def on_step(agent_name: str, msg: str) -> None:
                        status_box.write(f"**{agent_name}**: {msg}")

                    service.regenerate_event_plan(event["id"], progress_callback=on_step)
                    status_box.update(label="Plan regenerated and saved!", state="complete", expanded=False)
                st.rerun()
            except Exception as exc:
                st.error(f"Regeneration failed: {exc}")
    with b3:
        if st.button("💰 Open Budget", use_container_width=True, key="jump_budget_btn"):
            navigate_to("Budget Planner", event_id=event["id"])
    with b4:
        try:
            pdf_bytes, pdf_name = service.export_proposal_pdf(event["id"])
            st.download_button(
                "📄 Download PDF",
                data=pdf_bytes,
                file_name=pdf_name,
                mime="application/pdf",
                type="primary",
                use_container_width=True,
                key=f"ai_pdf_dl_{event['id']}",
            )
        except Exception as exc:
            st.error(f"PDF export error: {exc}")

    # Summary KPIs
    st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "Event Date & Scale",
            format_display_date(event["event_date"]),
            subtext=f"{event['guest_count']} guests · {brief.get('scale_tier', event['category'])}",
        )
    with k2:
        render_kpi_card(
            "Target Budget",
            format_inr(event["total_budget"]),
            subtext=f"~{format_inr(event['total_budget'] / max(event['guest_count'], 1))}/guest",
        )
    with k3:
        render_kpi_card(
            "Estimated Cost",
            format_inr(budget_summary["total_estimated"]),
            subtext=f"{budget_summary['utilization_pct']:.1f}% of budget",
            tone="danger" if budget_summary["over_budget"] else "success",
        )
    with k4:
        rem = budget_summary["remaining_budget"]
        render_kpi_card(
            "Remaining Buffer" if rem >= 0 else "Over Budget By",
            format_inr(abs(rem)),
            subtext="Review passed" if review.get("passed_review", not budget_summary["over_budget"]) else "Needs attention",
            tone="danger" if rem < 0 else "success",
        )

    st.markdown("<div style='height:0.75rem;'></div>", unsafe_allow_html=True)

    # Tabs: Full Plan | Review & Agent Trace | AI Chat Assistant
    tab_plan, tab_review, tab_chat = st.tabs(
        ["📋 Complete Event Plan", "🔍 Review Agent & Workflow Trace", "💬 EventPilot AI Chat Assistant"]
    )

    with tab_plan:
        # Executive Summary
        exec_summary = plan_summary.get("executive_summary") or brief.get("executive_summary") or ""
        if exec_summary:
            st.markdown(
                f"""
                <div class="ep-card">
                    <div style="font-size:0.8rem; text-transform:uppercase; font-weight:600; color:var(--ep-muted); margin-bottom:0.35rem;">
                        Event Manager Executive Brief
                    </div>
                    <div style="font-size:0.95rem; line-height:1.55;">{escape(exec_summary)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        # Free Open-Meteo Weather Outlook Card
        weather = brief.get("weather") or {}
        if weather:
            if weather.get("is_live"):
                t_max = weather.get("temp_max_c")
                t_min = weather.get("temp_min_c")
                temp_str = f"{t_min:.0f}°C – {t_max:.0f}°C" if (t_min is not None and t_max is not None) else "N/A"
                rain_pct = weather.get("rain_probability_pct", 0)
                st.markdown(
                    f"""
                    <div class="ep-card" style="padding:0.85rem 1.05rem;">
                        <div style="display:flex; justify-content:space-between; align-items:center; gap:0.5rem; flex-wrap:wrap;">
                            <strong>🌦️ Event-Date Weather Outlook ({escape(str(weather.get('resolved_location', event['location'])))})</strong>
                            {badge_html(str(weather.get('source_type', 'Open-Meteo Free API')), 'success')}
                        </div>
                        <div style="font-size:0.88rem; margin-top:0.35rem;">
                            <strong>{escape(str(weather.get('condition', '')))}</strong> · Temp: <strong>{escape(temp_str)}</strong> · Rain chance: <strong>{rain_pct}%</strong>
                        </div>
                        <div style="font-size:0.84rem; color:var(--ep-muted); margin-top:0.25rem;">
                            {escape(str(weather.get('advisory', '')))}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            elif weather.get("status_message"):
                st.caption(f"🌦️ Weather (Open-Meteo Free API): {weather['status_message']}")

        p_col1, p_col2 = st.columns(2)
        with p_col1:
            st.markdown("<div class='ep-section-title'>Key Priorities</div>", unsafe_allow_html=True)
            for item in brief.get("priorities") or ["Confirm venue capacity and core vendor quotes."]:
                st.markdown(f"- {item}")
        with p_col2:
            st.markdown("<div class='ep-section-title'>Key Risk Factors</div>", unsafe_allow_html=True)
            for risk in brief.get("risk_factors") or ["Confirm written vendor inclusions and GST."]:
                st.markdown(f"- {risk}")

        st.divider()

        # Budget Snapshot
        st.markdown("<div class='ep-section-title'>Budget Breakdown Snapshot</div>", unsafe_allow_html=True)
        if budget_summary["items"]:
            bdf = pd.DataFrame(
                [
                    {
                        "Category": i["category"],
                        "Estimated Cost": format_inr(i["estimated_cost"]),
                        "% of Budget": f"{i['percentage']:.1f}%",
                        "Notes": i["notes"],
                    }
                    for i in budget_summary["items"]
                ]
            )
            st.dataframe(bdf, use_container_width=True, hide_index=True)

        # Venues & Vendors Preview
        v_col1, v_col2 = st.columns(2)
        with v_col1:
            st.markdown("<div class='ep-section-title'>Venue Recommendations</div>", unsafe_allow_html=True)
            venues = event.get("venues") or []
            if venues:
                for v in venues[:3]:
                    tone = "success" if v.get("is_verified") else "warning"
                    st.markdown(
                        f"""
                        <div class="ep-card" style="padding:0.85rem 1rem;">
                            <div style="display:flex; justify-content:space-between; gap:0.5rem; align-items:flex-start;">
                                <strong>{escape(str(v.get('name', 'Venue')))}</strong>
                                {badge_html(v.get('source_type', 'Sample Reference'), tone)}
                            </div>
                            <div style="font-size:0.83rem; color:var(--ep-muted); margin-top:0.25rem;">
                                {escape(str(v.get('location', '')))}
                            </div>
                            <div style="font-size:0.86rem; margin-top:0.35rem;">
                                {escape(str(v.get('suitability', '')))}
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if v.get("source_url"):
                        st.markdown(f"[Open source / Google Maps link ↗]({v['source_url']})")
            else:
                st.caption("No venues saved yet. Open Venue & Vendor Research to explore options.")

        with v_col2:
            st.markdown("<div class='ep-section-title'>Vendor Highlights</div>", unsafe_allow_html=True)
            vendors = event.get("vendors") or []
            if vendors:
                for vnd in vendors[:4]:
                    tone = "success" if vnd.get("is_verified") else "warning"
                    st.markdown(
                        f"""
                        <div class="ep-card" style="padding:0.85rem 1rem;">
                            <div style="display:flex; justify-content:space-between; gap:0.5rem; align-items:flex-start;">
                                <strong>{escape(str(vnd.get('category', 'Vendor')))}: {escape(str(vnd.get('name', '')))}</strong>
                                {badge_html(vnd.get('source_type', 'Sample Reference'), tone)}
                            </div>
                            <div style="font-size:0.86rem; margin-top:0.35rem;">
                                {escape(str(vnd.get('suitability', '')))}
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
            else:
                st.caption("No vendor recommendations saved yet.")

        st.divider()

        # Schedule Preview
        st.markdown("<div class='ep-section-title'>Event Schedule Preview</div>", unsafe_allow_html=True)
        schedule = event.get("schedule") or []
        if schedule:
            sdf = pd.DataFrame(
                [
                    {
                        "Phase": s.get("phase", "Event Day"),
                        "Start": s.get("start_time", ""),
                        "End": s.get("end_time", ""),
                        "Activity": s.get("activity", ""),
                        "Owner": s.get("owner", ""),
                    }
                    for s in schedule
                ]
            )
            st.dataframe(sdf, use_container_width=True, hide_index=True)

    with tab_review:
        r1, r2 = st.columns(2)
        with r1:
            st.markdown("<div class='ep-section-title'>Review Agent Audit Report</div>", unsafe_allow_html=True)
            if review.get("over_budget"):
                st.error(review.get("budget_status", "Over budget detected."))
            else:
                st.success(review.get("budget_status", "Budget check passed."))

            conflicts = review.get("schedule_conflicts") or []
            if conflicts:
                st.warning("Schedule Conflicts Detected:")
                for c in conflicts:
                    st.markdown(f"- {c}")
            else:
                st.success("Schedule Conflict Check: No overlapping Event Day time slots found.")

            missing = review.get("missing_info") or []
            if missing:
                st.markdown("**Items to Confirm / Missing Details:**")
                for m in missing:
                    st.markdown(f"- {m}")

        with r2:
            st.markdown("<div class='ep-section-title'>Improvement Suggestions</div>", unsafe_allow_html=True)
            all_sugg = event.get("ai_suggestions") or review.get("suggestions") or []
            if all_sugg:
                for s in all_sugg:
                    st.markdown(f"- {s}")
            else:
                st.caption("No additional improvement notes.")

        st.divider()
        st.markdown("<div class='ep-section-title'>LangGraph Agent Execution Trace</div>", unsafe_allow_html=True)
        trace = plan_summary.get("workflow_trace") or []
        if trace:
            trace_df = pd.DataFrame(trace)
            trace_df.columns = [c.title() for c in trace_df.columns]
            st.dataframe(trace_df, use_container_width=True, hide_index=True)
        else:
            st.caption("Workflow trace will appear after running or regenerating the event plan.")

        if plan_summary.get("fallback_reasons"):
            with st.expander("Fallback / API Diagnostics"):
                for reason in plan_summary["fallback_reasons"]:
                    st.caption(f"• {reason}")

    with tab_chat:
        st.markdown("<div class='ep-section-title'>Ask EventPilot About This Event</div>", unsafe_allow_html=True)
        st.caption(
            f"Context-aware assistant loaded with **{event['name']}** "
            f"({event['category']}, {event['guest_count']} guests, {format_inr(event['total_budget'])} budget, "
            f"{len(event.get('schedule') or [])} schedule items)."
        )

        # Quick suggestion buttons
        sample_budget = max(10000, int(round((event["total_budget"] * 0.65) / 5000) * 5000))
        bigger_guests = int(event["guest_count"]) + 40
        quick_prompts = [
            f"How can I organize this event within {format_inr(sample_budget)}?",
            "Suggest a better catering budget.",
            f"What if the guest count increases to {bigger_guests}?",
            f"Suggest decoration ideas for a {event['category'].lower()}.",
            "Can you create a more affordable schedule?",
        ]

        q_cols = st.columns(len(quick_prompts))
        selected_quick: str | None = None
        for idx, qp in enumerate(quick_prompts):
            with q_cols[idx]:
                if st.button(qp, key=f"quick_q_{event['id']}_{idx}", use_container_width=True):
                    selected_quick = qp

        # Render persisted conversation history
        chat_history = service.db.get_chat_messages(event["id"])
        if not chat_history:
            st.info(
                "Start by clicking one of the quick questions above or typing your own question below."
            )
        else:
            for msg in chat_history:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])

        col_input, col_clear = st.columns([5, 1], vertical_alignment="bottom")
        with col_clear:
            if chat_history and st.button("Clear Chat", key=f"clear_chat_{event['id']}", use_container_width=True):
                service.db.clear_chat_messages(event["id"])
                st.rerun()

        typed_question = st.chat_input(
            f"Ask anything about {event['name']} (budget, guests, catering, decor, schedule)..."
        )
        question_to_run = selected_quick or typed_question

        if question_to_run:
            with st.spinner("Analyzing your event context..."):
                try:
                    service.answer_event_question(event["id"], question_to_run)
                except Exception as exc:
                    st.error(f"Assistant error: {exc}")
            st.rerun()
