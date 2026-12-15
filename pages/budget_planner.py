"""Budget Planner page: 8-category editable budget, 3 Plotly charts, and AI Budget Optimization."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from agents.budget_agent import calculate_budget_summary
from config import BUDGET_CATEGORIES
from services.event_service import EventService
from utils.currency import format_inr, format_inr_compact
from utils.ui_theme import (
    get_palette,
    navigate_to,
    render_empty_state,
    render_event_selector,
    render_kpi_card,
    render_page_header,
    style_plotly_figure,
)


def render_budget_planner(service: EventService, theme_name: str) -> None:
    """Render the interactive Budget Planner with Plotly visualizations and AI optimization."""
    events = service.db.list_events()
    palette = get_palette(theme_name)

    render_page_header(
        "Budget Planner & Optimizer",
        "Manage all 8 expense categories in Indian Rupees (₹), track utilization, and optimize spend with AI.",
    )

    if not events:
        render_empty_state(
            "No Event Available for Budget Planning",
            "Create an event first to generate an 8-category INR budget breakdown and run cost optimizations.",
        )
        if st.button("＋ Create New Event", type="primary", key="bud_empty_create"):
            navigate_to("Create New Event")
        return

    event = render_event_selector(events, key_prefix="budget_planner")
    if event is None:
        return

    event_id = event["id"]
    total_budget = float(event["total_budget"])
    summary = calculate_budget_summary(event.get("budget") or [], total_budget)

    # Top KPI Row
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "Total Budget",
            format_inr(total_budget),
            subtext=f"{event['guest_count']} guests · {format_inr(total_budget / max(event['guest_count'], 1))}/guest",
        )
    with k2:
        render_kpi_card(
            "Estimated Cost",
            format_inr(summary["total_estimated"]),
            subtext=f"{summary['utilization_pct']:.1f}% of budget used",
            tone="danger" if summary["over_budget"] else "success",
        )
    with k3:
        rem = summary["remaining_budget"]
        render_kpi_card(
            "Remaining Budget" if rem >= 0 else "Over Budget",
            format_inr(abs(rem)),
            subtext="Safe buffer" if rem >= 0 else "Exceeds target budget",
            tone="danger" if rem < 0 else "success",
        )
    with k4:
        top_cat = summary["expensive_areas"][0]["category"] if summary["expensive_areas"] else "N/A"
        top_pct = summary["expensive_areas"][0]["percentage"] if summary["expensive_areas"] else 0.0
        render_kpi_card(
            "Largest Expense Area",
            top_cat,
            subtext=f"{top_pct:.1f}% of total budget",
        )

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

    # Over-budget warning banner
    if summary["over_budget"]:
        st.error(
            f"⚠️ **Over-Budget Warning:** Your estimated expenses ({format_inr(summary['total_estimated'])}) "
            f"exceed your total budget ({format_inr(total_budget)}) by **{format_inr(abs(summary['remaining_budget']))}**. "
            "Edit allocations below or click **Optimize My Budget** for practical reductions."
        )
    else:
        st.success(
            f"Within Budget: You have **{format_inr(summary['remaining_budget'])}** remaining "
            f"({summary['utilization_pct']:.1f}% utilized)."
        )

    # Interactive Budget Editor
    st.markdown("<div class='ep-section-title'>Edit Category Estimates (INR ₹)</div>", unsafe_allow_html=True)

    with st.form(f"budget_edit_form_{event_id}"):
        edited_items: list[dict] = []
        items_by_cat = {i["category"]: i for i in summary["items"]}

        for cat in BUDGET_CATEGORIES:
            curr = items_by_cat[cat]
            c_cat, c_cost, c_pct, c_note = st.columns([1.4, 1.3, 0.8, 2.7], vertical_alignment="center")
            with c_cat:
                st.markdown(f"**{cat}**")
            with c_cost:
                new_cost = st.number_input(
                    f"{cat} Cost (₹)",
                    min_value=0.0,
                    max_value=1_000_000_000.0,
                    value=float(curr["estimated_cost"]),
                    step=500.0,
                    label_visibility="collapsed",
                    key=f"bud_cost_{event_id}_{cat}",
                )
            with c_pct:
                pct_val = (new_cost / total_budget * 100.0) if total_budget > 0 else 0.0
                st.markdown(f"<div style='font-size:0.88rem; color:var(--ep-muted);'>{pct_val:.1f}%</div>", unsafe_allow_html=True)
            with c_note:
                new_note = st.text_input(
                    f"{cat} Notes",
                    value=str(curr.get("notes", "")),
                    label_visibility="collapsed",
                    key=f"bud_note_{event_id}_{cat}",
                )
            edited_items.append(
                {
                    "category": cat,
                    "estimated_cost": float(new_cost),
                    "percentage": round(pct_val, 1),
                    "notes": new_note.strip(),
                }
            )

        btn_col1, btn_col2 = st.columns([1.2, 1.2])
        with btn_col1:
            save_clicked = st.form_submit_button("💾 Save Budget Changes", type="primary", use_container_width=True)
        with btn_col2:
            optimize_clicked = st.form_submit_button("✨ Optimize My Budget", use_container_width=True)

    if save_clicked:
        service.save_budget(event_id, edited_items)
        st.session_state.pop(f"opt_result_{event_id}", None)
        st.success("Budget estimates updated and saved to SQLite!")
        st.rerun()

    if optimize_clicked:
        with st.spinner("Running Budget Optimization Agent..."):
            opt_result = service.run_budget_optimization(event_id, current_budget=edited_items)
        st.session_state[f"opt_result_{event_id}"] = opt_result

    # Show optimization results if available
    opt_result = st.session_state.get(f"opt_result_{event_id}")
    if opt_result:
        st.markdown("<div class='ep-section-title'>AI Budget Optimization Proposal</div>", unsafe_allow_html=True)
        st.info(
            f"**{opt_result['mode']}:** {opt_result['summary']}  \n"
            f"Previous Estimate: **{format_inr(opt_result['previous_total'])}** → "
            f"Optimized Estimate: **{format_inr(opt_result['optimized_total'])}** "
            f"(Estimated Savings: **{format_inr(opt_result['estimated_savings'])}**)"
        )
        for rec in opt_result.get("recommendations", []):
            st.markdown(f"- {rec}")

        opt_df = pd.DataFrame(
            [
                {
                    "Category": new_item["category"],
                    "Current (₹)": format_inr(
                        next(
                            (x["estimated_cost"] for x in summary["items"] if x["category"] == new_item["category"]),
                            0,
                        )
                    ),
                    "Optimized (₹)": format_inr(new_item["estimated_cost"]),
                    "New %": f"{new_item['percentage']:.1f}%",
                    "Optimization Strategy": new_item["notes"],
                }
                for new_item in opt_result["optimized_items"]
            ]
        )
        st.dataframe(opt_df, use_container_width=True, hide_index=True)

        a1, a2 = st.columns([1.4, 1.0])
        with a1:
            if st.button("✅ Apply & Save Optimized Budget", type="primary", use_container_width=True, key=f"apply_opt_{event_id}"):
                service.save_budget(
                    event_id,
                    opt_result["optimized_items"],
                    ai_suggestions=opt_result.get("recommendations"),
                )
                st.session_state.pop(f"opt_result_{event_id}", None)
                st.success("Optimized budget applied and persisted to SQLite!")
                st.rerun()
        with a2:
            if st.button("Dismiss Proposal", use_container_width=True, key=f"dismiss_opt_{event_id}"):
                st.session_state.pop(f"opt_result_{event_id}", None)
                st.rerun()

    st.divider()

    # 3 Required Plotly Charts
    df = pd.DataFrame(summary["items"])
    df["Formatted"] = df["estimated_cost"].apply(format_inr_compact)

    ch1, ch2 = st.columns(2)
    with ch1:
        st.markdown("<div class='ep-section-title'>Expense Share (Pie Chart)</div>", unsafe_allow_html=True)
        fig_pie = px.pie(
            df,
            names="category",
            values="estimated_cost",
            hole=0.45,
            color_discrete_sequence=palette["chart_colors"],
        )
        fig_pie.update_traces(
            textposition="inside",
            textinfo="percent+label",
            hovertemplate="<b>%{label}</b><br>₹%{value:,.0f} (%{percent})<extra></extra>",
        )
        st.plotly_chart(style_plotly_figure(fig_pie, theme_name, height=340), use_container_width=True, config={"displayModeBar": False})

    with ch2:
        st.markdown("<div class='ep-section-title'>Category-Wise Expenses (Bar Chart)</div>", unsafe_allow_html=True)
        fig_bar = px.bar(
            df.sort_values("estimated_cost", ascending=False),
            x="category",
            y="estimated_cost",
            text="Formatted",
            color="category",
            color_discrete_sequence=palette["chart_colors"],
        )
        fig_bar.update_traces(
            textposition="outside",
            hovertemplate="<b>%{x}</b><br>Estimated: ₹%{y:,.0f}<extra></extra>",
        )
        fig_bar.update_layout(showlegend=False, xaxis_title="", yaxis_title="INR (₹)")
        st.plotly_chart(style_plotly_figure(fig_bar, theme_name, height=340), use_container_width=True, config={"displayModeBar": False})

    # Chart 3: Budget vs Estimated Expense Comparison
    st.markdown("<div class='ep-section-title'>Target Budget vs Estimated Expense</div>", unsafe_allow_html=True)
    bar_colors = [
        palette["accent"],
        palette["danger_text"] if summary["over_budget"] else palette["success_text"],
    ]
    comp_labels = ["Target Budget", "Estimated Expense"]
    comp_values = [total_budget, summary["total_estimated"]]

    fig_cmp = go.Figure(
        data=[
            go.Bar(
                x=comp_labels,
                y=comp_values,
                text=[format_inr(v) for v in comp_values],
                textposition="outside",
                marker_color=bar_colors,
                width=0.42,
                hovertemplate="<b>%{x}</b><br>₹%{y:,.0f}<extra></extra>",
            )
        ]
    )
    fig_cmp.add_hline(
        y=total_budget,
        line_dash="dot",
        line_color=palette["muted"],
        annotation_text=f"Budget Cap ({format_inr(total_budget)})",
        annotation_position="top right",
    )
    fig_cmp.update_layout(yaxis_title="INR (₹)", xaxis_title="")
    st.plotly_chart(style_plotly_figure(fig_cmp, theme_name, height=300), use_container_width=True, config={"displayModeBar": False})
